"""The Game Tools page: a section for each program that can run with the game."""

from gettext import gettext as _
from typing import Any

from lutris import sysoptions
from lutris.config import LutrisConfig
from lutris.gui.config.flags_box import MappedConfigBox, make_option
from lutris.util import launch_string, super_config
from lutris.util.flags.catalog import get_catalog
from lutris.util.flags.probe import Profile
from lutris.util.flags.requirements import Situation, get_missing
from lutris.util.flags.values import get_value
from lutris.util.game_tools import TOOLS, Tool
from lutris.util.gamescope_options import extract, get_gamescope_names


def _is_flag_visible(key: str, config: LutrisConfig) -> bool:
    """Hide what does nothing now. A set flag stays, with a warning, unless its whole tool is off."""
    flag = get_catalog()[key]
    situation = Situation(config)
    if not get_missing(flag, situation):
        return True
    is_tool_on = {"gamescope": situation.gamescope, "mangohud": situation.mangohud}.get(flag.layer, True)
    return is_tool_on and get_value(flag, config.system_config) is not None


def _get_flag_options(tool: Tool, config: LutrisConfig) -> list[dict[str, Any]]:
    options = []
    names = get_gamescope_names() if tool.name == "gamescope" else None
    for flag in get_catalog().values():
        if flag.layer != tool.name or (names is not None and flag.name not in names):
            continue
        is_set = get_value(flag, config.system_config) is not None
        option = make_option(flag, Profile(), True, is_set)
        options.append({**option, "section": tool.section, "folded": False, "visible": _is_flag_visible})
    options.sort(key=lambda o: (not o["label"].startswith("Enable"), o["advanced"], o["label"].casefold()))
    return options


def get_tool_options(config: LutrisConfig) -> list[dict[str, Any]]:
    """The options of the installed tools. The switch that enables a tool comes first in its section."""
    system_options = (
        sysoptions.with_runner_overrides(config.runner_slug) if config.runner_slug else sysoptions.system_options
    )
    gpu = Situation(config).gpu
    options: list[dict[str, Any]] = []
    for tool in TOOLS:
        if not tool.is_installed() or (tool.gpu and tool.gpu != gpu):
            continue
        options += [option for option in system_options if option.get("tool") == tool.name]
        if tool.command:
            options.append(
                {
                    "section": tool.section,
                    "option": tool.key,
                    "type": "bool",
                    "label": tool.label,
                    "default": False,
                    "help": "<b>%s</b>\n\n%s" % (tool.command, tool.help),
                }
            )
        options += _get_flag_options(tool, config)
    return options


CUSTOM = "gamescope_flags"


class GameToolsBox(MappedConfigBox):
    """Gamescope's 'Custom Settings' are only for what has no setting here, so that each option has one place."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._system_keys = [option["option"] for option in sysoptions.system_options if "tool" in option]
        self._system_keys += [tool.key for tool in TOOLS if tool.command]
        text = _("The game tools you have installed. Turning one on shows its options.")
        if self.lutris_config.runner_slug == "steam":
            text += " " + _(
                "Steam starts this game itself, so they are only used if 'Add this game's Lutris options to its "
                "launch options in Steam' is on in the Steam tab."
            )
        self.generate_top_info_box(text)
        self._permanent_children = self.get_children()

    def _get_state(self) -> tuple:
        keys = {*self._system_keys, "env", "gpu"}
        return tuple(
            (key, repr(value))
            for key, value in sorted(self.lutris_config.system_config.items())
            if key in keys or key.startswith("gamescope_") or ":" in key
        )

    def generate_widgets(self) -> None:
        self._show_message("")
        self._tidy()
        self._shown = self._get_state()
        self.options = get_tool_options(self.lutris_config)
        self.show_options()

    def _tidy(self) -> None:
        super()._tidy()
        self._move_custom_settings()

    def _move_custom_settings(self) -> None:
        """Give what is in 'Custom Settings' to the options that Lutris has for it. Their value is replaced, as
        gamescope uses the last one, which was this."""
        raw = self.lutris_config.raw_system_config
        found, rest = extract(launch_string.split(raw.get(CUSTOM) or ""), get_gamescope_names())
        if not found:
            return
        if self.lutris_config.system_config.get("gamescope_fsr_sharpness"):
            found.pop("gamescope_fsr_sharpness", None)  # except for this, which comes after it
        raw.update(found)
        self.lutris_config.mark_from_stock(found, super_config.GAMESCOPE_FLAGS)
        self._set_or_inherit(CUSTOM, " ".join(rest))

    def _set_or_inherit(self, key: str, text: str) -> None:
        """Save a text. An empty one is only kept to overrule the runner's or global options."""
        config = self.lutris_config
        config.raw_system_config.pop(key, None)
        config.update_cascaded_config()
        if text or config.system_config.get(key):
            config.raw_system_config[key] = text
            config.update_cascaded_config()

    def _read_values(self, system_config: dict[str, Any]) -> dict[str, Any]:
        values = super()._read_values(system_config)
        values.update({key: system_config[key] for key in self._system_keys if key in system_config})
        return values

    def store(self, key: str, value: Any) -> None:
        if key in self._system_keys:
            if value is None:
                self.lutris_config.raw_system_config.pop(key, None)
            else:
                self.lutris_config.raw_system_config[key] = value
            self.lutris_config.update_cascaded_config()
        else:
            self._store_flag(get_catalog()[key], value)
        self._refresh_values()
        self._shown = self._get_state()
