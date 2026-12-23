"""Which of gamescope's options Lutris has a setting of its own for.

Everything ends up on one gamescope command line, where the last value wins. An option should therefore
be set in one place only: its own setting if there is one, and 'Custom Settings' if not.
"""

from gettext import gettext as _
from typing import Any

from lutris.util.launch_string import split, unquote

RESOLUTIONS = {
    "gamescope_output_res": (("-W", "--output-width"), ("-H", "--output-height")),
    "gamescope_game_res": (("-w", "--nested-width"), ("-h", "--nested-height")),
}
# names: (setting, its value, or None if the option has one)
SIMPLE: dict[tuple[str, ...], tuple[str, Any]] = {
    ("-r", "--nested-refresh"): ("gamescope_fps_limiter", None),
    ("-f", "--fullscreen"): ("gamescope_window_mode", "-f"),
    ("-b", "--borderless"): ("gamescope_window_mode", "-b"),
    ("--hdr-enabled",): ("gamescope_hdr", True),
    ("--force-grab-cursor",): ("gamescope_force_grab_cursor", True),
    ("--mangoapp",): ("mangohud", True),
}
SHARPNESS = ("--fsr-sharpness", "--sharpness")
FILTER = ("-F", "--filter")
LABELS = {
    "gamescope_output_res": _("Output Resolution"),
    "gamescope_game_res": _("Game Resolution"),
    "gamescope_fps_limiter": _("Framerate Limiter"),
    "gamescope_window_mode": _("Window Mode"),
    "gamescope_fsr_sharpness": _("FSR Level"),
}


def _take(tokens: list[str], names: tuple[str, ...], has_value: bool) -> tuple[str | None, list[str]]:
    """The last value of an option, and the tokens without it"""
    value, rest, index = None, [], 0
    while index < len(tokens):
        name, equals, inline = tokens[index].partition("=")
        if name not in names:
            rest.append(tokens[index])
        elif not has_value:
            value = name
        elif equals:
            value = unquote(inline)
        elif index + 1 < len(tokens):
            index += 1
            value = unquote(tokens[index])
        else:
            rest.append(tokens[index])
        index += 1
    return value, rest


def extract(tokens: list[str]) -> tuple[dict[str, Any], list[str]]:
    """Take gamescope's options apart into Lutris' settings, and what has to go in Custom Settings"""
    found: dict[str, Any] = {}
    for option, (width_names, height_names) in RESOLUTIONS.items():
        width, rest = _take(tokens, width_names, True)
        height, rest = _take(rest, height_names, True)
        if width and height:  # the setting needs both
            found[option] = "%sx%s" % (width, height)
            tokens = rest
    for names, (option, fixed) in SIMPLE.items():
        value, tokens = _take(tokens, names, fixed is None)
        if value is not None:
            found[option] = value if fixed is None else fixed
    # FSR Level also selects the FSR filter, so it doesn't fit the sharpness of another one
    sharpness, rest = _take(tokens, SHARPNESS, True)
    scaler_filter, rest = _take(rest, FILTER, True)
    if sharpness and scaler_filter == "fsr":
        found["gamescope_fsr_sharpness"] = sharpness
        tokens = rest
    return found, tokens


def get_custom_settings_warning(_option_key: str, config: Any) -> str | None:
    """Tell which options in Custom Settings are at odds with a setting of their own"""
    system_config = config.system_config
    tokens = split(system_config.get("gamescope_flags") or "")
    found, _rest = extract(tokens)
    clashes = [
        LABELS[option]
        for option, value in found.items()
        if option in LABELS and system_config.get(option) and str(system_config[option]).lower() != str(value).lower()
    ]
    if system_config.get("gamescope_fsr_sharpness") and LABELS["gamescope_fsr_sharpness"] not in clashes:
        if any(_take(tokens, names, True)[0] for names in (SHARPNESS, FILTER)):
            clashes.append(LABELS["gamescope_fsr_sharpness"])
    if not clashes:
        return None
    return _("<b>Warning</b> This sets something else than these options: %s. Set it in one place only.") % ", ".join(
        clashes
    )


def get_filter_warning(_option_key: str, config: Any) -> str | None:
    if config.system_config.get("gamescope_fsr_sharpness"):
        return _("Not used, because 'FSR Level' in the System options selects the FSR filter.")
    return None


def get_framerate_warning(_option_key: str, config: Any) -> str | None:
    if config.system_config.get("gamescope_fps_limiter"):
        return _(
            "'Framerate Limiter' in the System options sets the refresh rate that this divides, so the result "
            "can be lower than either."
        )
    return None
