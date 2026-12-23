"""The Flags tab: every flag the game's runner, graphics stack and desktop understand."""

from collections.abc import Callable
from gettext import gettext as _
from html import escape
from typing import Any

from gi.repository import Gtk, Pango

from lutris.config import LutrisConfig
from lutris.gui.config.boxes import ConfigBox, ConfigWidgetGenerator
from lutris.gui.config.widget_generator import WidgetGenerator
from lutris.util.flags.catalog import Flag, get_catalog
from lutris.util.flags.probe import Profile, get_profile
from lutris.util.flags.values import get_value, set_value
from lutris.util.gamescope_options import get_filter_warning, get_framerate_warning
from lutris.util.jobs import AsyncCall
from lutris.util.steam.compat_tools import get_compat_tools
from lutris.util.steam.launch_settings import SteamConfigError, get_compat_tool

SECTIONS = {
    "proton": _("Proton"),
    "dxvk": _("DXVK (Direct3D 8 to 11)"),
    "vkd3d": _("VKD3D-Proton (Direct3D 12)"),
    "nvapi": _("DXVK-NVAPI (DLSS and Reflex)"),
    "wine": _("wined3d (when DXVK is off)"),
    "nvidia": _("NVIDIA driver"),
    "mesa": _("Mesa driver"),
    "gamescope": _("Gamescope"),
    "mangohud": _("MangoHud"),
    "vulkan": _("Vulkan loader"),
    "toolkit": _("SDL, Qt and GTK"),
    "kwin": _("KWin: applies to the whole session, can't be set for a game"),
    "xwayland": _("Xwayland: applies to the whole session, can't be set for a game"),
}
# Settings that must be on for a layer's flags to do anything
CONDITIONS: dict[str, Callable[[str, LutrisConfig], bool]] = {
    "gamescope": lambda _key, config: bool(config.system_config.get("gamescope")),
    "mangohud": lambda _key, config: bool(config.system_config.get("mangohud")),
    "dxvk": lambda _key, config: config.runner_slug == "steam" or bool(config.runner_config.get("dxvk")),
}
# Flags that a setting elsewhere in Lutris gets in the way of
WARNINGS = {"gamescope:--filter": get_filter_warning, "gamescope:--framerate-limit": get_framerate_warning}
NOT_SET = (_("Not set"), "")
SWITCHES = {
    "bool": [NOT_SET, (_("On"), "1"), (_("Off"), "0")],
    "tristate": [NOT_SET, (_("Auto"), "Auto"), (_("On"), "True"), (_("Off"), "False")],
}


def make_option(flag: Flag, profile: Profile, is_supported: bool) -> dict[str, Any]:
    """Describe a flag the way the options of runners are described."""
    help_text = escape(profile.get_help(flag), quote=False)
    if flag.layer not in ("proton", "nvidia", "mangohud", "toolkit", "vulkan"):
        help_text = (help_text + "\n\n" if help_text else "") + _("<b>Versions</b>: ") + str(flag.span)
    option: dict[str, Any] = {
        "option": flag.key,
        "label": flag.name,
        "section": SECTIONS[flag.layer] if is_supported else _("Set, but not used by this runner"),
        "type": "string",
        "default": "",
        "help": help_text,
        "advanced": is_supported and not flag.basic,
    }
    if flag.type == "info":
        option["type"] = "label"
    elif flag.type == "flag":
        option.update(type="bool", default=False)
    elif flag.choices:
        option.update(type="choice_with_entry", choices=[NOT_SET, *flag.choices])
    elif flag.type in SWITCHES:
        choices = SWITCHES[flag.type]
        if flag.target == "dxvk" and flag.type == "bool":
            choices = [NOT_SET, (_("On"), "True"), (_("Off"), "False")]
        option.update(type="choice", choices=choices)
    if is_supported and flag.layer in CONDITIONS:
        option["condition"] = CONDITIONS[flag.layer]
    if flag.key in WARNINGS:
        option["warning"] = WARNINGS[flag.key]
    if not is_supported:
        option["warning"] = (
            _("Not found in the selected version. Use %s instead.") % flag.replaced_by
            if flag.replaced_by
            else _("Not found in the selected version, so this probably does nothing.")
        )
    return option


def get_flag_options(profile: Profile, system_config: dict[str, Any]) -> list[dict[str, Any]]:
    """The options to show: what the profile supports, and before that, what is set in vain."""
    catalog = get_catalog().values()
    unused = [flag for flag in catalog if not profile.supports(flag) and get_value(flag, system_config) is not None]
    supported = [flag for flag in catalog if profile.supports(flag)]
    order = list(SECTIONS)
    supported.sort(key=lambda flag: (order.index(flag.layer), not flag.basic, flag.name))
    return [make_option(flag, profile, False) for flag in unused] + [
        make_option(flag, profile, True) for flag in supported
    ]


class FlagsBox(ConfigBox):
    """Unlike the other boxes, this finds out what its options are when it is first shown."""

    config_section = "flags"

    def __init__(
        self,
        config_level: str,
        lutris_config: LutrisConfig,
        on_setting_changed: Callable[[str], None] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(config_level, lutris_config, **kwargs)
        self.on_setting_changed = on_setting_changed
        self._shown: tuple | None = None
        self.generate_top_info_box(
            _(
                "The flags that the selected runner version understands. They are saved in 'Environment variables' "
                "and gamescope's 'Custom Settings' in the System options."
            )
        )
        self._permanent_children = self.get_children()

    def _get_state(self) -> tuple:
        """Everything the page depends on that can change in another tab."""
        config = self.lutris_config
        runner_config = {
            key: value
            for key, value in config.runner_config.items()
            if key.startswith(("version", "custom_wine_path", "dxvk", "vkd3d"))
        }
        system_config = {key: config.system_config.get(key) for key in ("env", "gamescope_flags")}
        return repr(runner_config), repr(system_config), self._get_compat_tool_dir()

    def _get_compat_tool_dir(self) -> str:
        """For a Steam game, the folder of the Proton build that Steam runs it with, if one is chosen"""
        config = self.lutris_config
        if config.runner_slug != "steam":
            return ""
        name = (config.extended.get("steam") or {}).get("compat_tool")
        try:
            if name is None:
                name = get_compat_tool(str(config.game_config.get("appid") or ""))
        except SteamConfigError:
            return ""
        return get_compat_tools().get(name, ("", ""))[1]

    def generate_widgets(self) -> None:
        self._shown = self._get_state()
        self._show_message(_("Looking at what the selected version supports…"))
        config = self.lutris_config
        AsyncCall(
            get_profile,
            self._on_profile_loaded,
            config.runner_slug,
            {**config.runner_config, "compat_tool_dir": self._get_compat_tool_dir()},
            dict(config.system_config.get("env") or {}),
        )

    def _show_message(self, message: str) -> None:
        self._widget_generator = None
        for child in self.get_children():
            if child not in self._permanent_children:
                child.destroy()
        self.no_options_label.set_text(message)
        self.no_options_label.show()

    def _on_profile_loaded(self, profile: Profile | None, error: Exception | None) -> None:
        if not profile:
            self._show_message(_("Can't find out what is supported: %s") % error)
            return
        if self._shown != self._get_state():
            self.generate_widgets()  # something changed in the meantime
            return
        self.options = get_flag_options(profile, self.lutris_config.system_config)
        self.config = self._read_values(self.lutris_config.system_config)
        self.raw_config = self._read_values(self.lutris_config.raw_system_config)
        self._widget_generator = FlagWidgetGenerator(self)
        super().generate_widgets()

    @staticmethod
    def _read_values(system_config: dict[str, Any]) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for key, flag in get_catalog().items():
            value = get_value(flag, system_config)
            if value is not None:
                values[key] = True if flag.type == "flag" else value
        return values

    def update_widgets(self) -> None:
        if self._shown and self._shown != self._get_state():
            self.generate_widgets()
        else:
            super().update_widgets()

    def store(self, key: str, value: str | bool | None) -> None:
        """Save a value in the setting it belongs to; an empty one removes it."""
        config = self.lutris_config
        flag = get_catalog()[key]
        text = "1" if value is True else str(value) if value else None
        set_value(flag, config.system_config, config.raw_system_config, text)
        config.update_cascaded_config()
        self.config.clear()
        self.config.update(self._read_values(config.system_config))
        self.raw_config.clear()
        self.raw_config.update(self._read_values(config.raw_system_config))
        self._shown = self._get_state()
        if self.on_setting_changed:
            self.on_setting_changed("gamescope_flags" if flag.target == "gamescope" else "env")


class FlagWidgetGenerator(ConfigWidgetGenerator):
    def build_option_widget(self, option: dict[str, Any], widget: Gtk.Widget | None, **kwargs: Any) -> Any:
        """Break long names between lines without a hyphen, which would look like part of the name."""
        super().build_option_widget(option, widget, **kwargs)
        attributes = Pango.AttrList()
        attributes.insert(Pango.attr_insert_hyphens_new(False))
        for child in self.wrapper.get_children():
            if isinstance(child, Gtk.Label):
                child.set_attributes(attributes)
        return widget

    def on_changed(self, option_key: str, new_value: Any) -> None:
        self.parent.store(option_key, new_value)
        self.reset_buttons[option_key].set_visible(option_key in self.raw_config)
        WidgetGenerator.on_changed(self, option_key, new_value)

    def on_reset_button_clicked(self, btn: Gtk.Button, option: dict[str, Any]) -> None:
        self.parent.store(option["option"], None)
        super().on_reset_button_clicked(btn, option)
