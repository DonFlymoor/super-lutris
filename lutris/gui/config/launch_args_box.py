"""The Launch arguments tab: suggestions for one game, as a list of checkboxes."""

from collections.abc import Callable
from gettext import gettext as _

from gi.repository import Gdk, Gtk

from lutris.config import LutrisConfig, find_option
from lutris.game import Game
from lutris.gui.config.boxes import VBox
from lutris.util import launch_string
from lutris.util.jobs import AsyncCall
from lutris.util.launch_args import PAGE_URL, find_steam_game, is_enabled, parse_suggestions, set_enabled


class LaunchArgsBox(VBox):
    def __init__(
        self,
        lutris_config: LutrisConfig,
        game: Game | None,
        on_setting_changed: Callable[[str, str], None] | None = None,
    ) -> None:
        super().__init__(spacing=10, margin=15)
        self.lutris_config = lutris_config
        self.game = game
        self.on_setting_changed = on_setting_changed
        self.checkboxes: dict[str, Gtk.CheckButton] = {}
        self._updating = False
        saved = lutris_config.extended.get("launch_args") or {}

        search_box = Gtk.Box(spacing=6)
        self.name_entry = Gtk.Entry(text=saved.get("title") or (game.name if game else "") or "")
        self.name_entry.set_placeholder_text(_("Name of the game"))
        self.name_entry.connect("activate", self.on_confirm)
        self.confirm_button = Gtk.Button(label=_("Confirm"))
        self.confirm_button.connect("clicked", self.on_confirm)
        search_box.pack_start(self.name_entry, True, True, 0)
        search_box.pack_start(self.confirm_button, False, False, 0)
        self.pack_start(search_box, False, False, 0)

        self.status_label = Gtk.Label(xalign=0, wrap=True)
        self.pack_start(self.status_label, False, False, 0)

        self.import_box = Gtk.Box(spacing=6, no_show_all=True)
        self.page_button = Gtk.LinkButton.new_with_label(PAGE_URL % "", _("Open the page"))
        self.paste_button = Gtk.Button(label=_("Paste the copied page"))
        self.paste_button.connect("clicked", self.on_paste)
        for button in (self.page_button, self.paste_button):
            button.show()
            self.import_box.pack_start(button, False, False, 0)
        self.pack_start(self.import_box, False, False, 0)

        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.pack_start(self.list_box, False, False, 0)
        if saved.get("appid"):
            self.show_game(saved["appid"], saved.get("title") or "")
        else:
            self.status_label.set_text(_("Enter the name of the game to get a list of launch arguments for it."))

    def on_confirm(self, _widget: Gtk.Widget) -> None:
        name = self.name_entry.get_text().strip()
        if not name:
            return
        saved = self.lutris_config.extended.get("launch_args") or {}
        if name.casefold() == str(saved.get("title") or "").casefold():
            self.show_game(saved["appid"], saved["title"])
            return
        if self.game and self.game.service == "steam" and name == self.game.name:
            self.on_game_found((str(self.game.appid), name), None)
            return
        self.confirm_button.set_sensitive(False)
        self.status_label.set_text(_("Looking for the game…"))
        AsyncCall(find_steam_game, self.on_game_found, name)

    def on_game_found(self, found: tuple[str, str] | None, error: Exception | None) -> None:
        self.confirm_button.set_sensitive(True)
        if error or not found:
            self.status_label.set_text(_("No game on Steam was found with this name."))
            return
        appid, title = found
        saved = self.lutris_config.extended.get("launch_args") or {}
        if saved.get("appid") != appid:
            self.lutris_config.extended["launch_args"] = {"appid": appid, "title": title, "suggestions": []}
        self.name_entry.set_text(title)
        self.show_game(appid, title)

    def show_game(self, appid: str, title: str) -> None:
        self.page_button.set_uri(PAGE_URL % appid)
        self.import_box.show()
        suggestions = self.lutris_config.extended["launch_args"].get("suggestions") or []
        if suggestions:
            self.status_label.set_text(_("Launch arguments for %s, from Vanilla Slops:") % title)
        else:
            self.status_label.set_text(
                _(
                    "Found %s. Vanilla Slops only answers browsers, so open its page, select everything "
                    "(Ctrl+A), copy it (Ctrl+C), and paste it here. This is needed once per game."
                )
                % title
            )
        self.show_suggestions(suggestions)

    def on_paste(self, _button: Gtk.Button) -> None:
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).request_text(lambda _clipboard, text: self.import_text(text or ""))

    def import_text(self, text: str) -> None:
        suggestions = parse_suggestions(text)
        if not suggestions:
            self.status_label.set_text(_("There are no launch arguments in the copied text."))
            return
        saved = self.lutris_config.extended["launch_args"]
        saved["suggestions"] = suggestions
        self.show_game(saved["appid"], saved["title"])

    def show_suggestions(self, suggestions: list[dict[str, str]]) -> None:
        for child in self.list_box.get_children():
            child.destroy()
        self.checkboxes = {}
        has_args = bool(
            self.game and self.game.has_runner and find_option(self.game.runner.game_options, "args") is not None
        )
        for suggestion in suggestions:
            command = suggestion["command"]
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            checkbox = Gtk.CheckButton(label=command)
            checkbox.get_child().set_line_wrap(True)
            if launch_string.parse(command).args and not has_args:
                checkbox.set_sensitive(False)
                checkbox.set_tooltip_text(_("This runner has no option for arguments."))
            row.pack_start(checkbox, False, False, 0)
            description = Gtk.Label(
                label=suggestion.get("description") or _("No description"), xalign=0, wrap=True, margin_start=26
            )
            description.get_style_context().add_class("dim-label")
            row.pack_start(description, False, False, 0)
            self.list_box.pack_start(row, False, False, 0)
            self.checkboxes[command] = checkbox
        self.update_widgets()
        for checkbox in self.checkboxes.values():
            checkbox.connect("toggled", self.on_toggled)
        self.list_box.show_all()

    def on_toggled(self, checkbox: Gtk.CheckButton) -> None:
        if self._updating:
            return
        changed = set_enabled(checkbox.get_label(), self.lutris_config, checkbox.get_active())
        self.update_widgets()
        if self.on_setting_changed:
            for section, option in changed:
                self.on_setting_changed(section, option)

    def update_widgets(self) -> None:
        """Show what is set now, which can have changed in another tab"""
        self._updating = True
        for command, checkbox in self.checkboxes.items():
            checkbox.set_active(is_enabled(command, self.lutris_config))
        self._updating = False
