"""The Flags tab: the flags that work with the game's runner and settings, by purpose."""

from collections.abc import Callable
from gettext import gettext as _
from html import escape
from typing import Any

from gi.repository import GLib, Gtk, Pango

from lutris.config import LutrisConfig
from lutris.gui.config.boxes import ConfigBox, ConfigWidgetGenerator
from lutris.gui.config.widget_generator import WidgetGenerator
from lutris.util.flags.catalog import Flag, get_catalog
from lutris.util.flags.curated import DEFAULT_ON, RUNNER_OPTIONS
from lutris.util.flags.presentation import IN_USE, ORDER, UNDOCUMENTED, get_group, get_title
from lutris.util.flags.probe import Profile, get_profile
from lutris.util.flags.requirements import Situation, get_missing
from lutris.util.flags.values import PACKED, get_environment, get_switch_values, get_value, is_off, set_value
from lutris.util.game_tools import DLSS_SWAPPER, DLSS_SWAPPER_VARIABLES, TOOL_LAYERS
from lutris.util.gamescope_options import get_filter_warning, get_framerate_warning
from lutris.util.jobs import AsyncCall
from lutris.util.steam.compat_tools import get_compat_tools
from lutris.util.steam.launch_settings import SteamConfigError, get_compat_tool

# Flags that a setting elsewhere in Lutris gets in the way of
WARNINGS = {"gamescope:--filter": get_filter_warning, "gamescope:--framerate-limit": get_framerate_warning}
NOT_SET = (_("Not set"), "")
TRISTATE = [NOT_SET, (_("Auto"), "Auto"), (_("On"), "True"), (_("Off"), "False")]
# What these select brings settings of its own
COMPONENT_SWITCHES = ("PROTON_DXVK_", "PROTON_VKD3D_")


def _is_visible(key: str, config: LutrisConfig) -> bool:
    """Hide what does nothing with the current settings, unless it is set"""
    flag = get_catalog()[key]
    return not get_missing(flag, Situation(config)) or get_value(flag, config.system_config) is not None


def _get_warning(key: str, config: LutrisConfig) -> str | None:
    flag = get_catalog()[key]
    missing = get_missing(flag, Situation(config))
    if missing:
        return _("This does nothing now. It needs %s.") % escape(missing, quote=False)
    if flag.name in DLSS_SWAPPER_VARIABLES and config.system_config.get("tool:" + DLSS_SWAPPER):
        return _("Not used, because DLSS Swapper in the Game Tools sets this itself.")
    return WARNINGS[key](key, config) if key in WARNINGS else None


def make_option(flag: Flag, profile: Profile, is_supported: bool, is_set: bool = False) -> dict[str, Any]:
    """Describe a flag the way the options of runners are described."""
    description = profile.get_help(flag)
    details = [
        "<b>%s</b>" % escape(PACKED[flag.target][0] + ": " + flag.name if flag.target in PACKED else flag.name),
        escape(description, quote=False) or _("Its project doesn't describe it."),
    ]
    if flag.layer not in ("proton", "nvidia", "mangohud", "toolkit", "vulkan"):
        details.append(_("<b>Versions</b>: ") + str(flag.span))
    group = get_group(flag, description)
    option: dict[str, Any] = {
        "option": flag.key,
        "label": get_title(flag, description),
        "section": IN_USE if is_set or not is_supported else group,
        "group": group,
        "folded": group == UNDOCUMENTED and is_supported and not is_set,
        "type": "string",
        "default": "",
        "help": "\n\n".join(details),
        "advanced": is_supported and not flag.basic and not is_set and group != UNDOCUMENTED,
    }
    if get_switch_values(flag):
        option.update(type="bool", default=flag.name in DEFAULT_ON)
    elif flag.type == "file":
        option["type"] = "file"
    elif flag.choices:
        option.update(type="choice_with_entry", choices=[NOT_SET, *flag.choices])
    elif flag.type == "tristate":
        option.update(type="choice", choices=TRISTATE)
    if is_supported:
        option["visible"] = _is_visible
        option["warning"] = _get_warning
    else:
        option["warning"] = (
            _("Not found in the selected version. Use %s instead.") % flag.replaced_by
            if flag.replaced_by
            else _("Not found in the selected version, so this probably does nothing.")
        )
    return option


def get_flag_options(profile: Profile, system_config: dict[str, Any], runner: str = "wine") -> list[dict[str, Any]]:
    """The options to show: first what is set, and then what the profile supports, by purpose."""
    options = []
    for flag in get_catalog().values():
        if flag.type == "info" or flag.layer in TOOL_LAYERS or (flag.name in RUNNER_OPTIONS and runner != "steam"):
            continue  # it applies to the whole session, or is in the Game Tools or Runner options
        is_set = get_value(flag, system_config) is not None
        is_supported = profile.supports(flag)
        newer = next((other for other in get_catalog().values() if other.name == flag.replaced_by), None)
        if newer and not is_set and profile.supports(newer):
            continue  # the same thing under its old name
        if is_supported or is_set:
            options.append(make_option(flag, profile, is_supported, is_set))
    options.sort(key=lambda option: (ORDER.index(option["section"]), option["advanced"], option["label"].casefold()))
    return options


class MappedConfigBox(ConfigBox):
    """A page of flags, whose values are in system options. The values are copied from there for the widgets,
    and store() puts them back."""

    config_section = "mapped"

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
        self._permanent_children: list[Gtk.Widget] = []

    def _get_state(self) -> tuple:
        """Everything the page depends on that can change in another tab."""
        raise NotImplementedError

    def show_options(self) -> None:
        """Make new widgets for self.options"""
        self.config = self._read_values(self.lutris_config.system_config)
        self.raw_config = self._read_values(self.lutris_config.raw_system_config)
        self._widget_generator = FlagWidgetGenerator(self)
        super().generate_widgets()

    def _tidy(self) -> None:
        """Move what was typed elsewhere to its option on this page"""
        if self.lutris_config.use_own_options() and self.on_setting_changed:
            self.on_setting_changed("env")
            self.on_setting_changed("prefix_command")

    def update_widgets(self) -> None:
        if self._shown:
            self._tidy()
        if self._shown and self._shown != self._get_state():
            self.generate_widgets()
        else:
            super().update_widgets()

    def _show_message(self, message: str) -> None:
        self._widget_generator = None
        for child in self.get_children():
            if child not in self._permanent_children:
                child.destroy()
        self.no_options_label.set_text(message)
        self.no_options_label.show()

    def _read_values(self, system_config: dict[str, Any]) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for key, flag in get_catalog().items():
            value = get_value(flag, system_config)
            if value is not None:
                values[key] = not is_off(value) if get_switch_values(flag) else value
        return values

    def store(self, key: str, value: Any) -> None:
        """Save a value in the setting it belongs to; None removes it."""
        flag = get_catalog()[key]
        self._store_flag(flag, value)
        self._refresh_values()

    def _refresh_values(self) -> None:
        self.config.clear()
        self.config.update(self._read_values(self.lutris_config.system_config))
        self.raw_config.clear()
        self.raw_config.update(self._read_values(self.lutris_config.raw_system_config))

    def _store_flag(self, flag: Flag, value: str | bool | None) -> None:
        config = self.lutris_config
        switch = get_switch_values(flag)
        text = str(value) if value else None
        if switch and value is not None:
            # 'Off' is the same as not set, and safer, as some programs only look whether a variable exists
            text = switch[0] if value else switch[1] if flag.name in DEFAULT_ON else None
        set_value(flag, config.raw_system_config, text)
        config.update_cascaded_config()
        if switch and value is False and text is None:
            if not is_off(get_value(flag, config.system_config) or ""):  # it is on for the whole runner or system
                set_value(flag, config.raw_system_config, switch[1])
                config.update_cascaded_config()

    def filter_widget(self, option_container: Gtk.Widget) -> bool:
        """Search the group and the variable's name too, and in advanced flags"""
        option = option_container.lutris_option  # type:ignore[attr-defined]
        if not self._filter_text:
            return super().filter_widget(option_container)
        parts = [option["label"], option["option"]] + [option.get(key) or "" for key in ("section", "group", "help")]
        text = " ".join(parts).casefold()
        return all(word in text for word in self._filter_text.split())


class FlagsBox(MappedConfigBox):
    """Unlike the other boxes, this finds out what its options are when it is first shown."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.generate_top_info_box(
            _(
                "What the selected version supports and works with the current settings. Turning something on can "
                "show more. Point at an option to see its variable and details; searching also finds advanced ones."
            )
        )
        self._permanent_children = self.get_children()

    def _get_state(self) -> tuple:
        config = self.lutris_config
        runner_config = {
            key: value
            for key, value in config.runner_config.items()
            if key.startswith(("version", "custom_wine_path", "dxvk", "vkd3d"))
        }
        system_config = {key: value for key, value in config.system_config.items() if key == "env" or ":" in key}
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
        self._tidy()
        self._shown = self._get_state()
        self._show_message(_("Looking at what the selected version supports…"))
        config = self.lutris_config
        AsyncCall(
            get_profile,
            self._on_profile_loaded,
            config.runner_slug,
            {**config.runner_config, "compat_tool_dir": self._get_compat_tool_dir()},
            get_environment(config.system_config),
        )

    def _on_profile_loaded(self, profile: Profile | None, error: Exception | None) -> None:
        if not profile:
            self._show_message(_("Can't find out what is supported: %s") % error)
            return
        if self._shown != self._get_state():
            self.generate_widgets()  # something changed in the meantime
            return
        self.options = get_flag_options(
            profile, self.lutris_config.system_config, self.lutris_config.runner_slug or ""
        )
        self.show_options()

    def store(self, key: str, value: Any) -> None:
        super().store(key, value)
        self._shown = self._get_state()
        if get_catalog()[key].name.startswith(COMPONENT_SWITCHES):
            GLib.idle_add(self.generate_widgets)


class FlagWidgetGenerator(ConfigWidgetGenerator):
    def build_option_widget(self, option: dict[str, Any], widget: Gtk.Widget | None, **kwargs: Any) -> Any:
        """Break long names between lines without a hyphen, which would look like part of the name."""
        super().build_option_widget(option, widget, **kwargs)
        attributes = Pango.AttrList()
        attributes.insert(Pango.attr_insert_hyphens_new(False))
        for child in self.wrapper.get_children():
            if isinstance(child, Gtk.Label):
                child.set_attributes(attributes)
                child.set_size_request(320, -1)
                child.set_max_width_chars(36)
        return widget

    def on_changed(self, option_key: str, new_value: Any) -> None:
        self.parent.store(option_key, new_value)
        self.reset_buttons[option_key].set_visible(option_key in self.raw_config)
        WidgetGenerator.on_changed(self, option_key, new_value)

    def on_reset_button_clicked(self, btn: Gtk.Button, option: dict[str, Any]) -> None:
        self.parent.store(option["option"], None)
        super().on_reset_button_clicked(btn, option)
