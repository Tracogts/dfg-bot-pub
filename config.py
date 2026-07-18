import json
import os
import threading
from copy import deepcopy

import discord

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

# Guards concurrent writes if the dashboard ever gets more than one worker/request at once.
_SAVE_LOCK = threading.Lock()

DEFAULT_CONFIG = {
    "button": {
        "label": "Participate",
        "emoji": "🎉",
        "style": "primary",
        "ended_label": "Ended",
        "cancelled_label": "Cancelled",
    },
    "colors": {
        # Fallback colors used when the host doesn't pick one in the modal.
        "active": "#FFFFFF",
        "ended": "#2F3136",
        "cancelled": "#ED4245",
        # Named presets offered in the "Color" dropdown when setting up a giveaway.
        "presets": {
            "Blurple": "#5865F2",
            "White": "#FFFFFF",
            "Green": "#57F287",
            "Yellow": "#FEE75C",
            "Red": "#ED4245",
            "Pink": "#EB459E",
            "Orange": "#E67E22",
            "Teal": "#1ABC9C",
            "Dark": "#2F3136",
        },
    },
    "embed": {
        "active_title_format": "🎉 {title} 🎉",
        "ended_title_format": "🎉 {title} 🎉 (Ended)",
        "cancelled_title_format": "❌ {title} ❌ (Cancelled)",
        "active_description_format": "{description}\n\n⏰ **Ends:** <t:{end_time}:R> (<t:{end_time}:f>)",
        "ended_description_format": "{description}\n\n🏁 **Giveaway ended:** <t:{end_time}:R>\n{winner_text}",
        "cancelled_description_format": "This giveaway was manually cancelled.",
        "hosted_by_label": "🎙️ Hosted by",
        "participants_label": "👥 Participants",
        "winners_label": "🏆 Winners",
        "footer_text": "Giveaway System",
        "thumbnail_url": "",
        "image_url": "",
        "show_timestamp": True,
    },
    "messages": {
        "click_cooldown": "Please wait a moment before clicking again! ⏳",
        "entered_success": "You have successfully entered the giveaway! 🎉",
        "already_participating": "You are already participating in this giveaway!",
        "creation_success": "Giveaway successfully created!",
        "no_permission": "❌ Failed to create giveaway: I don't have permission to send messages/embeds in this channel.",
        "discord_api_error": "❌ Failed to create giveaway: Discord API error ({status}). Please try again.",
        "db_error": "❌ Failed to save giveaway to the database: {error}. The giveaway message has been removed.",
        "invalid_winners": "❌ Number of winners must be a valid number.",
        "winners_zero": "❌ Number of winners must be greater than 0.",
        "invalid_duration": "❌ Invalid duration format. Please use e.g. `10s`, `10m`, `2h`, `1d`.",
        "invalid_color": "❌ Unknown color. Pick one of the presets, or use a hex code like `#5865F2`.",
        "winner_announcement": "🎉 Congratulations {winners}! You won **{prize}**!",
        "no_participants_announcement": "Unfortunately, there were no participants in the **{prize}** giveaway, so no winners were selected. 😢",
        "winner_text": "**Winner(s):** {winners}",
        "no_participants_text": "**Winner(s):** No participants 😢",
        "setup_intro": "Pick a color and title style below, then hit **Create Giveaway** when you're happy with the preview.",
        "setup_cancelled": "Giveaway setup cancelled.",
    },
    "modal": {
        "modal_title": "Giveaway Setup",
        "title_label": "Title",
        "title_placeholder": "Example: Discord Nitro",
        "description_label": "Description (rules, sponsors)",
        "description_placeholder": "Describe the rules and conditions... (use **bold** or *italic*)",
        "duration_label": "Duration (e.g. 30m, 2h, 1d)",
        "duration_placeholder": "1h",
        "winners_label": "Number of winners",
        "winners_placeholder": "1",
    },
    "setup": {
        # Strings for the ephemeral color/bold picker shown after the modal.
        "color_select_placeholder": "🎨 Choose a color...",
        "custom_color_option_label": "Custom Hex...",
        "custom_color_modal_title": "Custom Color",
        "custom_color_input_label": "Hex code",
        "custom_color_placeholder": "#5865F2",
        "default_color_label": "Default",
        "bold_on_label": "Bold Title: ON",
        "bold_off_label": "Bold Title: OFF",
        "create_button_label": "Create Giveaway",
        "cancel_button_label": "Cancel",
        "preview_footer_format": "Preview • Color: {color} — adjust below, then create",
    },
}

_BUTTON_STYLES = {
    "primary": discord.ButtonStyle.primary,
    "secondary": discord.ButtonStyle.secondary,
    "success": discord.ButtonStyle.success,
    "danger": discord.ButtonStyle.danger,
    "blurple": discord.ButtonStyle.primary,
    "grey": discord.ButtonStyle.secondary,
    "gray": discord.ButtonStyle.secondary,
    "green": discord.ButtonStyle.success,
    "red": discord.ButtonStyle.danger,
}


def _deep_merge(base: dict, override: dict) -> dict:
    result = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _load() -> dict:
    if not os.path.exists(CONFIG_PATH):
        return deepcopy(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            user_cfg = json.load(f)
        return _deep_merge(DEFAULT_CONFIG, user_cfg)
    except (OSError, json.JSONDecodeError) as e:
        print(f"[config] Failed to load config.json ({e}); using defaults.")
        return deepcopy(DEFAULT_CONFIG)


def _apply(new_config: dict) -> None:
    """Point the module-level section globals at a (new) config dict.

    Every other module reads settings as `config.EMBED[...]`, `config.MESSAGES[...]`,
    etc. — always through the `config` module object, never by importing the dict
    itself — so reassigning these globals here is picked up immediately everywhere,
    with no reload/restart needed.
    """
    global CONFIG, BUTTON, COLORS, EMBED, MESSAGES, MODAL, SETUP
    CONFIG = new_config
    BUTTON = CONFIG["button"]
    COLORS = CONFIG["colors"]
    EMBED = CONFIG["embed"]
    MESSAGES = CONFIG["messages"]
    MODAL = CONFIG["modal"]
    SETUP = CONFIG["setup"]


CONFIG = _load()
BUTTON = CONFIG["button"]
COLORS = CONFIG["colors"]
EMBED = CONFIG["embed"]
MESSAGES = CONFIG["messages"]
MODAL = CONFIG["modal"]
SETUP = CONFIG["setup"]


def get_config_dict() -> dict:
    """Deep copy of the current live config, safe for the dashboard to hand to a template/JSON response."""
    return deepcopy(CONFIG)


def save_config(new_sections: dict) -> dict:
    """Merge new_sections into the current config, persist to disk, and hot-apply it.

    new_sections only needs to contain the top-level keys being changed
    (e.g. {"embed": {...}, "colors": {...}}) — anything omitted is left as-is.
    Returns the full resulting config dict.
    """
    with _SAVE_LOCK:
        merged = _deep_merge(CONFIG, new_sections)
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2, ensure_ascii=False)
        _apply(merged)
        return deepcopy(merged)


def parse_color(value) -> int:
    """Accepts an int, a '#RRGGBB'/'RRGGBB' hex string, or a preset name."""
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        value = value.strip()
        preset = COLORS.get("presets", {}).get(value.title())
        if preset:
            value = preset
        try:
            return int(value.lstrip("#"), 16)
        except ValueError:
            return None
    return None


def resolve_color(value, fallback: str):
    """Like parse_color, but falls back to a known-good config color on failure."""
    if value:
        parsed = parse_color(value)
        if parsed is not None:
            return parsed
    return parse_color(fallback)


def is_valid_hex_color(value) -> bool:
    if not isinstance(value, str):
        return False
    v = value.strip().lstrip("#")
    if len(v) != 6:
        return False
    try:
        int(v, 16)
        return True
    except ValueError:
        return False


def button_style(name: str) -> discord.ButtonStyle:
    return _BUTTON_STYLES.get((name or "").lower(), discord.ButtonStyle.primary)
