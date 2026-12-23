"""Installs and updates ReShade, RenoDX, shader packs and add-ons for a game, with the code in lutris/util/shaderdeck.

What the user wants is in the game's extended configuration, under 'reshade'; sync() makes the game's folder match:
    enabled, auto_update (missing is on), allow_anticheat
    exe: the program that gets ReShade, if not the one found
    api: the DLL to install ReShade as, if not the one found
    proxy: the DLL that is used, for the launch
    renodx, renodx_file: use RenoDX; a downloaded add-on to use instead of the one found
    peak_nits, settings_file, preset
    shaders:<id>, addon:<id>: true for each to install
    installed: the program it was installed for
"""

import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from functools import cached_property
from gettext import gettext as _
from pathlib import Path
from typing import Any

from gi.repository import GLib

from lutris import settings
from lutris.config import LutrisConfig
from lutris.database.games import get_games
from lutris.runners import import_runner
from lutris.util import extended_config, system
from lutris.util.log import logger
from lutris.util.shaderdeck import net, updates
from lutris.util.shaderdeck.addons import Addon, AddonService
from lutris.util.shaderdeck.api_detection import detect_graphics_api
from lutris.util.shaderdeck.catalog import CatalogService
from lutris.util.shaderdeck.discovery import detect_engine, find_windows_executables
from lutris.util.shaderdeck.hdr import connected_outputs, display_peak_nits, edid_peak_nits, kwin_peak_overrides
from lutris.util.shaderdeck.installer import (
    FileConflict,
    Installer,
    InstallError,
    InstallStore,
    is_newer_version,
    pe_architecture,
    remote_artifact_version,
    sha256,
)
from lutris.util.shaderdeck.manifest import ManifestService, recommendation_for
from lutris.util.shaderdeck.models import Game, GameInstall, RenoDxMod
from lutris.util.shaderdeck.rules import GameRules, RulesService, rules_executable
from lutris.util.shaderdeck.shaders import PACKS_BY_ID, STANDARD_PACK, ShaderPackService
from lutris.util.shaderdeck.vulkan import windows_path
from lutris.util.wine.d3d_extras import D3DExtrasManager

DEFAULT_PROXY = "dxgi.dll"
COMPILER = "d3dcompiler_47.dll"
RUNNERS = ("wine", "steam")
COMPATIBILITY_URL = "https://raw.githubusercontent.com/crosire/reshade-shaders/list/Compatibility.ini"
UPDATE_INTERVAL = 24 * 60 * 60
# File and folder names that show that a game has an anti-cheat
ANTI_CHEATS = {
    "easyanticheat": "Easy Anti-Cheat",
    "start_protected_game.exe": "Easy Anti-Cheat",
    "battleye": "BattlEye",
    "anticheatexpert": "Anti-Cheat Expert",
    "gameguard": "nProtect GameGuard",
    "eaanticheat.installer.exe": "EA AntiCheat",
    "mhypbase.dll": "HoYoverse",
    "hoyokprotect.sys": "HoYoverse",
    "mhyprot3.sys": "HoYoverse",
}


class Services:
    """ShaderDeck's services, with their files in Lutris' folders"""

    def __init__(self) -> None:
        cache = Path(settings.CACHE_DIR) / "reshade"
        net.configure(cache)
        self.rules = RulesService()
        self.store = InstallStore(Path(settings.DATA_DIR) / "reshade" / "installs.json")
        self.installer = Installer(cache, self.store, self.rules)
        self.shaders = ShaderPackService(cache, self.installer)
        self.addons = AddonService(self.installer)
        self.catalog = CatalogService(cache)
        self.manifests = ManifestService(cache)


_services: Services | None = None
_services_lock = threading.Lock()
# sync() and update() of one game take turns: the save, "Update now" and the daily update run in threads of their own
_game_locks: dict[str, threading.Lock] = {}


def get_services() -> Services:
    """The one Services, even when threads ask for it at the same time, so that they share its store's lock"""
    global _services
    with _services_lock:
        if _services is None:
            _services = Services()
        return _services


def _game_lock(config: LutrisConfig) -> threading.Lock:
    with _services_lock:
        return _game_locks.setdefault(config.game_config_id or "", threading.Lock())


def get_wanted(config: LutrisConfig) -> dict[str, Any]:
    return config.extended.get("reshade") or {}


def get_dll_overrides(config: LutrisConfig) -> dict[str, str]:
    """Makes Wine load ReShade's DLL and the shader compiler from the game's folder"""
    wanted = get_wanted(config)
    if not wanted.get("enabled"):
        return {}
    return {os.path.splitext(dll)[0]: "n,b" for dll in (wanted.get("proxy") or DEFAULT_PROXY, COMPILER)}


# Folders in a Wine prefix that hold games, rather than being a game's own
CONTAINERS = {
    "program files",
    "program files (x86)",
    "programdata",
    "games",
    "gog games",
    "users",
    "appdata",
    "local",
    "roaming",
    "programs",
    "desktop",
    "documents",
    "my documents",
}


def get_folder_in_prefix(start: str) -> str:
    """The game's own folder for a program in a Wine prefix's drive_c, or an empty string. Lutris often has
    the prefix as the game's folder, which also holds Windows and maybe other games."""
    parts = Path(start).parts
    drive = next((index for index in range(len(parts) - 1, -1, -1) if parts[index].lower() == "drive_c"), None)
    if drive is None:
        return ""
    inside = parts[drive + 1 : -1]  # the folders between drive_c and the program
    depth, previous = 1, ""
    for part in inside:
        if part.lower() not in CONTAINERS and previous != "users":  # the folder after users is a user's name
            break
        depth, previous = depth + 1, part.lower()
    if not inside or depth > len(inside):
        return os.path.dirname(start)
    return str(Path(*parts[: drive + 1 + depth]))


def get_game(config: LutrisConfig, name: str, exe: str | None = None) -> Game | None:
    """Find the game's folder and the program that draws it, or None if there is no Windows program.
    exe is the program to use, if it is still there."""
    runner = import_runner(config.runner_slug)(config)
    folder, start, prefix = runner.game_path, "", ""
    if config.runner_slug == "wine":
        start, prefix = runner.game_exe or "", runner.prefix_path or ""
        if start and not (folder and Path(start).is_relative_to(folder)):
            folder = os.path.dirname(start)
        own = get_folder_in_prefix(start) if start else ""
        if own and folder and Path(own).is_relative_to(folder) and own != os.path.normpath(folder):
            folder = own
    elif folder and runner.appid:
        prefix = os.path.join(folder, "../../compatdata", str(runner.appid), "pfx")
    if not folder or not os.path.isdir(folder):
        return None
    install_dir = Path(folder)
    executables = find_windows_executables(install_dir)
    chosen = exe if exe and os.path.isfile(exe) else get_wanted(config).get("exe")
    current = Path(start) if start.lower().endswith(".exe") and os.path.isfile(start) else None
    if chosen and os.path.isfile(chosen):
        executable = Path(chosen)
    else:
        shipping = [path for path in executables if path.name.lower().endswith("-shipping.exe")]
        rules = get_services().rules.current.lookup(name)
        executable = rules_executable(rules, install_dir, executables, current)[0]
        # An Unreal game's own program only starts the real one
        executable = executable or next(iter(shipping), None) or current or next(iter(executables), None)
    if not executable:
        return None
    return Game(
        id=str(executable),
        name=name,
        store=config.runner_slug or "",
        install_dir=install_dir,
        executable=executable,
        prefix=Path(os.path.normpath(prefix)) if prefix and os.path.isdir(prefix) else None,
        app_id=str(config.game_config.get("appid") or "") or None,
        executables=executables,
        engine=detect_engine(install_dir, executables),
    )


def get_compatibility(executable: Path) -> dict[str, str]:
    """What ReShade's own list says about a program"""
    try:
        text = net.fetch(COMPATIBILITY_URL).decode("utf-8-sig", "replace")
    except OSError:
        return {}
    match = re.search(r"^\[%s\]\s*$(.*?)(?=^\[|\Z)" % re.escape(executable.name), text, re.M | re.S | re.I)
    return dict(re.findall(r"^(\w+)=(\S+)", match[1], re.M)) if match else {}


def find_anticheat(install_dir: Path, compatibility: dict[str, str]) -> str:
    """The name of the game's anti-cheat, or an empty string"""
    if compatibility.get("Banned") == "1":
        return _("an anti-cheat, according to ReShade's own list")
    for folder, folders, files in os.walk(install_dir):
        for name in folders + files:
            if name.lower() in ANTI_CHEATS:
                return ANTI_CHEATS[name.lower()]
        if len(Path(folder).relative_to(install_dir).parts) >= 3:
            folders.clear()
    return ""


@dataclass
class Info:
    """Everything there is to know about a game before installing. Making one takes a while."""

    game: Game
    rules: GameRules = field(default_factory=GameRules)
    mod: RenoDxMod | None = None
    api: str = ""
    proxy: str = DEFAULT_PROXY
    anticheat: str = ""
    addons: list[Addon] = field(default_factory=list)
    peak: int | None = None

    @cached_property
    def bits(self) -> int:
        return pe_architecture(self.game.executable)

    @property
    def install(self) -> GameInstall | None:
        return get_services().store.get(self.game.id)


def inspect(config: LutrisConfig, name: str, exe: str | None = None) -> Info | None:
    """Raises InstallError if the program isn't one ReShade can be installed for"""
    services = get_services()
    services.rules.fetch()
    game = get_game(config, name, exe)
    if not game or not game.executable:
        return None
    rules = services.rules.current.lookup(name)
    manifest = services.manifests.fetch()
    try:
        mods = services.rules.current.merge_renodx(services.catalog.fetch())
    except OSError as ex:
        logger.warning("Can't get the list of RenoDX mods: %s", ex)
        mods = []
    compatibility = get_compatibility(game.executable)
    recommendation = recommendation_for(manifest, game)
    proxy = (recommendation and recommendation.proxy) or rules.proxy
    api = rules.graphics_api or ""
    if not proxy:
        detected = detect_graphics_api(game.executable, game.install_dir)
        if detected:
            api, proxy = detected.api, detected.proxy
    if not proxy and compatibility.get("RenderApi"):
        api = compatibility["RenderApi"]
        proxy = {"D3D9": "d3d9.dll", "OpenGL": "opengl32.dll", "Vulkan": "vulkan-1.dll"}.get(api)
    info = Info(
        game=game,
        rules=rules,
        mod=updates.resolve_renodx(manifest, game, mods, rules),
        api=api,
        proxy=proxy or DEFAULT_PROXY,
        anticheat=find_anticheat(game.install_dir, compatibility),
        addons=services.addons.catalog(),
        peak=get_peak_nits(),
    )
    _ = info.bits  # read here, in the thread, as the tab needs it and the program may not be one ReShade supports
    return info


def get_peak_nits() -> int | None:
    """The peak brightness of KDE's main monitor, or else of the brightest one"""
    try:
        outputs = json.loads(system.read_process_output(["kscreen-doctor", "-j"]))["outputs"]
        main = min((output for output in outputs if output["enabled"]), key=lambda output: output["priority"])["name"]
        config = Path(GLib.get_user_config_dir()) / "kwinoutputconfig.json"
        return kwin_peak_overrides(config).get(main) or edid_peak_nits(
            (connected_outputs()[main] / "edid").read_bytes()
        )
    except (OSError, ValueError, KeyError):
        peak = display_peak_nits()
        return peak[0] if peak else None


def _is_reshade(path: Path) -> bool:
    return path.is_file() and b"ReShade" in path.read_bytes()


def _install_reshade(info: Info, proxy: str, version: str | None = None) -> None:
    """Never replaces another mod's file, but does take over a ReShade from its own setup program"""
    game = info.game
    target = Path(game.id).parent / proxy
    installer = get_services().installer
    install = installer.install_reshade(
        game, proxy, allow_backup=_is_reshade(target), version=version or info.rules.reshade_version
    )
    # Microsoft's compiler, which Lutris has for Wine: some shaders don't compile with Wine's
    d3d_extras = D3DExtrasManager()
    source = Path(d3d_extras.path, d3d_extras.archs[info.bits], COMPILER) if d3d_extras.version else None
    if source and source.is_file() and not target.with_name(COMPILER).exists():
        installer._record_copy(source, target.with_name(COMPILER), "reshade", install, False)
        installer.store.save(install)


def _sync_renodx(info: Info, wanted: dict[str, Any]) -> None:
    services, game = get_services(), info.game
    install = services.store.get(game.id)
    source = wanted.get("renodx_file")
    if not wanted.get("renodx"):
        if install and install.renodx_name:
            services.installer.remove_component(game.id, "renodx")
    elif source:
        if not install or install.renodx_release != sha256(Path(source)):
            mod = RenoDxMod(Path(source).stem, None, source_url=source)
            services.installer.install_renodx_file(game, mod, Path(source))
    elif not info.mod:
        raise InstallError(_("There is no RenoDX mod for this game"))
    elif not info.mod.url:
        raise InstallError(
            _("This RenoDX mod has to be downloaded from %s. Then select the file.") % info.mod.source_url
        )
    elif not install or install.renodx_url != info.mod.url:
        release = remote_artifact_version(info.mod.url)
        services.installer.install_renodx(game, info.mod, release=release)


def _sync_shaders(game: Game, wanted: dict[str, Any]) -> None:
    services = get_services()
    packs = {key.removeprefix("shaders:") for key, value in wanted.items() if key.startswith("shaders:") and value}
    packs = {pack for pack in packs if pack in PACKS_BY_ID}
    needed = packs | {other for pack in packs for other in PACKS_BY_ID[pack].requires}
    if needed:
        needed.add(STANDARD_PACK)
    install = services.store.get(game.id)
    present = set(install.shader_packs) if install else set()
    # Those that others need go last
    for pack in sorted(present - needed, key=lambda name: (name == STANDARD_PACK, not _requires(name), name)):
        services.shaders.remove(game, pack)
    for pack in sorted(needed - present):
        current = services.store.get(game.id)
        if current and pack not in current.shader_packs:  # it can have come with another one
            services.shaders.install(game, PACKS_BY_ID[pack])


def _requires(pack: str) -> tuple[str, ...]:
    """What a pack needs. A pack this version doesn't know, say from a ShaderDeck of its own, needs nothing."""
    known = PACKS_BY_ID.get(pack)
    return tuple(known.requires) if known else ()


def _sync_addons(info: Info, wanted: dict[str, Any]) -> None:
    services = get_services()
    addons = {addon.id: addon for addon in info.addons if wanted.get(addon.component)}
    present = set(info.install.addons) if info.install else set()
    for name in present - set(addons):
        services.addons.remove(info.game, name)
    for name in set(addons) - present:
        services.addons.install(info.game, addons[name])


def _sync_settings(info: Info, wanted: dict[str, Any]) -> None:
    """Apply a settings file or preset once, when it is selected, as ReShade's own menu can change them later"""
    installer, game = get_services().installer, info.game
    if wanted.get("renodx"):
        peak = wanted.get("peak_nits") or info.peak
        if peak and info.install and info.install.peak_nits != int(peak):
            installer.set_peak_nits(game.id, int(peak))
    template = wanted.get("settings_file") or ""
    if template != (wanted.get("applied_settings_file") or ""):
        if template:
            installer.apply_reshade_template(game.id, Path(template))
        else:
            installer.restore_reshade_template(game.id)
        wanted["applied_settings_file"] = template
    preset = wanted.get("preset") or ""
    if preset != (wanted.get("applied_preset") or ""):
        ini = get_settings_path(game)
        values = {"GENERAL": {"PresetPath": windows_path(Path(preset)) if preset else ".\\ReShadePreset.ini"}}
        text = ini.read_text(encoding="utf-8", errors="replace")
        ini.write_text(installer._ini_with_values(text, values), encoding="utf-8")
        wanted["applied_preset"] = preset


def _remove(game_id: str) -> None:
    get_services().installer.remove_component(game_id, "reshade")
    folder = Path(game_id).parent
    ShaderPackService._prune_empty(folder / "reshade-shaders")
    (folder / "ReShade.log").unlink(missing_ok=True)


def get_settings_path(game: Game) -> Path:
    return Path(game.id).parent / "ReShade.ini"


def sync(config: LutrisConfig, name: str) -> None:
    """Make the game's folder match its configuration. Raises InstallError or OSError. Call this from a thread."""
    with _game_lock(config):
        _sync(config, name)


def _sync(config: LutrisConfig, name: str) -> None:
    wanted = config.extended.get("reshade")
    if not wanted:
        return
    installed = wanted.get("installed")
    try:
        if not wanted.get("enabled"):
            if installed:
                _remove(installed)
                for key in ("installed", "applied_settings_file", "applied_preset"):
                    wanted.pop(key, None)
            return
        info = inspect(config, name)
        if not info:
            raise InstallError(_("Can't find the game's Windows program"))
        if info.anticheat and not wanted.get("allow_anticheat"):
            raise InstallError(_("Not installed, because the game uses %s") % info.anticheat)
        if info.rules.reshade_no_addons:
            raise InstallError(_("This game doesn't work with the ReShade that supports add-ons"))
        if installed and installed != info.game.id:
            _remove(installed)
            # The new folder has ReShade's own settings: apply the user's again
            for key in ("installed", "applied_settings_file", "applied_preset"):
                wanted.pop(key, None)
        wanted["proxy"] = wanted.get("api") or info.proxy
        if not info.install or updates.installed_proxy(info.install) != wanted["proxy"]:
            _install_reshade(info, wanted["proxy"])
        wanted["installed"] = info.game.id
        _sync_renodx(info, wanted)
        _sync_shaders(info.game, wanted)
        _sync_addons(info, wanted)
        _sync_settings(info, wanted)
    except FileConflict as ex:
        names = ", ".join(conflict.path.name for conflict in ex.conflicts)
        raise InstallError(
            _("The game's folder already has %s from another mod, or it was changed. Nothing was replaced.") % names
        ) from ex
    finally:
        if config.game_config_id:
            extended_config.save(config.game_config_id, config.extended)


def update(config: LutrisConfig, name: str) -> list[str]:
    """Update what is installed for a game. Returns the names of what changed. Call this from a thread."""
    with _game_lock(config):
        return _update(config, name)


def _update(config: LutrisConfig, name: str) -> list[str]:
    services = get_services()
    # What was installed, even if another program would be picked now
    installed = get_wanted(config).get("installed")
    info = inspect(config, name, installed)
    if installed and info and info.game.id != installed:
        logger.warning("ReShade was installed for %s, which is no longer there", installed)
    install = info.install if info else None
    if not info or not install or not install.reshade_version:
        return []
    game, changed = info.game, []
    version = info.rules.reshade_version or services.installer.latest_reshade_version()
    if is_newer_version(version, install.reshade_version):
        _install_reshade(info, updates.installed_proxy(install), version)
        changed.append("ReShade " + version)
    if (install.renodx_url or "").startswith("https://"):
        release = remote_artifact_version(install.renodx_url)
        if release != install.renodx_release:
            mod = RenoDxMod(install.renodx_name or "RenoDX", install.renodx_url)
            services.installer.install_renodx(game, mod, release=release)
            changed.append("RenoDX")
    for pack in services.shaders.updates(install):
        services.shaders.install(game, PACKS_BY_ID[pack])
        changed.append(PACKS_BY_ID[pack].name)
    for addon_id, release in services.addons.updates(install).items():
        addon = services.addons.find(addon_id)
        if addon:
            services.addons.install(game, addon, release=release)
            changed.append(addon.name)
    return changed


def update_all() -> None:
    """Update the games that want it, at most once a day. Call this from a thread."""
    if time.time() - float(settings.read_setting("reshade_last_update") or 0) < UPDATE_INTERVAL:
        return
    try:
        for game in get_games(filters={"installed": 1}):
            if game["runner"] not in RUNNERS or not game["configpath"]:
                continue
            try:
                wanted = extended_config.load(game["configpath"]).get("reshade") or {}
                if not wanted.get("installed") or not wanted.get("auto_update", True):
                    continue
                changed = update(LutrisConfig(game["runner"], game["configpath"]), game["name"])
                logger.info("ReShade for %s: %s", game["name"], ", ".join(changed) or "up to date")
            except (InstallError, OSError) as ex:
                logger.warning("Can't update ReShade for %s: %s", game["name"], ex)
            except Exception as ex:  # one game mustn't keep the others from their update
                logger.exception("Can't update ReShade for %s: %s", game["name"], ex)
    finally:
        settings.write_setting("reshade_last_update", str(int(time.time())))
