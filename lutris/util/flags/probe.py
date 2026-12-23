"""Finds out which flags the installed files actually read.

A version number is not enough: Proton forks add and drop variables between dated builds, and a
folder called 'Latest' changes without changing its name. The names of the variables a program
reads are strings inside it, so this looks for those. Nothing here runs Wine or Proton.
"""

import glob
import hashlib
import json
import os
import re
from dataclasses import dataclass, field

from lutris import settings
from lutris.util import cache_single, system
from lutris.util.flags.catalog import Flag, Version, get_catalog, parse_version
from lutris.util.graphics.gpu import get_gpus
from lutris.util.log import logger
from lutris.util.wine import proton
from lutris.util.wine.dxvk import DXVKManager
from lutris.util.wine.dxvk_nvapi import DXVKNVAPIManager
from lutris.util.wine.vkd3d import VKD3DManager
from lutris.util.wine.wine import GE_PROTON_LATEST, get_runner_files_dir_for_version, get_wine_path_for_version

CACHE_FORMAT = 1
LIB_DIRS = ("/usr/lib", "/usr/lib64", "/usr/lib/x86_64-linux-gnu")
WINE_LAYERS = {"proton", "wine", "dxvk", "vkd3d", "nvapi"}
# Taken from documentation alone. The first three are read by libraries in the game or its container;
# NVIDIA's driver doesn't contain all the names it documents, NVPRESENT_* among them.
UNCHECKED_LAYERS = {"toolkit", "vulkan", "mangohud", "nvidia"}
_ASCII_NAME = re.compile(rb"[A-Za-z0-9_.]{4,}")
_WIDE_NAME = re.compile(rb"(?:[A-Za-z0-9_.]\x00){4,}")
# These embed the names of variables that something else reads
_NOT_WINE = ("vrclient", "steamclient", "lsteamclient")
# Windows-side Wine DLLs that read environment variables themselves
_WINE_DLLS = ("ntdll", "kernelbase", "mmdevapi", "ws2_32", "wined3d", "dxgi", "xinput1_3", "xinput1_4")


@dataclass
class Profile:
    """What a game will run with, as far as flags are concerned."""

    family: str = ""  # valve, ge, cachyos, dwproton, or "" for other Proton builds and plain Wine
    layers: set[str] = field(default_factory=set)
    names: set[str] = field(default_factory=set)  # found in the files
    versions: dict[str, Version] = field(default_factory=dict)
    by_version: set[str] = field(default_factory=set)  # layers without files, judged by version alone

    def supports(self, flag: Flag) -> bool:
        if flag.layer not in self.layers:
            return False
        if flag.layer in UNCHECKED_LAYERS:
            return True
        if flag.layer not in self.by_version:
            return (flag.probe_as or flag.name) in self.names
        if flag.layer == "proton":
            if self.family not in flag.family_spans:
                return False
            span = flag.family_spans[self.family]
            # No span: the README has it, but the 'proton' script doesn't, because Wine reads it
            return span is None or span.contains(self.versions.get("proton"))
        return flag.span.contains(self.versions.get(flag.layer))

    def get_help(self, flag: Flag) -> str:
        """The description that belongs to this Proton family, if it has its own."""
        return flag.family_help.get(self.family) or flag.help


def _read_names(paths: list[str], wanted: set[str]) -> set[str]:
    found: set[str] = set()
    for path in paths:
        try:
            with open(path, "rb") as binary_file:
                content = binary_file.read()
        except OSError as ex:
            logger.warning("Can't look for flags in %s: %s", path, ex)
            continue
        found.update(name.decode("ascii") for name in _ASCII_NAME.findall(content))
        found.update(name.decode("utf-16-le") for name in _WIDE_NAME.findall(content))
        found &= wanted
    return found


def read_names(paths: list[str]) -> set[str]:
    """The catalog's names that occur in the files. Reading a Proton build takes seconds, so the
    result is kept on disk until one of the files changes."""
    wanted = {flag.probe_as or flag.name for flag in get_catalog().values()}
    paths = sorted({os.path.realpath(path) for path in paths if os.path.exists(path)})
    fingerprint = hashlib.sha256(repr((CACHE_FORMAT, sorted(wanted))).encode())
    for path in paths:
        stat = os.stat(path)
        fingerprint.update(repr((path, stat.st_mtime_ns, stat.st_size)).encode())
    cache_path = os.path.join(settings.CACHE_DIR, "flags", fingerprint.hexdigest()[:32] + ".json")
    try:
        with open(cache_path, encoding="utf-8") as cache_file:
            return set(json.load(cache_file))
    except (OSError, ValueError):
        pass
    names = _read_names(paths, wanted)
    try:
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as cache_file:
            json.dump(sorted(names), cache_file)
    except OSError as ex:
        logger.warning("Can't cache flags: %s", ex)
    return names


def _glob_in(directory: str, *pattern: str) -> list[str]:
    return glob.glob(os.path.join(glob.escape(directory), *pattern))


def get_wine_files(files_dir: str) -> list[str]:
    """The files of a Wine build that read flags."""
    paths = [
        path
        for path in _glob_in(files_dir, "lib*", "wine", "x86_64-unix", "*.so")
        if not os.path.basename(path).startswith(_NOT_WINE)
    ]
    for name in _WINE_DLLS:
        paths += _glob_in(files_dir, "lib*", "wine", "x86_64-windows", name + ".dll")
    return paths


def get_bundled_files(files_dir: str, env: dict[str, str]) -> list[str]:
    """The files of the DXVK, VKD3D-Proton and DXVK-NVAPI that a Proton build will use. Builds can
    bring several variants, and only the selected one's flags count."""

    def is_on(name: str) -> bool:
        return str(env.get(name) or "0") != "0"

    dxvk = "dxvk"
    if is_on("PROTON_DXVK_SAREK"):
        dxvk = "dxvk-sarek"
    elif is_on("PROTON_DXVK_LOWLATENCY"):
        dxvk = "dxvk-low-latency"
    vkd3d = "vkd3d-low-latency" if is_on("PROTON_VKD3D_LOWLATENCY") else "vkd3d-proton"
    paths = _glob_in(files_dir, "lib", "x86_64-linux-gnu", "libdxvk_nvapi*.so")
    for directory in (dxvk, vkd3d, "nvapi"):
        # Older builds have no folder per architecture
        for pattern in ("x86_64-windows/*.dll", "*64.dll", "*.dll"):
            found = _glob_in(files_dir, "lib*", "wine", directory, pattern)
            if found:
                paths += found
                break
    return paths


def add_managed_files(profile: Profile, runner_config: dict) -> list[str]:
    """The files of the DXVK, VKD3D and DXVK-NVAPI that Lutris installs for plain Wine. This drops
    the layers that are turned off, and goes by version for what isn't downloaded yet."""
    paths: list[str] = []
    for layer, manager_class, option in (
        ("dxvk", DXVKManager, "dxvk"),
        ("vkd3d", VKD3DManager, "vkd3d"),
        ("nvapi", DXVKNVAPIManager, "dxvk_nvapi"),
    ):
        version = manager_class(version=runner_config.get(option + "_version")).version
        if not runner_config.get(option) or version == "manual":
            profile.layers.discard(layer)
            continue
        found = _glob_in(manager_class(version=version).path, "x64", "*.dll") if version else []
        if not found:
            profile.by_version.add(layer)
            profile.versions[layer] = parse_version(version or "")
        paths += found
    return paths


def identify_proton(proton_dir: str) -> str:
    """The family of a Proton build, from its 'version' file: '<timestamp> <name>'."""
    try:
        with open(os.path.join(proton_dir, "version"), encoding="utf-8") as version_file:
            name = version_file.read().split()[-1]
    except (OSError, IndexError):
        name = os.path.basename(proton_dir)
    for prefix, family in (
        ("GE-Proton", "ge"),
        ("cachyos", "cachyos"),
        ("dwproton", "dwproton"),
        ("proton-", "valve"),
        ("experimental", "valve"),
    ):
        if name.startswith(prefix):
            return family
    return ""


@cache_single
def get_gamescope_names() -> set[str]:
    """The options the installed gamescope has."""
    if not system.can_find_executable("gamescope"):
        return set()
    stdout, stderr = system.execute_with_error(["gamescope", "--help"])
    return set(re.findall(r"--[a-z][a-z0-9-]+", stdout + stderr))


@cache_single
def get_desktop_versions() -> dict[str, Version]:
    """The versions of KWin and Xwayland."""
    versions = {}
    for layer, command in (("kwin", ["kwin_wayland", "--version"]), ("xwayland", ["Xwayland", "-version"])):
        if system.can_find_executable(command[0]):
            stdout, stderr = system.execute_with_error(command)
            match = re.search(r"\d+\.\d+[.\d]*", stdout + stderr)
            if match:
                versions[layer] = parse_version(match.group())
    return versions


def _get_driver_files() -> tuple[set[str], list[str]]:
    """The GPU driver layers in use, and Mesa's files."""
    layers = {"nvidia" if gpu.driver == "nvidia" else "mesa" for gpu in get_gpus().values()}
    if "mesa" not in layers:
        return layers, []
    patterns = ("libvulkan_*.so", "libgallium*.so", "libGLX_mesa.so*")
    return layers, [path for lib_dir in LIB_DIRS for pattern in patterns for path in _glob_in(lib_dir, pattern)]


def get_profile(runner_slug: str, runner_config: dict, env: dict[str, str]) -> Profile:
    """Look at what is installed. This reads a lot of data the first time; call it from a thread."""
    profile = Profile()
    profile.layers, paths = _get_driver_files()
    profile.layers |= {"vulkan", "gamescope", "mangohud"}
    profile.versions.update(get_desktop_versions())
    profile.layers |= set(profile.versions)
    profile.by_version |= set(profile.versions)

    if runner_slug == "steam" and runner_config.get("compat_tool_dir"):
        proton_dir = runner_config["compat_tool_dir"]
        files_dir = os.path.join(proton_dir, "files")
        if not os.path.isdir(files_dir):
            files_dir = os.path.join(proton_dir, "dist")
        profile.layers |= WINE_LAYERS
        profile.family = identify_proton(proton_dir)
        paths += [os.path.join(proton_dir, "proton"), *get_bundled_files(files_dir, env), *get_wine_files(files_dir)]
    elif runner_slug != "wine":
        profile.layers.add("toolkit")
    else:
        profile.layers |= WINE_LAYERS
        version = runner_config.get("version") or ""
        is_missing_ge = proton.is_ge_proton_release(version) and not proton.is_proton_version(version)
        if version == GE_PROTON_LATEST or is_missing_ge:
            # umu or Lutris will download it, so there is only the version to go by
            profile.family = "ge"
            profile.by_version |= WINE_LAYERS
            if is_missing_ge:
                profile.versions["proton"] = parse_version(version)
                profile.versions["wine"] = (parse_version(version)[0], 0)
        else:
            files_dir = get_runner_files_dir_for_version(version)
            if files_dir and proton.is_proton_version(version):
                proton_dir = os.path.dirname(files_dir)
                profile.family = identify_proton(proton_dir)
                paths += [os.path.join(proton_dir, "proton"), *get_bundled_files(files_dir, env)]
            else:
                profile.layers.discard("proton")
                if not files_dir or not os.path.isdir(files_dir):
                    wine_path = get_wine_path_for_version(version, runner_config)
                    files_dir = os.path.dirname(os.path.dirname(os.path.realpath(wine_path)))
                paths += add_managed_files(profile, runner_config)
            paths += get_wine_files(files_dir)

    profile.names = read_names(paths) | get_gamescope_names()
    return profile
