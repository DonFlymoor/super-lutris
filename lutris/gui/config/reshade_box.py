"""The ReShade tab: what to install in a game's folder. Saving the game installs it."""

import copy
import os
from gettext import gettext as _
from html import escape
from typing import Any

from gi.repository import Gtk

from lutris.config import LutrisConfig
from lutris.gui.config.flags_box import MappedConfigBox
from lutris.gui.widgets.utils import open_uri
from lutris.util import reshade
from lutris.util.flags.requirements import Situation
from lutris.util.jobs import AsyncCall
from lutris.util.shaderdeck.hdr import DEFAULT_NITS, MAX_NITS, MIN_NITS
from lutris.util.shaderdeck.shaders import SHADER_PACKS, STANDARD_PACK

APIS = [
    (_("DirectX 10, 11 and 12 (dxgi.dll)"), "dxgi.dll"),
    (_("DirectX 11 (d3d11.dll)"), "d3d11.dll"),
    (_("DirectX 9"), "d3d9.dll"),
    (_("OpenGL"), "opengl32.dll"),
    (_("Vulkan"), "vulkan-1.dll"),
]


def _is_enabled(_key: str, config: LutrisConfig) -> bool:
    return bool(reshade.get_wanted(config).get("enabled"))


def _has_renodx(_key: str, config: LutrisConfig) -> bool:
    wanted = reshade.get_wanted(config)
    return bool(wanted.get("enabled") and wanted.get("renodx"))


def get_options(info: reshade.Info) -> list[dict[str, Any]]:
    """Describe what can be installed the way the options of runners are described."""

    def get_renodx_warning(_key: str, config: LutrisConfig) -> str | None:
        warnings = [info.rules.warnings.get("renodx") or ""]
        wanted = reshade.get_wanted(config)
        if not wanted.get("renodx_file"):
            if not info.mod:
                warnings.append(_("There is no RenoDX mod for this game."))
            elif not info.mod.url:
                warnings.append(_("Download it from %s, and then select the file below.") % info.mod.source_url)
        if wanted.get("renodx") and config.runner_slug == "wine" and not Situation(config).hdr:
            warnings.append(_("It needs HDR, which is off for this game."))
        return escape(" ".join(filter(None, warnings)), quote=False) or None

    def is_enable_visible(key: str, config: LutrisConfig) -> bool:
        return not info.anticheat or _is_enabled(key, config) or bool(reshade.get_wanted(config).get("allow_anticheat"))

    game, main, renodx = info.game, _("ReShade"), _("RenoDX")
    api_name = next((label for label, proxy in APIS if proxy == info.proxy), info.proxy)
    detected = "%s, %s" % (info.api, info.proxy) if info.api else api_name
    options: list[dict[str, Any]] = []
    if info.anticheat:
        options.append(
            {
                "section": main,
                "option": "allow_anticheat",
                "type": "bool",
                "label": _("Allow ReShade despite the anti-cheat"),
                "default": False,
                "warning": _("<b>You can get banned.</b> This game uses %s.") % escape(info.anticheat),
            }
        )
    options += [
        {
            "section": main,
            "option": "enabled",
            "type": "bool",
            "label": _("Enable ReShade"),
            "default": False,
            "visible": is_enable_visible,
            "warning": escape(info.rules.warnings.get("reshade") or "", quote=False) or None,
            "help": _("Installs the official ReShade with add-on support. In the game, the Home key opens its menu."),
        },
        {
            "section": main,
            "option": "auto_update",
            "type": "bool",
            "label": _("Update automatically"),
            "default": True,
            "visible": _is_enabled,
            "help": _("Once a day, when Lutris starts. This includes RenoDX, shaders and add-ons."),
        },
        {
            "section": main,
            "option": "api",
            "type": "choice",
            "label": _("Graphics API"),
            "choices": [(_("Automatic (%s)") % detected, ""), *APIS],
            "default": "",
            "visible": _is_enabled,
            "help": _("Change this if ReShade doesn't show up in the game."),
        },
        {
            "section": main,
            "option": "exe",
            "type": "choice",
            "label": _("Program"),
            "choices": [
                (_("Automatic (%s)") % game.executable.name, ""),
                *((str(path.relative_to(game.install_dir)), str(path)) for path in game.executables),
            ],
            "default": "",
            "advanced": True,
            "visible": _is_enabled,
            "help": _("The program that shows the game. ReShade goes into its folder."),
        },
        {
            "section": main,
            "option": "settings_file",
            "type": "file",
            "label": _("Settings file"),
            "visible": _is_enabled,
            "help": _("A ReShade.ini whose settings are put into this game's ReShade.ini, when you select it."),
        },
        {
            "section": main,
            "option": "preset",
            "type": "file",
            "label": _("Preset"),
            "visible": _is_enabled,
            "help": _("A preset (.ini) to use. ReShade saves the changes you make in the game to this file."),
        },
        {
            "section": renodx,
            "option": "renodx",
            "type": "bool",
            "label": _("Enable RenoDX (%s)") % (info.mod.name if info.mod else _("no mod found")),
            "default": False,
            "visible": _is_enabled,
            "warning": get_renodx_warning,
            "help": "\n\n".join(
                [
                    _("Replaces the game's HDR, or adds HDR, with a mod made for this game or its engine."),
                    *(escape(note.text, quote=False) for note in info.rules.notes_for("renodx")),
                ]
            ),
        },
        {
            "section": renodx,
            "option": "peak_nits",
            "type": "range",
            "min": MIN_NITS,
            "max": MAX_NITS,
            "label": _("Peak brightness (nits)"),
            "default": info.peak or DEFAULT_NITS,
            "visible": _has_renodx,
            "help": _("The brightest your screen can show. The default comes from KDE's settings or the screen."),
        },
        {
            "section": renodx,
            "option": "renodx_file",
            "type": "file",
            "label": _("Downloaded mod"),
            "visible": _has_renodx,
            "advanced": bool(info.mod and info.mod.url and not info.rules.warnings.get("renodx")),
            "help": _("A RenoDX add-on or its ZIP file that you downloaded, for example from Nexus Mods."),
        },
    ]
    for pack in SHADER_PACKS:
        if pack.id != STANDARD_PACK:  # it comes with the others
            options.append(
                {
                    "section": _("Shaders: %s") % pack.category,
                    "folded": pack.category != "HDR",
                    "option": pack.component,
                    "type": "bool",
                    "label": pack.name,
                    "default": False,
                    "visible": _is_enabled,
                    "help": escape("%s\n\n%s" % (pack.description, pack.url), quote=False),
                }
            )
    for addon in info.addons:
        if addon.download(info.bits):
            text = "\n\n".join(filter(None, [addon.description, addon.note, addon.repository]))
            options.append(
                {
                    "section": _("Add-ons"),
                    "folded": True,
                    "option": addon.component,
                    "type": "bool",
                    "label": addon.name,
                    "default": False,
                    "visible": _is_enabled,
                    "help": escape(text, quote=False),
                }
            )
    return options


class ReshadeBox(MappedConfigBox):
    def __init__(self, config_level: str, lutris_config: LutrisConfig, name: str) -> None:
        super().__init__(config_level, lutris_config)
        self.name = name
        self.info: reshade.Info | None = None
        self.wanted: dict[str, Any] = lutris_config.extended.setdefault("reshade", {})
        self._saved = copy.deepcopy(self.wanted)
        self.status = Gtk.Label(xalign=0, wrap=True, visible=True)
        self.buttons = Gtk.Box(spacing=6, no_show_all=True)
        for label, callback in (
            (_("Update now"), self.on_update_clicked),
            (_("Edit ReShade.ini"), self.on_edit_clicked),
            (_("Open the folder"), self.on_folder_clicked),
        ):
            button = Gtk.Button(label=label, visible=True)
            button.connect("clicked", callback)
            self.buttons.pack_start(button, False, False, 0)
        top = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=6, visible=True)
        top.pack_start(self.status, False, False, 0)
        top.pack_start(self.buttons, False, False, 0)
        self.pack_start(top, False, False, 0)
        self._permanent_children = self.get_children()

    @property
    def has_changes(self) -> bool:
        return self.wanted != self._saved

    def _get_state(self) -> tuple:
        config = self.lutris_config
        return self.wanted.get("exe"), config.game_config.get("exe"), config.game_config.get("appid")

    def _read_values(self, _system_config: dict[str, Any]) -> dict[str, Any]:
        return dict(self.wanted)

    def generate_widgets(self) -> None:
        self._shown = self._get_state()
        self._show_message(_("Looking at the game…"))
        AsyncCall(reshade.inspect, self._on_inspected, self.lutris_config, self.name)

    def _on_inspected(self, info: reshade.Info | None, error: Exception | None) -> None:
        self.info = info
        if not info:
            self._show_message(str(error or _("ReShade is for Windows games, and no Windows program was found.")))
            return
        self.options = get_options(info)
        self.show_options()
        self._update_status()

    def _update_status(self) -> None:
        install = self.info.install if self.info else None
        self.buttons.set_visible(bool(install))
        if install:
            names = ["ReShade " + (install.reshade_version or "")]
            if install.renodx_name:
                names.append("RenoDX (%s)" % install.renodx_name)
            self.status.set_text(_("Installed: %s. Changes are made when you save.") % ", ".join(names))
        else:
            self.status.set_text(_("Not installed. What you select is installed when you save."))

    def store(self, key: str, value: Any) -> None:
        if value is None:
            self.wanted.pop(key, None)
        else:
            self.wanted[key] = value
        if self.info:  # Steam needs to know this before it is installed
            self.wanted["proxy"] = self.wanted.get("api") or self.info.proxy
        self._refresh_values()

    def on_update_clicked(self, button: Gtk.Button) -> None:
        def on_updated(changed: list[str] | None, error: Exception | None) -> None:
            button.set_sensitive(True)
            self._update_status()
            if error or not changed:
                self.status.set_text(str(error or _("Everything is up to date.")))

        button.set_sensitive(False)
        self.status.set_text(_("Updating…"))
        AsyncCall(reshade.update, on_updated, self.lutris_config, self.name, callback_target=self)

    def on_edit_clicked(self, _button: Gtk.Button) -> None:
        if self.info:
            open_uri("file://%s" % reshade.get_settings_path(self.info.game))

    def on_folder_clicked(self, _button: Gtk.Button) -> None:
        if self.info:
            open_uri("file://%s" % os.path.dirname(self.info.game.id))
