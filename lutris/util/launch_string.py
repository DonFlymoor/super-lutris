"""Takes apart and puts together launch options in Steam's format: NAME=value wrapper %command% -argument

Steam hands these to a shell, so quotes, ~ and $ mean something. The pieces are therefore kept as they
were written, and only what Lutris adds is quoted here.
"""

import re
import shlex
from dataclasses import dataclass, field

COMMAND = "%command%"
DLL_OVERRIDES = "WINEDLLOVERRIDES"
_TOKEN = re.compile(r"""(?:[^\s"'\\]|\\.|"(?:\\.|[^"\\])*"|'[^']*'|["'\\])+""", re.S)
_ASSIGNMENT = re.compile(r"[A-Za-z_]\w*=")


@dataclass
class LaunchString:
    env: list[str] = field(default_factory=list)  # NAME=value
    wrapper: list[str] = field(default_factory=list)
    args: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        if not self.env and not self.wrapper:
            return " ".join(self.args)
        return " ".join([*self.env, *self.wrapper, COMMAND, *self.args])


def split(text: str) -> list[str]:
    return _TOKEN.findall(text)


def unquote(token: str) -> str:
    try:
        return "".join(shlex.split(token))
    except ValueError:  # unbalanced quotes
        return token


def parse(text: str) -> LaunchString:
    tokens = split(text)
    if COMMAND in tokens:
        index = tokens.index(COMMAND)
        before, args = tokens[:index], tokens[index + 1 :]
    elif tokens and all(_ASSIGNMENT.match(token) for token in tokens):
        before, args = tokens, []  # just variables, the way websites list them
    else:
        before, args = [], tokens
    count = 0
    while count < len(before) and _ASSIGNMENT.match(before[count]):
        count += 1
    return LaunchString(before[:count], before[count:], args)


def find_sequence(tokens: list[str], wanted: list[str]) -> int:
    """Where 'wanted' occurs in 'tokens' as a whole, or -1"""
    plain, wanted = [unquote(token) for token in tokens], [unquote(token) for token in wanted]
    for index in range(len(plain) - len(wanted) + 1) if wanted else ():
        if plain[index : index + len(wanted)] == wanted:
            return index
    return -1


def add_sequence(tokens: list[str], wanted: list[str]) -> list[str]:
    return tokens if find_sequence(tokens, wanted) >= 0 else tokens + wanted


def remove_sequence(tokens: list[str], unwanted: list[str]) -> list[str]:
    index = find_sequence(tokens, unwanted)
    return tokens if index < 0 else tokens[:index] + tokens[index + len(unwanted) :]


def _names(env: list[str]) -> set[str]:
    return {token.partition("=")[0] for token in env}


def _split_overrides(token: str) -> list[str]:
    """The parts of a WINEDLLOVERRIDES=... token, or nothing if it is another variable"""
    name, _equals, value = unquote(token).partition("=")
    return [part for part in value.split(";") if part] if name == DLL_OVERRIDES else []


def _join_overrides(parts: list[str]) -> list[str]:
    return ["%s=%s" % (DLL_OVERRIDES, shlex.quote(";".join(parts)))] if parts else []


def without(own: LaunchString, applied: LaunchString) -> LaunchString:
    """What is left of the options in Steam without what Lutris put there earlier"""
    applied_overrides = [part for token in applied.env for part in _split_overrides(token)]
    env = []
    for token in own.env:
        overrides = _split_overrides(token)
        if applied_overrides and overrides:  # these are combined, so only take out Lutris' own
            env += _join_overrides([part for part in overrides if part not in applied_overrides])
        elif token not in applied.env:
            env.append(token)
    return LaunchString(
        env,
        remove_sequence(own.wrapper, applied.wrapper),
        remove_sequence(own.args, applied.args),
    )


def get_additions(own: LaunchString, added: LaunchString) -> LaunchString:
    """The part of 'added' to put into the user's options, without wrappers and arguments already there"""
    wrapper = list(added.wrapper)
    for name in ("gamemoderun", "mangohud", "gamescope"):
        if name in own.wrapper and name in wrapper:
            start = wrapper.index(name)
            end = wrapper.index("--", start) if name == "gamescope" and "--" in wrapper[start:] else start
            del wrapper[start : end + 1]
    args = [] if find_sequence(own.args, added.args) >= 0 else added.args
    return LaunchString(added.env, wrapper, args)


def merge(own: LaunchString, additions: LaunchString) -> LaunchString:
    """Combine them. A variable that both set gets Lutris' value, but DLL overrides are added up."""
    names = _names(additions.env)
    env = [token for token in own.env if token.partition("=")[0] not in names]
    for token in additions.env:
        overrides = _split_overrides(token)
        own_overrides = [part for other in own.env for part in _split_overrides(other) if part not in overrides]
        env += _join_overrides(own_overrides + overrides) if overrides else [token]
    return LaunchString(
        env,
        additions.wrapper + own.wrapper,
        own.args + additions.args,
    )
