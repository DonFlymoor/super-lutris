"""The Steam tab: what Steam itself uses to start a game."""

import time
from collections.abc import Callable
from gettext import gettext as _

from gi.repository import Gtk

from lutris.config import LutrisConfig
from lutris.gui.config.boxes import VBox
from lutris.runners.steam import is_running
from lutris.util import system
from lutris.util.steam import launch_settings, managed_launch
from lutris.util.steam.compat_tools import get_compat_tools

UNCHANGED = "-"  # can't be a tool's name, as the ID of the entry that leaves Steam's setting alone
SHUTDOWN_TIMEOUT = 60


def restart_steam_and_apply(appid: str, config: LutrisConfig) -> None:
    """Close Steam, change its settings, and start it again. Call this from a thread."""
    steam = system.find_required_executable("steam")
    system.spawn([steam, "-shutdown"])
    deadline = time.monotonic() + SHUTDOWN_TIMEOUT
    while is_running():
        if time.monotonic() > deadline:
            raise launch_settings.SteamRunningError(_("Steam didn't close"))
        time.sleep(0.5)
    try:
        managed_launch.apply(appid, config, steam_is_running=False)
    finally:
        system.spawn([steam])


class SteamBox(VBox):
    def __init__(self, lutris_config: LutrisConfig, on_tool_changed: Callable[[], None] | None = None) -> None:
        super().__init__(spacing=10, margin=15)
        self.lutris_config = lutris_config
        self.on_tool_changed = on_tool_changed
        self.appid = str(lutris_config.game_config.get("appid") or "")
        self.current_options = ""
        steam = lutris_config.extended.get("steam") or {}
        current_tool = ""
        error = ""
        try:
            self.current_options = launch_settings.get_launch_options(self.appid)
            current_tool = launch_settings.get_compat_tool(self.appid)
        except launch_settings.SteamConfigError as ex:
            error = str(ex)

        tools = get_compat_tools()
        tool_box = Gtk.Box(spacing=12)
        tool_box.pack_start(Gtk.Label(label=_("Compatibility tool")), False, False, 0)
        self.tool_combo = Gtk.ComboBoxText()
        current_label = tools[current_tool][0] if current_tool in tools else current_tool or _("Steam decides")
        self.tool_combo.append(UNCHANGED, _("Leave as it is in Steam (%s)") % current_label)
        self.tool_combo.append("", _("Steam decides"))
        for name, (label, _folder) in tools.items():
            self.tool_combo.append(name, label)
        chosen = steam.get("compat_tool", UNCHANGED)
        if not self.tool_combo.set_active_id(chosen):
            self.tool_combo.append(chosen, _("%s (not installed)") % chosen)
            self.tool_combo.set_active_id(chosen)
        self.tool_combo.connect("changed", self.on_changed)
        tool_box.pack_start(self.tool_combo, True, True, 0)
        self.pack_start(tool_box, False, False, 0)

        self.manage_check = Gtk.CheckButton(label=_("Add this game's Lutris options to its launch options in Steam"))
        self.manage_check.set_active(bool(steam.get("manage")))
        self.manage_check.connect("toggled", self.on_changed)
        self.pack_start(self.manage_check, False, False, 0)

        self.preview_label = Gtk.Label(xalign=0, wrap=True, selectable=True)
        self.pack_start(self.preview_label, False, False, 0)
        self.note_label = Gtk.Label(xalign=0, wrap=True)
        self.note_label.get_style_context().add_class("dim-label")
        self.pack_start(self.note_label, False, False, 0)
        if error:
            self.note_label.set_text(error)
            self.tool_combo.set_sensitive(False)
            self.manage_check.set_sensitive(False)
        else:
            self.note_label.set_text(
                _(
                    "Lutris adds the environment variables, arguments, gamescope, GameMode and MangoHud, also when "
                    "you start the game in Steam. What you typed in Steam stays, but variables that Lutris sets "
                    "too get Lutris' value. Lutris puts a small launcher into Steam's launch options for this, "
                    "which Steam only takes over while it is closed; later changes apply at the next start, even "
                    "while Steam is running."
                )
            )
        self.update_widgets()

    def on_changed(self, _widget: Gtk.Widget) -> None:
        steam = dict(self.lutris_config.extended.get("steam") or {})
        steam["manage"] = self.manage_check.get_active()
        tool = self.tool_combo.get_active_id()
        if tool == UNCHANGED:
            steam.pop("compat_tool", None)
        else:
            steam["compat_tool"] = tool
        if not steam["manage"]:
            del steam["manage"]
        self.lutris_config.extended["steam"] = steam
        self.update_widgets()
        if self.on_tool_changed:
            self.on_tool_changed()

    def update_widgets(self) -> None:
        config, current = self.lutris_config, self.current_options
        text = managed_launch.get_wanted_options(config, current, self.appid)
        text = _("Launch options in Steam: %s") % (text or _("none"))
        if managed_launch.adds_options(config) and managed_launch.uses_launcher(config, self.appid):
            added = managed_launch.get_lutris_additions(config, current)
            text += "\n" + _("Added by the launcher when the game starts: %s") % (str(added) or _("nothing"))
        own = managed_launch.get_own_options(self.lutris_config, self.current_options)
        has_two = "gamescope" in own.wrapper and self.lutris_config.system_config.get("gamescope")
        if self.manage_check.get_active() and has_two:
            text += "\n\n" + _(
                "Your launch options in Steam already start gamescope, so Lutris' gamescope settings are not used. "
                "Remove gamescope there to use them."
            )
        self.preview_label.set_text(text)
