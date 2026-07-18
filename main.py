import discord
from discord.ext import commands, tasks
from discord import app_commands
import os
import time
import random
import threading
from dotenv import load_dotenv

import database
import config
from giveaway_view import GiveawayView, GiveawayModal, build_embed
from dashboard import create_app

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")


# Create slash command group BEFORE bot starts
giveaway_group = app_commands.Group(
    name="giveaway",
    description="Giveaway commands"
)


@giveaway_group.command(name="start", description="Open the giveaway setup menu")
@app_commands.default_permissions(manage_messages=True)
async def giveaway_setup(interaction: discord.Interaction):
    await interaction.response.send_modal(GiveawayModal())


@giveaway_group.command(name="cancel", description="Cancel an active giveaway")
@app_commands.default_permissions(manage_messages=True)
async def giveaway_cancel(interaction: discord.Interaction):
    from giveaway_view import ActiveGiveawaysView

    giveaways = await database.get_all_active_giveaways()

    if not giveaways:
        await interaction.response.send_message(
            "There are no active giveaways to cancel.",
            ephemeral=True
        )
        return

    await interaction.response.send_message(
        "Select a giveaway to cancel:",
        view=ActiveGiveawaysView("cancel", giveaways),
        ephemeral=True
    )


@giveaway_group.command(name="finish", description="Finish an active giveaway immediately")
@app_commands.default_permissions(manage_messages=True)
async def giveaway_finish(interaction: discord.Interaction):
    from giveaway_view import ActiveGiveawaysView

    giveaways = await database.get_all_active_giveaways()

    if not giveaways:
        await interaction.response.send_message(
            "There are no active giveaways to finish.",
            ephemeral=True
        )
        return

    await interaction.response.send_message(
        "Select a giveaway to finish:",
        view=ActiveGiveawaysView("finish", giveaways),
        ephemeral=True
    )


class GiveawayBot(commands.Bot):

    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True

        super().__init__(
            command_prefix="!",
            intents=intents
        )

        self.tree.add_command(giveaway_group)


    async def setup_hook(self):

        await database.init_db()

        self.add_view(GiveawayView())

        self.check_giveaways.start()
        self.update_footers.start()


        synced = await self.tree.sync()

        print(f"Synced {len(synced)} commands:")
        for command in synced:
            print(f"- {command.name}")


        print(f"Bot {self.user} successfully started!")


    @tasks.loop(seconds=10)
    async def check_giveaways(self):

        now = int(time.time())

        ended_giveaways = await database.get_ended_giveaways(now)


        for message_id, channel_id, end_time, prize, description, winners_count, saved_color, bold_title_flag in ended_giveaways:

            channel = self.get_channel(channel_id)

            if not channel:
                try:
                    channel = await self.fetch_channel(channel_id)
                except (discord.errors.NotFound, discord.errors.Forbidden):
                    await database.finish_giveaway(message_id)
                    continue


            try:
                message = await channel.fetch_message(message_id)

            except (discord.errors.NotFound, discord.errors.Forbidden):
                await database.finish_giveaway(message_id)
                continue



            participants = await database.get_participants(message_id)

            actual_winners_count = min(
                len(participants),
                winners_count
            )


            winners = (
                random.sample(participants, actual_winners_count)
                if actual_winners_count > 0
                else []
            )


            if winners:

                winners_mentions = ", ".join(
                    [f"<@{w}>" for w in winners]
                )

                winner_text = config.MESSAGES["winner_text"].format(
                    winners=winners_mentions
                )

                announcement = config.MESSAGES["winner_announcement"].format(
                    winners=winners_mentions,
                    prize=prize
                )

            else:

                winner_text = config.MESSAGES["no_participants_text"]

                announcement = config.MESSAGES["no_participants_announcement"].format(
                    prize=prize
                )



            view = discord.ui.View()

            view.add_item(
                discord.ui.Button(
                    label=config.BUTTON["ended_label"],
                    style=discord.ButtonStyle.secondary,
                    disabled=True,
                )
            )


            # Keep the host/participants fields from the live embed if present,
            # but rebuild title/description/color so per-giveaway styling carries over.
            existing_fields = message.embeds[0].fields if message.embeds else []
            host_mention = None
            participants_count = None
            for field in existing_fields:
                if field.name == config.EMBED["hosted_by_label"]:
                    host_mention = field.value
                elif field.name == config.EMBED["participants_label"]:
                    participants_count = len(participants)

            embed = build_embed(
                "ended",
                title=prize,
                description=description,
                end_time=end_time,
                color=saved_color if saved_color is not None else config.parse_color(config.COLORS["ended"]),
                bold_title=bool(bold_title_flag),
                host_mention=host_mention,
                participants_count=participants_count,
                winner_text=winner_text,
            )


            try:
                await message.edit(
                    embed=embed,
                    view=view
                )

            except discord.errors.Forbidden:
                pass



            try:
                await channel.send(
                    announcement,
                    reference=message
                )

            except discord.errors.Forbidden:
                pass



            await database.finish_giveaway(message_id)



    @tasks.loop(seconds=5)
    async def update_footers(self):

        updates = await database.get_and_clear_pending_updates()


        for message_id, channel_id in updates:


            channel = self.get_channel(channel_id)


            if not channel:
                try:
                    channel = await self.fetch_channel(channel_id)

                except Exception:
                    continue



            try:
                message = await channel.fetch_message(message_id)

            except Exception:
                continue



            count = await database.get_participants_count(message_id)



            if message.embeds:

                embed = message.embeds[0]

                label = config.EMBED["participants_label"]


                for i, field in enumerate(embed.fields):

                    if field.name == label:

                        embed.set_field_at(
                            i,
                            name=field.name,
                            value=f"`{count}`",
                            inline=field.inline
                        )

                        break


                else:

                    embed.add_field(
                        name=label,
                        value=f"`{count}`",
                        inline=True
                    )



                try:
                    await message.edit(
                        embed=embed
                    )

                except Exception:
                    pass



    @check_giveaways.before_loop
    @update_footers.before_loop
    async def before_tasks(self):

        await self.wait_until_ready()



bot = GiveawayBot()


def run_dashboard():
    """Runs the admin dashboard in a background thread, in this same process,
    so it shares the live `config` module with the bot — saves apply instantly."""
    app = create_app()
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)


if __name__ == "__main__":

    if not TOKEN:

        print(
            "Error: DISCORD_TOKEN is not set. Please define it in your .env file."
        )

    else:

        dashboard_thread = threading.Thread(target=run_dashboard, daemon=True)
        dashboard_thread.start()

        bot.run(TOKEN)
