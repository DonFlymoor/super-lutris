"""Reads and changes a game's launch options and compatibility tool in Steam's own configuration.

Writing these files with the VDF module would reformat all of Steam's settings, so only the entry
that changes is replaced here, and the rest of the file stays as Steam wrote it.
"""

import os
import re
import shutil
from dataclasses import dataclass, field

from lutris.util.steam.config import convert_steamid64_to_steamid32, get_active_steamid64, get_steam_dir

APPS_PATH = ("UserLocalConfigStore", "Software", "Valve", "Steam", "apps")
COMPAT_PATH = ("InstallConfigStore", "Software", "Valve", "Steam", "CompatToolMapping")
COMPAT_PRIORITY = "250"  # what Steam writes for a tool chosen in the game's properties
BACKUP_SUFFIX = ".lutris-backup"

_TOKEN = re.compile(r'"((?:\\.|[^"\\])*)"|([{}])|//[^\n]*', re.S)


class SteamConfigError(Exception):
    """Steam's configuration can't be read or changed"""


class SteamRunningError(SteamConfigError):
    """Steam keeps its settings in memory and would overwrite the change when it closes"""


@dataclass
class _Entry:
    key: str
    start: int
    end: int = 0
    value: str | None = None  # None for a block
    value_start: int = 0
    children: list["_Entry"] = field(default_factory=list)


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t")


def _unescape(text: str) -> str:
    return re.sub(r"\\(.)", lambda match: {"n": "\n", "t": "\t"}.get(match[1], match[1]), text, flags=re.S)


def _parse(text: str) -> _Entry:
    root = _Entry("", 0, len(text))
    stack = [root]
    pending: _Entry | None = None
    for token in _TOKEN.finditer(text):
        if token[2] == "{":
            if not pending:
                raise SteamConfigError("Unexpected { in Steam's configuration")
            stack[-1].children.append(pending)
            stack.append(pending)
            pending = None
        elif token[2] == "}":
            if pending or len(stack) == 1:
                raise SteamConfigError("Unexpected } in Steam's configuration")
            stack.pop().end = token.end()
        elif token[1] is not None:
            if pending:
                pending.value = _unescape(token[1])
                pending.value_start, pending.end = token.start(), token.end()
                stack[-1].children.append(pending)
                pending = None
            else:
                pending = _Entry(_unescape(token[1]), token.start())
    if pending or len(stack) != 1:
        raise SteamConfigError("Steam's configuration is incomplete")
    return root


def _find(entry: _Entry, path: tuple[str, ...]) -> tuple[_Entry, int]:
    """The entry that matches most of the path, and how much of it. Keys can occur more than once."""
    best = (entry, 0)
    if path:
        for child in entry.children:
            if child.key.lower() == path[0].lower() and (child.value is None or len(path) == 1):
                found, depth = _find(child, path[1:])
                if depth + 1 >= best[1]:
                    best = (found, depth + 1)
    return best


def get_vdf_value(text: str, path: tuple[str, ...]) -> str | None:
    entry, depth = _find(_parse(text), path)
    return entry.value if depth == len(path) else None


def set_vdf_value(text: str, path: tuple[str, ...], value: str) -> str:
    entry, depth = _find(_parse(text), path)
    if depth == len(path):
        if entry.value is None:
            raise SteamConfigError("%s is a block, not a value" % path[-1])
        return text[: entry.value_start] + '"%s"' % _escape(value) + text[entry.end :]
    if not depth:
        raise SteamConfigError("%s not found in Steam's configuration" % path[0])
    missing = path[depth:]
    lines = []
    for level, key in enumerate(missing[:-1], depth):
        lines += ["\t" * level + '"%s"' % _escape(key), "\t" * level + "{"]
    lines.append("\t" * (len(path) - 1) + '"%s"\t\t"%s"' % (_escape(missing[-1]), _escape(value)))
    lines += ["\t" * level + "}" for level in range(len(path) - 2, depth - 1, -1)]
    brace = entry.end - 1
    line_start = text.rfind("\n", 0, brace) + 1
    if text[line_start:brace].strip():  # the brace is not on a line of its own
        return text[:brace] + "\n" + "\n".join(lines) + "\n" + text[brace:]
    return text[:line_start] + "\n".join(lines) + "\n" + text[line_start:]


def remove_vdf_entry(text: str, path: tuple[str, ...]) -> str:
    entry, depth = _find(_parse(text), path)
    if depth != len(path):
        return text
    start, end = text.rfind("\n", 0, entry.start) + 1, text.find("\n", entry.end)
    end = len(text) if end < 0 else end + 1
    if text[start : entry.start].strip() or text[entry.end : end].strip():
        start, end = entry.start, entry.end
    return text[:start] + text[end:]


def get_localconfig_path() -> str:
    """The file with the launch options of the account Lutris uses"""
    steam_dir = get_steam_dir()
    account = convert_steamid64_to_steamid32(get_active_steamid64())
    path = os.path.join(steam_dir or "", "userdata", account, "config", "localconfig.vdf")
    if not steam_dir or not account or not os.path.isfile(path):
        raise SteamConfigError("Can't find the settings of your Steam account")
    return path


def get_config_path() -> str:
    """The file with the compatibility tools"""
    path = os.path.join(get_steam_dir() or "", "config", "config.vdf")
    if not os.path.isfile(path):
        raise SteamConfigError("Can't find Steam's configuration")
    return path


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", newline="") as vdf_file:
            return vdf_file.read()
    except (OSError, UnicodeDecodeError) as ex:
        raise SteamConfigError("Can't read %s: %s" % (path, ex)) from ex


def _write(path: str, text: str) -> None:
    _parse(text)  # never replace the file by something that can't be read back
    temp_path = path + ".lutris-tmp"
    try:
        shutil.copy2(path, path + BACKUP_SUFFIX)
        shutil.copy2(path, temp_path)  # keeps the permissions
        with open(temp_path, "w", encoding="utf-8", newline="") as vdf_file:
            vdf_file.write(text)
        os.replace(temp_path, path)
    except OSError as ex:
        raise SteamConfigError("Can't write %s: %s" % (path, ex)) from ex


def get_launch_options(appid: str) -> str:
    return get_vdf_value(_read(get_localconfig_path()), (*APPS_PATH, appid, "LaunchOptions")) or ""


def get_compat_tool(appid: str) -> str:
    """The internal name of the tool chosen for a game, or '' if Steam decides"""
    return get_vdf_value(_read(get_config_path()), (*COMPAT_PATH, appid, "name")) or ""


def save(appid: str, launch_options: str | None, compat_tool: str | None, steam_is_running: bool) -> None:
    """Change what is different; None leaves a setting alone and '' clears it."""
    if not appid.isdigit():
        raise SteamConfigError("Invalid Steam application ID: %s" % appid)
    changes = []
    if launch_options is not None and launch_options != get_launch_options(appid):
        path = get_localconfig_path()
        key = (*APPS_PATH, appid, "LaunchOptions")
        text = _read(path)
        text = set_vdf_value(text, key, launch_options) if launch_options else remove_vdf_entry(text, key)
        changes.append((path, text))
    if compat_tool is not None and compat_tool != get_compat_tool(appid):
        path = get_config_path()
        text = _read(path)
        key = (*COMPAT_PATH, appid)
        if compat_tool:
            for name, value in (("name", compat_tool), ("config", ""), ("priority", COMPAT_PRIORITY)):
                text = set_vdf_value(text, (*key, name), value)
        else:
            text = remove_vdf_entry(text, key)
        changes.append((path, text))
    if changes and steam_is_running:
        raise SteamRunningError("Close Steam first, or it will undo the change")
    for path, text in changes:
        _write(path, text)
