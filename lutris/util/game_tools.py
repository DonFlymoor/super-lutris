"""The programs that can run with a game, for the Game Tools page.

Each has a system option. 'Command prefix' is for other programs; split_prefix() takes these out of it.
"""

import glob
from collections.abc import Callable
from dataclasses import dataclass
from gettext import gettext as _
from typing import Any

from lutris.util import launch_string, system

# Layers of the flag catalogue that are shown with their tool and not on the Flags page
TOOL_LAYERS = {"gamescope", "mangohud", "vkbasalt"}
VKBASALT_LAYERS = ("/usr/share/vulkan/implicit_layer.d/vkBasalt*.json", "/etc/vulkan/implicit_layer.d/vkBasalt*.json")
DLSS_SWAPPER = "dlss-swapper"
# What CachyOS' dlss-swapper sets, over any other value
DLSS_SWAPPER_VARIABLES = {
    "PROTON_ENABLE_NGX_UPDATER",
    "DXVK_NVAPI_DRS_NGX_DLSS_RR_OVERRIDE",
    "DXVK_NVAPI_DRS_NGX_DLSS_SR_OVERRIDE",
    "DXVK_NVAPI_DRS_NGX_DLSS_FG_OVERRIDE",
    "DXVK_NVAPI_DRS_NGX_DLSS_RR_OVERRIDE_RENDER_PRESET_SELECTION",
    "DXVK_NVAPI_DRS_NGX_DLSS_SR_OVERRIDE_RENDER_PRESET_SELECTION",
}


@dataclass(frozen=True)
class Tool:
    name: str  # also the layer of its flags and the 'tool' of its system options
    section: str
    is_installed: Callable[[], bool]
    # For tools that are a command in front of the game
    command: str = ""
    label: str = ""
    help: str = ""
    gpu: str = ""  # the driver it needs

    @property
    def key(self) -> str:
        return "tool:" + self.name


def _wrapper(command: str, section: str, label: str, help_text: str, gpu: str = "") -> Tool:
    return Tool(command, section, lambda: bool(system.can_find_executable(command)), command, label, help_text, gpu)


TOOLS = [
    Tool("gamescope", _("Gamescope"), lambda: bool(system.can_find_executable("gamescope"))),
    Tool("mangohud", _("MangoHud"), lambda: bool(system.can_find_executable("mangohud"))),
    Tool("gamemode", _("GameMode"), lambda: bool(system.can_find_executable("gamemoderun"))),
    _wrapper(
        "game-performance",
        _("Game Performance"),
        _("Enable performance power profile"),
        _("Uses the performance power profile and prevents sleep while the game runs. GameMode is similar."),
    ),
    _wrapper(
        DLSS_SWAPPER,
        _("DLSS Swapper"),
        _("Enable latest DLSS"),
        _("Uses the newest DLSS and its latest presets for upscaling, ray reconstruction and frame generation."),
        "nvidia",
    ),
    Tool("vkbasalt", _("vkBasalt"), lambda: any(glob.glob(pattern) for pattern in VKBASALT_LAYERS)),
    _wrapper(
        "zink-run",
        _("Zink"),
        _("Enable OpenGL through Vulkan"),
        _("Runs OpenGL games with Mesa's Zink driver. This does nothing for Vulkan and DirectX games with DXVK."),
    ),
    _wrapper(
        "obs-gamecapture",
        _("OBS Game Capture"),
        _("Enable capture by OBS"),
        _("Lets OBS Studio record the game with its Game Capture source."),
    ),
]


def get_wrappers(system_config: dict[str, Any]) -> list[str]:
    """The commands to put in front of the game"""
    return [tool.command for tool in TOOLS if tool.command and system_config.get(tool.key) and tool.is_installed()]


def split_prefix(tokens: list[str]) -> tuple[dict[str, Any], list[str]]:
    """The options for the tools in a command prefix, and what is left of it"""
    keys = {tool.command: tool.key for tool in TOOLS if tool.command}
    keys.update(gamemoderun="gamemode", mangohud="mangohud")
    options: dict[str, Any] = {}
    others = []
    for token, following in zip(tokens, [*tokens[1:], ""]):
        if token in keys and not following.startswith("-"):  # not if it has arguments
            options[keys[token]] = True
        else:
            others.append(token)
    return options, others
