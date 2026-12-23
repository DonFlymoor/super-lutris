#!/usr/bin/env python3
"""Regenerate lutris/util/flags/data.json from upstream sources at pinned tags.

Usage: python3 utils/update_flag_data.py CACHE_DIR

To cover a new release, add its tag to the lists below and run this again. Each entry records
the first and last tag that has the flag; null means "already there in the oldest tag we look
at" or "still there in the newest". Nothing downloaded is executed.
"""

import json
import os
import re
import subprocess
import sys
import urllib.request
from collections.abc import Iterator

OUTPUT = os.path.join(os.path.dirname(__file__), "..", "lutris", "util", "flags", "data.json")

GIT_SOURCES = {
    "dxvk": (
        "https://github.com/doitsujin/dxvk",
        "v2.3 v2.3.1 v2.4 v2.4.1 v2.5 v2.5.3 v2.6 v2.6.2 v2.7 v2.7.1 v3.0 v3.0.2 v3.1 v3.1.1 v3.2 v3.2.1",
    ),
    "vkd3d": (
        "https://github.com/HansKristian-Work/vkd3d-proton",
        "v2.12 v2.13 v2.14 v2.14.1 v3.0 v3.0.1 v3.1 v3.2",
    ),
    "nvapi": ("https://github.com/jp7677/dxvk-nvapi", "v0.7.1 v0.8.0 v0.9.0 v0.9.1 v0.9.2 v0.9.3"),
    "gamescope": (
        "https://github.com/ValveSoftware/gamescope",
        "3.14.0 3.15.0 3.16.4 3.16.14 3.16.20 3.16.31 3.17.0 3.17.1 3.17.2 3.17.4",
    ),
    "wine": (
        "https://github.com/wine-mirror/wine",
        "wine-8.0 wine-9.0 wine-10.0 wine-10.10 wine-10.13 wine-10.16 wine-10.20 wine-11.0 wine-11.10 wine-11.23",
    ),
    "kwin": ("https://github.com/KDE/kwin", "v6.4.0 v6.5.0 v6.6.0 v6.7.0 v6.8.0 v6.8.4"),
    "xserver": (
        "https://gitlab.freedesktop.org/xorg/xserver.git",
        "xwayland-23.2.7 xwayland-24.1.0 xwayland-24.1.15 xwayland-26.1.0",
    ),
}

PROTON_SOURCES = {
    "valve": (
        "ValveSoftware/Proton",
        "proton-8.0-5c proton-9.0-4e proton-10.0-1b proton-10.0-4b proton-11.0-1 proton-11.0-3",
    ),
    "ge": (
        "GloriousEggroll/proton-ge-custom",
        "GE-Proton8-26 GE-Proton9-27 GE-Proton10-1 GE-Proton10-15 GE-Proton10-34 GE-Proton11-1 GE-Proton11-2 "
        "GE-Proton11-3 GE-Proton11-4 GE-Proton11-5 GE-Proton11-6 GE-Proton11-7 GE-Proton11-8 GE-Proton11-9 "
        "GE-Proton11-10 GE-Proton11-11 GE-Proton11-12 GE-Proton11-13 GE-Proton11-14 GE-Proton11-15 GE-Proton11-16 "
        "GE-Proton11-17 GE-Proton11-18 GE-Proton11-19",
    ),
    "cachyos": (
        "CachyOS/proton-cachyos",
        "cachyos-10.0-20260324-slr cachyos-11.0-20260429-slr cachyos-11.0-20260519-slr cachyos-11.0-20260602-slr "
        "cachyos-11.0-20260703-slr cachyos-11.0-20261005-slr cachyos-11.0-20261015-slr cachyos-11.0-20261204-slr",
    ),
}
# Branches whose README says more than the one at the newest tag
PROTON_README_BRANCHES = {"cachyos": ["cachyos_main"]}
# Forks that are only described by a README; which versions have a flag is left to looking at the files
PROTON_READMES = {"dwproton": "https://dawn.wine/dawn-winery/dwproton/raw/branch/main/README.md"}
MESA_VERSIONS = "24.3 25.0 25.1 25.2 25.3 26.0 26.1 26.2 26.3"

ENV_CALL = r'(?:getEnvVar|getEnvVariable|getenv|vkd3d_get_env_var)\s*\(\s*L?"\K[A-Za-z_0-9]+'
DXVK_OPTION = r'getOption<[^>]+>\s*\(\s*"(?:dxvk|dxgi|d3d8|d3d9|d3d11)\.[A-Za-z0-9]+"'
VKD3D_FLAG = r'(?:\{\s*|VKD3D_DECL_CONFIG\()"\K[a-z0-9_]+(?=",\s*[A-Z])'
GAMESCOPE_ARG = r'\{\s*"[a-z0-9-]+",\s*(?:no_argument|required_argument|optional_argument)'
WINE_CONFIG_KEY = r'get_config_key(_dword)?\s*\([^"()]*"(\w+)"([^;]*;)'
KWIN_ENV = r'(?:qgetenv|qEnvironmentVariable[A-Za-z]*|getenv)\s*\(\s*"\KKWIN_[A-Z_0-9]+'
XWAYLAND_ARG = r'strcmp\s*\(argv\[i\],\s*"\K-[A-Za-z0-9-]+'
NOT_FLAGS = re.compile(
    r"^(HOME|PATH|DISPLAY|USER|LOCALAPPDATA|XDG_.*|LD_PRELOAD|SteamDeck|SteamApp.*|VKD3D_TEST_.*|MESA_VK_TRACE|"
    r"ENABLE_VULKAN_RENDERDOC_CAPTURE|FOSSILIZE.*|ENABLE_GAMESCOPE_WSI|RADV_THREAD_TRACE.*|DXVK_NVAPI_DRS_)$"
)

Occurrences = dict[str, set[str]]


class Source:
    """A bare repository holding only the pinned tags."""

    def __init__(self, cache: str, name: str):
        url, tags = GIT_SOURCES[name]
        self.path = os.path.join(cache, name + ".git")
        self.tags = tags.split()
        if not os.path.isdir(self.path):
            subprocess.run(["git", "init", "-q", "--bare", self.path], check=True)
            self.git("remote", "add", "origin", url)
        have = set(self.git("tag").split())
        missing = [f"refs/tags/{tag}:refs/tags/{tag}" for tag in self.tags if tag not in have]
        if missing:
            # One fetch for all: fetching shallow tags one at a time fails when a tag is an
            # ancestor of one we already have ("shallow file has changed since we read it")
            print(f"fetching {name}: {len(missing)} tags", flush=True)
            self.git("fetch", "-q", "--depth", "1", "origin", *missing)

    def git(self, *args: str) -> str:
        command = ["git", "-C", self.path, *args]
        return subprocess.run(command, check=True, capture_output=True, encoding="utf-8", errors="replace").stdout

    def show(self, tag: str, path: str) -> str:
        try:
            return self.git("show", f"{tag}:{path}")
        except subprocess.CalledProcessError:
            return ""

    def grep(self, pattern: str, *paths: str) -> Occurrences:
        found: Occurrences = {}
        for tag in self.tags:
            command = ["git", "-C", self.path, "grep", "-hoP", pattern, tag, "--", *paths]
            # Exit status 1 only means "no match"
            result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace")
            if result.returncode > 1:
                raise RuntimeError(result.stderr)
            for line in result.stdout.splitlines():
                found.setdefault(line.strip(), set()).add(tag)
        return found


def fetch(url: str, cache: str) -> str:
    path = os.path.join(cache, re.sub(r"[^A-Za-z0-9.-]+", "_", url))
    if not os.path.exists(path):
        print("fetching", url, flush=True)
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
        with open(path, "wb") as cache_file:
            cache_file.write(data)
    with open(path, encoding="utf-8", errors="replace") as cache_file:
        return cache_file.read()


def span(present: set[str], tags: list[str]) -> dict[str, str | None]:
    """The first and last tag, null where the flag reaches the end of what we looked at."""
    seen = [tag for tag in tags if tag in present]
    return {
        "first": None if seen[0] == tags[0] else seen[0],
        "last": None if seen[-1] == tags[-1] else seen[-1],
    }


def clean(text: str) -> str:
    text = re.sub(r"</?tt>|:envvar:|:ref:", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = text.replace("``", "").replace("`", "").replace("\\|", "|")
    return re.sub(r"\s+", " ", text).strip()


def dxvk_entries(cache: str) -> Iterator[dict]:
    source = Source(cache, "dxvk")
    help_texts: dict[str, str] = {}
    for tag in source.tags:  # later tags overwrite earlier ones
        block: list[str] = []
        block_used = False
        for line in source.show(tag, "dxvk.conf").splitlines():
            option = re.match(r"#\s*((?:dxvk|dxgi|d3d8|d3d9|d3d11)\.\w+)\s*=", line)
            if option:  # several options can share the comment above them
                help_texts[option.group(1)] = clean(" ".join(block))
                block_used = True
            elif line.startswith("#"):
                block = [] if block_used else block
                block_used = False
                block.append(line.lstrip("# "))
    options: Occurrences = {}
    types: dict[str, str] = {}
    for match, tags in source.grep(DXVK_OPTION, "src").items():
        cpp_type, name = re.match(r'getOption<([^>]+)>\s*\(\s*"([^"]+)"', match).groups()  # type:ignore[union-attr]
        options.setdefault(name, set()).update(tags)
        types[name] = {"bool": "bool", "Tristate": "tristate", "int32_t": "int", "int": "int"}.get(cpp_type, "string")
    for name, tags in options.items():
        yield {"layer": "dxvk", "target": "dxvk", "name": name, "type": types[name],
               "help": help_texts.get(name, ""), **span(tags, source.tags)}  # fmt: skip
    for name, tags in source.grep(ENV_CALL, "src").items():
        yield {"layer": "dxvk", "target": "env", "name": name, "type": "string", "help": "", **span(tags, source.tags)}


def vkd3d_entries(cache: str) -> Iterator[dict]:
    source = Source(cache, "vkd3d")
    readme = source.show(source.tags[-1], "README.md")
    help_texts = {
        name: clean(text)
        for name, text in re.findall(r"^\s*- `(\w+)` - (.*?)(?=^\s*- `|^\n?#|\Z)", readme, re.M | re.S)
    }
    flags = source.grep(VKD3D_FLAG, "libs/vkd3d/device.c", "include/private/config_flag_decl.h")
    for name, tags in flags.items():
        yield {"layer": "vkd3d", "target": "vkd3d", "name": name, "type": "flag",
               "help": help_texts.get(name, ""), **span(tags, source.tags)}  # fmt: skip
    for name, tags in source.grep(ENV_CALL, "libs", "include").items():
        yield {"layer": "vkd3d", "target": "env", "name": name, "type": "string",
               "help": help_texts.get(name, ""), **span(tags, source.tags)}  # fmt: skip


def nvapi_entries(cache: str) -> Iterator[dict]:
    source = Source(cache, "nvapi")
    for name, tags in source.grep(r"\bDXVK_NVAPI_[A-Z_0-9]+[A-Z0-9]\b", "src", "layer", "README.md").items():
        if not name.startswith("DXVK_NVAPI_DRS_NGX_"):
            yield {"layer": "nvapi", "target": "env", "name": name, "type": "string", "help": "",
                   **span(tags, source.tags)}  # fmt: skip
    # Each driver setting listed in util_drs.h has a variable, whose name is put together at run time
    settings: Occurrences = {}
    choices: dict[str, list[str]] = {}
    for tag in source.tags:
        header = source.show(tag, "src/util/util_drs.h")
        for name in re.findall(r"^\s+ENTRY\((\w+)\)", header, re.M):
            settings.setdefault(name, set()).add(tag)
        for name, body in re.findall(r"#define SETTING (NGX_\w+)\n(.*?)#undef SETTING", header, re.S):
            choices[name] = re.findall(r"ENTRY[12]\((\w+)\)", body)
    for name, tags in settings.items():
        yield {"layer": "nvapi", "target": "env", "name": "DXVK_NVAPI_DRS_" + name, "type": "string", "help": "",
               "choices": choices.get(name, []), "probe_as": name, **span(tags, source.tags)}  # fmt: skip


def gamescope_entries(cache: str) -> Iterator[dict]:
    source = Source(cache, "gamescope")
    options: Occurrences = {}
    takes_value: dict[str, bool] = {}
    for match, tags in source.grep(GAMESCOPE_ARG, "src/main.cpp").items():
        name, argument = re.match(r'\{\s*"([a-z0-9-]+)",\s*(\w+)', match).groups()  # type:ignore[union-attr]
        options.setdefault(name, set()).update(tags)
        takes_value[name] = argument != "no_argument"
    help_texts: dict[str, str] = {}
    for tag in source.tags:
        for name, text in re.findall(r'"\s+(?:-\w, )?--([a-z0-9-]+)\s+([^"\\]+)', source.show(tag, "src/main.cpp")):
            help_texts[name] = clean(text)
    for name, tags in options.items():
        yield {"layer": "gamescope", "target": "gamescope", "name": "--" + name,
               "type": "string" if takes_value[name] else "flag",
               "help": help_texts.get(name, ""), **span(tags, source.tags)}  # fmt: skip


def wine_entries(cache: str) -> Iterator[dict]:
    """wined3d's settings, which it takes from WINE_D3D_CONFIG as well as from the registry."""
    source = Source(cache, "wine")
    found: Occurrences = {}
    types: dict[str, str] = {}
    for tag in source.tags:
        for dword, name, _use in re.findall(WINE_CONFIG_KEY, source.show(tag, "dlls/wined3d/wined3d_main.c")):
            found.setdefault(name, set()).add(tag)
            types[name] = "int" if dword else "string"
    for name, tags in found.items():
        yield {"layer": "wine", "target": "wined3d", "name": name, "type": types[name], "help": "",
               **span(tags, source.tags)}  # fmt: skip


def kwin_entries(cache: str) -> Iterator[dict]:
    source = Source(cache, "kwin")
    for name, tags in source.grep(KWIN_ENV, "src").items():
        yield {"layer": "kwin", "target": "info", "name": name, "type": "info", "help": "", **span(tags, source.tags)}


def xwayland_entries(cache: str) -> Iterator[dict]:
    source = Source(cache, "xserver")
    for name, tags in source.grep(XWAYLAND_ARG, "hw/xwayland").items():
        yield {"layer": "xwayland", "target": "info", "name": name, "type": "info", "help": "",
               **span(tags, source.tags)}  # fmt: skip


def readme_help(text: str) -> dict[str, str]:
    """Environment variables and their descriptions, from a Proton README's tables."""
    help_texts: dict[str, str] = {}
    for line in text.splitlines():
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line)]
        if len(cells) == 5 and not cells[0]:
            for name in re.findall(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b", cells[2]):
                help_texts.setdefault(name, clean(cells[3]))
    return help_texts


def proton_entries(cache: str) -> Iterator[dict]:
    raw = "https://raw.githubusercontent.com/%s/%s/%s"
    families: dict[str, dict[str, dict]] = {}
    switches: set[str] = set()
    for family, (repository, tag_list) in PROTON_SOURCES.items():
        tags = tag_list.split()
        found: Occurrences = {}
        for tag in tags:
            script = fetch(raw % (repository, tag, "proton"), cache)
            checked = re.findall(r'check_environment\("([A-Z_0-9]+)"', script)
            switches.update(checked)
            for name in checked + re.findall(r'"(PROTON_[A-Z_0-9]+)"', script):
                found.setdefault(name, set()).add(tag)
        help_texts: dict[str, str] = {}
        for branch in [*PROTON_README_BRANCHES.get(family, []), tags[-1]]:
            for name, text in readme_help(fetch(raw % (repository, branch, "README.md"), cache)).items():
                help_texts[name] = help_texts.get(name) or text
        for name in set(found) | set(help_texts):
            # The same variable can mean something else in another family, so each keeps its own help.
            # A span of None: documented, but read by Wine rather than the script; only a probe can tell.
            families.setdefault(name, {})[family] = {
                "help": help_texts.get(name, ""),
                "span": span(found[name], tags) if name in found else None,
            }
    for family, url in PROTON_READMES.items():
        for name, text in readme_help(fetch(url, cache)).items():
            families.setdefault(name, {})[family] = {"help": text, "span": None}
    for name, by_family in families.items():
        help_text = next((details["help"] for details in by_family.values() if details["help"]), "")
        yield {"layer": "proton", "target": "env", "name": name, "type": "bool" if name in switches else "string",
               "help": help_text, "families": by_family}  # fmt: skip


def mesa_entries(cache: str) -> Iterator[dict]:
    versions = MESA_VERSIONS.split()
    found: Occurrences = {}
    help_texts: dict[str, str] = {}
    for version in versions:
        url = f"https://gitlab.freedesktop.org/mesa/mesa/-/raw/{version}/docs/envvars.rst"
        text = fetch(url, cache)
        for name, body in re.findall(r"^\.\. envvar:: (\w+)[^\n]*\n(.*?)(?=^\S|\Z)", text, re.M | re.S):
            found.setdefault(name, set()).add(version)
            help_texts[name] = clean(body)[:600]
    for name, present in found.items():
        if re.match(r"(MESA|RADV|ANV|DRI|GALLIUM_HUD|INTEL_DEBUG|VK_)", name):
            yield {"layer": "mesa", "target": "env", "name": name, "type": "string", "help": help_texts[name],
                   **span(present, versions)}  # fmt: skip


def main() -> None:
    cache = os.path.abspath(sys.argv[1])
    os.makedirs(cache, exist_ok=True)
    entries: dict[tuple[str, str], dict] = {}
    # Proton's README also documents variables of the parts it bundles, so it goes last
    for generate in (dxvk_entries, vkd3d_entries, nvapi_entries, gamescope_entries, wine_entries, kwin_entries,
                     xwayland_entries, mesa_entries, proton_entries):  # fmt: skip
        count = 0
        for entry in generate(cache):
            if NOT_FLAGS.match(entry["name"]):
                continue
            count += 1
            known = entries.setdefault((entry["target"], entry["name"]), entry)
            known["help"] = known["help"] or entry["help"]
            if "families" in entry:
                known["families"] = entry["families"]
        print(f"{generate.__name__}: {count}")
    result = sorted(entries.values(), key=lambda entry: (entry["layer"], entry["target"], entry["name"]))
    with open(OUTPUT, "w", encoding="utf-8") as output:
        json.dump(result, output, indent=1, ensure_ascii=False)
        output.write("\n")
    print(f"total: {len(result)}")


if __name__ == "__main__":
    main()
