import discord
import time
import datetime
import re
import database
import config

class GiveawayView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self._cooldowns = {}
        for child in self.children:
            if isinstance(child, discord.ui.Button) and child.custom_id == "giveaway_participate_button":
                child.label = config.BUTTON["label"]
                child.emoji = config.BUTTON["emoji"]
                child.style = config.button_style(config.BUTTON["style"])
                break

    @discord.ui.button(label="Participate", style=discord.ButtonStyle.primary, custom_id="giveaway_participate_button", emoji="🎉")
    async def participate(self, interaction: discord.Interaction, button: discord.ui.Button):
        user_id = interaction.user.id
        message_id = interaction.message.id
        channel_id = interaction.channel.id
        current_time = time.time()

        last_press = self._cooldowns.get(user_id, 0)
        if current_time - last_press < 2.0:
            await interaction.response.send_message(config.MESSAGES["click_cooldown"], ephemeral=True)
            return
        self._cooldowns[user_id] = current_time

        if len(self._cooldowns) > 1000:
            self._cooldowns = {k: v for k, v in self._cooldowns.items() if current_time - v < 2.0}

        added = await database.add_participant(message_id, user_id)

        if added:
            await interaction.response.send_message(config.MESSAGES["entered_success"], ephemeral=True)
            await database.mark_update_pending(message_id, channel_id)
        else:
            await interaction.response.send_message(config.MESSAGES["already_participating"], ephemeral=True)


def parse_duration(duration_str: str) -> int:
    match = re.fullmatch(r"(\d+)([smhd])", duration_str.lower())
    if not match:
        return -1

    amount = int(match.group(1))
    unit = match.group(2)
    multipliers = {'s': 1, 'm': 60, 'h': 3600, 'd': 86400}
    return amount * multipliers[unit]


def build_embed(kind: str, *, title: str, description: str, end_time: int,
                 color: int, bold_title: bool, host_mention: str = None,
                 participants_count: int = None, winner_text: str = None) -> discord.Embed:
    """
    Builds a giveaway embed for kind in {"active", "ended", "cancelled"},
    applying per-giveaway color and bold-title preferences.
    """
    display_title = f"**{title}**" if bold_title else title

    if kind == "active":
        embed_title = config.EMBED["active_title_format"].format(title=display_title)
        embed_description = config.EMBED["active_description_format"].format(
            description=description, end_time=end_time
        )
    elif kind == "ended":
        embed_title = config.EMBED["ended_title_format"].format(title=display_title)
        embed_description = config.EMBED["ended_description_format"].format(
            description=description, end_time=end_time, winner_text=winner_text or ""
        )
    else:  # cancelled
        embed_title = config.EMBED["cancelled_title_format"].format(title=display_title)
        embed_description = config.EMBED["cancelled_description_format"]

    embed = discord.Embed(
        title=embed_title,
        description=embed_description,
        color=color,
    )

    if config.EMBED.get("thumbnail_url"):
        embed.set_thumbnail(url=config.EMBED["thumbnail_url"])
    if config.EMBED.get("image_url"):
        embed.set_image(url=config.EMBED["image_url"])
    if config.EMBED.get("footer_text"):
        embed.set_footer(text=config.EMBED["footer_text"])
    if config.EMBED.get("show_timestamp"):
        embed.timestamp = datetime.datetime.now(datetime.timezone.utc)

    if host_mention:
        embed.add_field(name=config.EMBED["hosted_by_label"], value=host_mention, inline=True)
    if participants_count is not None:
        embed.add_field(name=config.EMBED["participants_label"], value=f"`{participants_count}`", inline=True)

    return embed


class GiveawayModal(discord.ui.Modal, title=config.MODAL["modal_title"]):
    title_input = discord.ui.TextInput(
        label=config.MODAL["title_label"],
        style=discord.TextStyle.short,
        placeholder=config.MODAL["title_placeholder"],
        required=True,
        max_length=200
    )

    description = discord.ui.TextInput(
        label=config.MODAL["description_label"],
        style=discord.TextStyle.paragraph,
        placeholder=config.MODAL["description_placeholder"],
        required=True,
        max_length=1500
    )

    duration = discord.ui.TextInput(
        label=config.MODAL["duration_label"],
        style=discord.TextStyle.short,
        placeholder=config.MODAL["duration_placeholder"],
        required=True,
        max_length=10
    )

    winners = discord.ui.TextInput(
        label=config.MODAL["winners_label"],
        style=discord.TextStyle.short,
        placeholder=config.MODAL["winners_placeholder"],
        required=True,
        max_length=5
    )

    async def on_submit(self, interaction: discord.Interaction):
        winners_str = self.winners.value.strip()
        if not winners_str.isdigit():
            await interaction.response.send_message(config.MESSAGES["invalid_winners"], ephemeral=True)
            return

        winners_count = int(winners_str)
        if winners_count <= 0:
            await interaction.response.send_message(config.MESSAGES["winners_zero"], ephemeral=True)
            return

        seconds = parse_duration(self.duration.value.strip())
        if seconds <= 0:
            await interaction.response.send_message(config.MESSAGES["invalid_duration"], ephemeral=True)
            return

        end_time = int(time.time()) + seconds
        title_str = self.title_input.value.strip()
        desc_str = self.description.value.strip()

        setup_view = GiveawaySetupView(
            title_str=title_str,
            desc_str=desc_str,
            end_time=end_time,
            winners_count=winners_count,
            host_mention=interaction.user.mention,
        )

        await interaction.response.send_message(
            content=config.MESSAGES["setup_intro"],
            embed=setup_view.build_preview(),
            view=setup_view,
            ephemeral=True,
        )


class CustomColorModal(discord.ui.Modal, title=config.SETUP["custom_color_modal_title"]):
    hex_input = discord.ui.TextInput(
        label=config.SETUP["custom_color_input_label"],
        style=discord.TextStyle.short,
        placeholder=config.SETUP["custom_color_placeholder"],
        required=True,
        max_length=7,
    )

    def __init__(self, setup_view: "GiveawaySetupView"):
        super().__init__()
        self.setup_view = setup_view

    async def on_submit(self, interaction: discord.Interaction):
        value = self.hex_input.value.strip()
        resolved = config.parse_color(value)
        if resolved is None:
            await interaction.response.send_message(config.MESSAGES["invalid_color"], ephemeral=True)
            return

        self.setup_view.color = resolved
        self.setup_view.color_label = value if value.startswith("#") else f"#{value}"

        await interaction.response.edit_message(embed=self.setup_view.build_preview(), view=self.setup_view)


class ColorSelect(discord.ui.Select):
    def __init__(self):
        presets = config.COLORS.get("presets", {})
        options = [
            discord.SelectOption(label=name, value=name, emoji="🎨")
            for name in list(presets.keys())[:24]
        ]
        options.append(
            discord.SelectOption(label=config.SETUP["custom_color_option_label"], value="__custom__", emoji="🖌️")
        )
        super().__init__(
            placeholder=config.SETUP["color_select_placeholder"],
            min_values=1,
            max_values=1,
            options=options,
            row=0,
        )

    async def callback(self, interaction: discord.Interaction):
        setup_view: GiveawaySetupView = self.view

        if self.values[0] == "__custom__":
            await interaction.response.send_modal(CustomColorModal(setup_view))
            return

        chosen_name = self.values[0]
        setup_view.color = config.parse_color(chosen_name)
        setup_view.color_label = chosen_name
        await interaction.response.edit_message(embed=setup_view.build_preview(), view=setup_view)


class BoldToggleButton(discord.ui.Button):
    def __init__(self, bold: bool):
        super().__init__(
            label=self._label(bold),
            style=discord.ButtonStyle.success if bold else discord.ButtonStyle.secondary,
            emoji="🅱️",
            row=1,
        )

    @staticmethod
    def _label(bold: bool) -> str:
        state = config.SETUP["bold_on_label"] if bold else config.SETUP["bold_off_label"]
        return state

    async def callback(self, interaction: discord.Interaction):
        setup_view: GiveawaySetupView = self.view
        setup_view.bold_title = not setup_view.bold_title
        self.label = self._label(setup_view.bold_title)
        self.style = discord.ButtonStyle.success if setup_view.bold_title else discord.ButtonStyle.secondary
        await interaction.response.edit_message(embed=setup_view.build_preview(), view=setup_view)


class CreateGiveawayButton(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label=config.SETUP["create_button_label"],
            style=discord.ButtonStyle.primary,
            emoji="🚀",
            row=2,
        )

    async def callback(self, interaction: discord.Interaction):
        setup_view: GiveawaySetupView = self.view

        embed = build_embed(
            "active",
            title=setup_view.title_str,
            description=setup_view.desc_str,
            end_time=setup_view.end_time,
            color=setup_view.color,
            bold_title=setup_view.bold_title,
            host_mention=setup_view.host_mention,
            participants_count=0,
        )

        live_view = GiveawayView()

        try:
            message = await interaction.channel.send(embed=embed, view=live_view)
        except discord.Forbidden:
            setup_view.stop()
            await interaction.response.edit_message(content=config.MESSAGES["no_permission"], embed=None, view=None)
            return
        except discord.HTTPException as e:
            setup_view.stop()
            await interaction.response.edit_message(
                content=config.MESSAGES["discord_api_error"].format(status=e.status), embed=None, view=None
            )
            return

        try:
            await database.add_giveaway(
                message.id, interaction.channel.id, setup_view.end_time,
                setup_view.title_str, setup_view.desc_str, setup_view.winners_count,
                color=setup_view.color, bold_title=setup_view.bold_title,
            )
        except Exception as e:
            try:
                await message.delete()
            except discord.HTTPException:
                pass
            setup_view.stop()
            await interaction.response.edit_message(
                content=config.MESSAGES["db_error"].format(error=e), embed=None, view=None
            )
            return

        setup_view.stop()
        await interaction.response.edit_message(content=config.MESSAGES["creation_success"], embed=None, view=None)


class CancelSetupButton(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label=config.SETUP["cancel_button_label"],
            style=discord.ButtonStyle.danger,
            emoji="✖️",
            row=2,
        )

    async def callback(self, interaction: discord.Interaction):
        setup_view: GiveawaySetupView = self.view
        setup_view.stop()
        await interaction.response.edit_message(content=config.MESSAGES["setup_cancelled"], embed=None, view=None)


class GiveawaySetupView(discord.ui.View):
    def __init__(self, *, title_str: str, desc_str: str, end_time: int,
                 winners_count: int, host_mention: str):
        super().__init__(timeout=180)
        self.title_str = title_str
        self.desc_str = desc_str
        self.end_time = end_time
        self.winners_count = winners_count
        self.host_mention = host_mention

        self.color = config.parse_color(config.COLORS["active"])
        self.color_label = config.SETUP["default_color_label"]
        self.bold_title = True

        self.add_item(ColorSelect())
        self.add_item(BoldToggleButton(self.bold_title))
        self.add_item(CreateGiveawayButton())
        self.add_item(CancelSetupButton())

    def build_preview(self) -> discord.Embed:
        embed = build_embed(
            "active",
            title=self.title_str,
            description=self.desc_str,
            end_time=self.end_time,
            color=self.color,
            bold_title=self.bold_title,
            host_mention=self.host_mention,
            participants_count=0,
        )
        embed.set_footer(
            text=config.SETUP["preview_footer_format"].format(color=self.color_label)
        )
        return embed

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True


class ActiveGiveawaysSelect(discord.ui.Select):
    def __init__(self, mode: str, giveaways: list):
        self.mode = mode
        options = []
        for g in giveaways:
            message_id, channel_id, end_time, prize, description, winners_count = g[0], g[1], g[2], g[3], g[4], g[5]
            label = f"{prize[:25]}..." if len(prize) > 25 else prize
            dt = datetime.datetime.fromtimestamp(end_time)
            desc_text = dt.strftime("%Y-%m-%d %H:%M")
            options.append(discord.SelectOption(label=label, description=f"Ends: {desc_text}", value=str(message_id)))

            if len(options) == 25:
                break

        placeholder = "Select a giveaway to cancel..." if mode == "cancel" else "Select a giveaway to finish..."
        super().__init__(placeholder=placeholder, min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        message_id = int(self.values[0])
        self.disabled = True
        await interaction.response.edit_message(content="Processing...", view=self.view)

        giveaway = await database.get_giveaway(message_id)
        if not giveaway:
            await interaction.followup.send("Giveaway not found or already ended.", ephemeral=True)
            return

        _, channel_id, _, prize, _, _, _, bold_title_flag = giveaway

        if self.mode == "cancel":
            client = interaction.client
            channel = client.get_channel(channel_id)
            if not channel:
                try:
                    channel = await client.fetch_channel(channel_id)
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    channel = None

            if channel:
                try:
                    message = await channel.fetch_message(message_id)
                    display_title = f"**{prize}**" if bold_title_flag else prize
                    embed = message.embeds[0] if message.embeds else discord.Embed()
                    embed.title = config.EMBED["cancelled_title_format"].format(title=display_title)
                    embed.color = config.parse_color(config.COLORS["cancelled"])
                    embed.description = config.EMBED["cancelled_description_format"]

                    view = discord.ui.View()
                    disabled_button = discord.ui.Button(
                        label=config.BUTTON["cancelled_label"],
                        style=discord.ButtonStyle.danger,
                        disabled=True,
                    )
                    view.add_item(disabled_button)

                    await message.edit(embed=embed, view=view)
                except Exception:
                    pass

            await database.finish_giveaway(message_id)
            await interaction.followup.send(f"Giveaway for **{prize}** has been cancelled.", ephemeral=True)

        elif self.mode == "finish":
            await database.force_end_time(message_id, int(time.time()))
            await interaction.followup.send(f"Giveaway for **{prize}** has been marked to finish immediately! Please wait a few seconds.", ephemeral=True)


class ActiveGiveawaysView(discord.ui.View):
    def __init__(self, mode: str, giveaways: list):
        super().__init__(timeout=60)
        self.add_item(ActiveGiveawaysSelect(mode, giveaways))
