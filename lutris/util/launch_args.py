"""Lists of suggested launch arguments for a game, and what ticking one changes in Lutris' options.

Vanilla Slops (launchoptions.dev) has these lists, but only answers browsers. So Lutris finds the page,
the user copies its text, and this module takes the options out of it.
"""

import json
import re
import shlex
from typing import Any, TypedDict

from lutris.api import search_games
from lutris.config import LutrisConfig
from lutris.util import gamescope_options, launch_string
from lutris.util.flags.values import split_env
from lutris.util.game_tools import split_prefix

PAGE_URL = "https://launchoptions.dev/game/%s"
_COMMAND_LINE = re.compile(r"(--?|[+/])[A-Za-z]\S*(\s+\S+){0,3}$|[A-Z_][A-Z0-9_]*=\S")
# What follows the list on the page, and labels within it
_END = ("how to set a launch option", "related games")
_LABEL = re.compile(r"(safe|caution|experimental|source|added|checked|details|copy|category|risk)\b", re.I)


class Suggestion(TypedDict):
    command: str
    description: str


def find_steam_game(name: str) -> tuple[str, str] | None:
    """The Steam application ID and title that belong to a name, from Lutris' own game search"""
    found = []
    for game in search_games(name).get("results") or []:
        for provided in game.get("provider_games") or []:
            if provided["service"] == "steam" and str(provided["slug"]).isdigit():
                found.append((str(provided["slug"]), str(game["name"])))
    for appid, title in found:
        if title.casefold() == name.strip().casefold():
            return appid, title
    return found[0] if found else None


def _from_json(content: Any) -> list[Suggestion]:
    if isinstance(content, dict):
        content = content.get("launch_options") or content.get("options") or []
    return [
        {
            "command": str(item.get("command") or item.get("option") or "").strip(),
            "description": str(item.get("description") or item.get("effect") or "").strip(),
        }
        for item in content
        if isinstance(item, dict)
    ]


def _from_text(text: str) -> list[Suggestion]:
    suggestions: list[Suggestion] = []
    for line in (line.strip() for line in text.splitlines()):
        if line.casefold().startswith(_END):
            break
        if _COMMAND_LINE.match(line) or launch_string.COMMAND in line.split():
            suggestions.append({"command": line, "description": ""})
        elif suggestions and " " in line and not _LABEL.match(line):
            # The description is the longest text that comes with a command
            if len(line) > len(suggestions[-1]["description"]):
                suggestions[-1]["description"] = line
    return suggestions


def parse_suggestions(text: str) -> list[Suggestion]:
    """The options in text copied from a game's page, or in JSON"""
    try:
        suggestions = _from_json(json.loads(text))
    except (ValueError, TypeError):
        suggestions = _from_text(text)
    unique: dict[str, Suggestion] = {}
    for suggestion in suggestions:
        if suggestion["command"]:
            unique.setdefault(suggestion["command"], suggestion)
    return list(unique.values())


def _split_wrapper(wrapper: list[str]) -> tuple[dict[str, Any], list[str], list[str]]:
    """The settings Lutris has for a wrapper, gamescope's other options, and what is left"""
    switches: dict[str, Any] = {}
    gamescope: list[str] = []
    wrapper = list(wrapper)
    if "gamescope" in wrapper and "--" in wrapper[wrapper.index("gamescope") :]:
        start = wrapper.index("gamescope")
        end = wrapper.index("--", start)
        switches, gamescope = gamescope_options.extract(
            wrapper[start + 1 : end], gamescope_options.get_gamescope_names()
        )
        del wrapper[start : end + 1]
        switches["gamescope"] = True
    tools, wrapper = split_prefix(wrapper)
    return {**switches, **tools}, gamescope, wrapper


def _split_env(tokens: list[str], config: LutrisConfig) -> tuple[dict[str, Any], dict[str, Any]]:
    return split_env(dict(launch_string.unquote(token).split("=", 1) for token in tokens), config.runner_slug)


def _contains(text: str | None, tokens: list[str]) -> bool:
    return not tokens or launch_string.find_sequence(launch_string.split(text or ""), tokens) >= 0


def is_enabled(command: str, config: LutrisConfig) -> bool:
    parts = launch_string.parse(command)
    switches, gamescope, wrapper = _split_wrapper(parts.wrapper)
    env = config.system_config.get("env") or {}
    options, wanted = _split_env(parts.env, config)
    switches.update(options)
    return (
        bool(parts.env or parts.wrapper or parts.args)
        and all(str(env.get(name)) == value for name, value in wanted.items())
        and all(config.system_config.get(option) == value for option, value in switches.items())
        and _contains(config.system_config.get("gamescope_flags"), gamescope)
        and _contains(config.system_config.get("prefix_command"), wrapper)
        and _contains(config.game_config.get("args"), parts.args)
    )


def _change(section: dict[str, Any], key: str, current: str | None, tokens: list[str], enabled: bool) -> None:
    if tokens:
        change = launch_string.add_sequence if enabled else launch_string.remove_sequence
        text = " ".join(change(launch_string.split(current or ""), tokens))
        if text:
            section[key] = text
        else:
            section.pop(key, None)


def set_enabled(command: str, config: LutrisConfig, enabled: bool) -> list[tuple[str, str]]:
    """Put a command in the options it belongs to, or take it out. Returns the (section, option)
    pairs that can have changed."""
    parts = launch_string.parse(command)
    switches, gamescope, wrapper = _split_wrapper(parts.wrapper)
    system, game = config.raw_system_config, config.raw_game_config
    changed = []
    options, variables = _split_env(parts.env, config)
    switches.update(options)
    if variables:
        env = dict(system.get("env") or {})
        for name, value in variables.items():
            if enabled:
                env[name] = value
            else:
                env.pop(name, None)
        if env:
            system["env"] = env
        else:
            system.pop("env", None)
        changed.append(("system", "env"))
    for option, value in switches.items():
        if enabled:
            system[option] = value
        else:
            system.pop(option, None)
        changed.append(("system", option))
    for section, key, tokens, cascaded in (
        ("system", "gamescope_flags", gamescope, config.system_config),
        ("system", "prefix_command", wrapper, config.system_config),
        ("game", "args", parts.args, config.game_config),
    ):
        if tokens:
            _change(system if section == "system" else game, key, cascaded.get(key), tokens, enabled)
            changed.append((section, key))
    config.update_cascaded_config()
    for option, value in switches.items():
        # It is on for the whole runner or system
        if not enabled and value is True and config.system_config.get(option):
            system[option] = False
            config.update_cascaded_config()
    return changed


def quote_env(env: dict[str, Any]) -> list[str]:
    return ["%s=%s" % (name, shlex.quote(str(value))) for name, value in env.items()]
