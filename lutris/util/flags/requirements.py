"""What else has to be on before a flag does anything."""

import re
from collections.abc import Callable
from gettext import gettext as _

from lutris.config import LutrisConfig
from lutris.util import cache_single
from lutris.util.flags.catalog import Flag, get_catalog
from lutris.util.flags.curated import DEFAULT_ON
from lutris.util.flags.values import get_value, is_off
from lutris.util.graphics.gpu import get_gpus


def _is_true(value: object) -> bool:
    return bool(value) and not is_off(str(value))


class Situation:
    """The settings that flags can depend on"""

    def __init__(self, config: LutrisConfig) -> None:
        self.runner = config.runner_slug
        self.runner_config = config.runner_config
        self.system_config = config.system_config
        self.env = config.system_config.get("env") or {}
        self.gamescope = _is_true(self.system_config.get("gamescope"))
        self.mangohud = _is_true(self.system_config.get("mangohud"))
        wants_hdr = self.runner == "wine" and _is_true(self.runner_config.get("proton_hdr"))
        graphics = self.runner_config.get("Graphics")
        self.wayland = (
            graphics == "wayland"
            or (wants_hdr and not self.gamescope and graphics != "x11")
            or self.is_set("PROTON_ENABLE_WAYLAND")
            or self.is_set("PROTON_USE_WAYLAND")
        )
        self.hdr = self.wayland or (self.gamescope and (wants_hdr or _is_true(self.system_config.get("gamescope_hdr"))))
        self.gpu = self._get_gpu_driver()

    def _get_gpu_driver(self) -> str:
        """The kernel driver of the GPU that runs the game: the selected one, or else a dedicated one"""
        gpus = get_gpus()
        selected = gpus.get(self.system_config.get("gpu") or "")
        drivers = [selected.driver] if selected else [gpu.driver for gpu in gpus.values()]
        for driver in ("nvidia", "amdgpu"):
            if driver in drivers:
                return driver
        return drivers[0] if drivers else ""

    def is_set(self, name: str) -> bool:
        return _is_true(self.env.get(name))

    def has(self, key: str) -> bool:
        """True if a flag of the page is on, or is on by default"""
        flag = get_catalog().get(key)
        value = get_value(flag, self.system_config) if flag else None
        return _is_true(value) if value is not None else bool(flag and flag.name in DEFAULT_ON)

    def has_runner_option(self, name: str) -> bool:
        """True unless plain Lutris runner options turn a component off"""
        return self.runner != "wine" or _is_true(self.runner_config.get(name))


Check = Callable[[Situation], bool]


def _flag(key: str) -> Check:
    return lambda situation: situation.has(key)


@cache_single
def _is_steam_deck() -> bool:
    try:
        with open("/sys/class/dmi/id/product_name", encoding="utf-8") as dmi_file:
            return dmi_file.read().strip() in ("Jupiter", "Galileo")
    except OSError:
        return False


def _amd_or_optiscaler(situation: Situation) -> bool:
    return situation.gpu == "amdgpu" or situation.is_set("PROTON_USE_OPTISCALER")


# (layer or "", pattern for the name, what is needed, check). All that fit a flag have to be met.
RULES: list[tuple[str, str, str, Check]] = [
    ("gamescope", "", _("Gamescope"), lambda s: s.gamescope),
    ("mangohud", "", _("MangoHud"), lambda s: s.mangohud),
    # In gamescope, Lutris uses MangoHud's separate overlay, which can't change how the game runs
    ("mangohud", "^(fps_limit|vsync|gl_vsync|af$|picmip)", _("gamescope to be off"), lambda s: not s.gamescope),
    ("vkbasalt", "^VKBASALT_", _("vkBasalt"), lambda s: s.is_set("ENABLE_VKBASALT")),
    ("nvidia", "", _("an NVIDIA GPU"), lambda s: s.gpu == "nvidia"),
    ("mesa", "", _("a GPU that uses Mesa"), lambda s: s.gpu != "nvidia"),
    ("mesa", "^RADV_|^ACO_", _("an AMD GPU"), lambda s: s.gpu == "amdgpu"),
    ("mesa", "^INTEL_|^ANV_", _("an Intel GPU"), lambda s: s.gpu in ("i915", "xe")),
    ("dxvk", "", _("DXVK"), lambda s: s.has_runner_option("dxvk") and not s.is_set("PROTON_USE_WINED3D")),
    ("vkd3d", "", _("VKD3D"), lambda s: s.runner_config.get("vkd3d") is not False),
    (
        "wine", "", _("DXVK to be off"),
        lambda s: s.is_set("PROTON_USE_WINED3D") or (s.runner == "wine" and not s.has_runner_option("dxvk")),
    ),
    (
        "nvapi", "", _("an NVIDIA GPU and DXVK-NVAPI"),
        lambda s: s.gpu == "nvidia" and s.has_runner_option("dxvk_nvapi") and not s.is_set("PROTON_DISABLE_NVAPI"),
    ),
    # HDR and Wayland
    ("", r"^(DXVK_HDR|DXVK_NO_HDR|dxgi\.enableHDR|PROTON_FORCE_HDR)$", _("HDR through gamescope or Wayland"),
     lambda s: s.hdr),
    ("", "^ENABLE_HDR_WSI$", _("Wayland without gamescope"), lambda s: s.wayland and not s.gamescope),
    ("", "^(WAYLANDDRV_|WINE_DISABLE_VULKAN_OPWR|PROTON_USE_X11_EXCLUSIVE)", _("the Wayland graphics driver"),
     lambda s: s.wayland),
    ("", "^PROTON_NO_XIM$", _("the X11 graphics driver"), lambda s: not s.wayland),
    ("gamescope", "^--(hdr-|sdr-gamut)", _("HDR in gamescope"), lambda s: s.hdr),
    ("gamescope", "^--hdr-itm-(sdr|target)", _("'Turn SDR into HDR'"), _flag("gamescope:--hdr-itm-enabled")),
    # Gamescope's own modes. On a desktop it runs in a window of the session
    ("gamescope", "^--vr-", _("the OpenVR backend"),
     lambda s: "openvr" in str(s.system_config.get("gamescope_flags") or "")),
    ("gamescope", "^--(prefer-output|default-touch-mode|generate-drm-mode|immediate-flips|mura-map|disable-layers|"
     "debug-layers|force-composition|force-orientation)", _("gamescope to run without a desktop"),
     lambda s: "drm" in str(s.system_config.get("gamescope_flags") or "")),
    ("gamescope", "^--reshade-technique", _("a ReShade effect"), _flag("gamescope:--reshade-effect")),
    # GPUs
    ("proton", "DLSS|STREAMLINE|NGX|NVAPI|NVIDIA|VKREFLEX", _("an NVIDIA GPU"), lambda s: s.gpu == "nvidia"),
    ("proton", "FSR4|FFX4|MLFG", _("an AMD GPU or OptiScaler"), _amd_or_optiscaler),
    ("proton", "HIDE_VANGOGH", _("a Steam Deck"), lambda s: _is_steam_deck()),
    ("nvapi", "ALLOW_OTHER_DRIVERS", _("a GPU that isn't NVIDIA's"), lambda s: s.gpu != "nvidia"),
    ("dxvk", "hideNvkGpu", _("NVIDIA's open source driver NVK"), lambda s: s.gpu == "nouveau"),
    ("dxvk", "hideNvidiaGpu", _("an NVIDIA GPU"), lambda s: s.gpu == "nvidia"),
    ("dxvk", "hideAmdGpu", _("an AMD GPU"), lambda s: s.gpu == "amdgpu"),
    ("dxvk", "hideIntelGpu", _("an Intel GPU"), lambda s: s.gpu in ("i915", "xe")),
    ("proton", "HIDE_APU|NATIVE_AGS", _("an AMD GPU"),
     lambda s: any(gpu.driver == "amdgpu" for gpu in get_gpus().values())),
    ("proton", "HIDE_INTEL", _("an Intel GPU"),
     lambda s: any(gpu.driver in ("i915", "xe") for gpu in get_gpus().values())),
    # Flags that refine another one
    ("", "^PROTON_(FSR4_(MODEL|INDICATOR)|MLFG_UPGRADE)$", _("'Upgrade FSR 3.1 to FSR 4'"),
     lambda s: s.is_set("PROTON_FSR4_UPGRADE")),
    ("", "^PROTON_NVIDIA_LIBS_NO_32BIT$", _("'PhysX, CUDA and OptiX'"), lambda s: s.is_set("PROTON_NVIDIA_LIBS")),
    ("", "^PROTON_NVIDIA_(LIBS|NV)", _("'New way to run 32-bit games' to be off"),
     lambda s: not s.is_set("PROTON_USE_WOW64")),
    ("", "^NVPRESENT_QUEUE_FAMILY$", _("NVIDIA Smooth Motion"), lambda s: s.is_set("NVPRESENT_ENABLE_SMOOTH_MOTION")),
    ("", "^__GL_SHARPEN_(VALUE|IGNORE)", _("'Sharpen the image'"), lambda s: s.is_set("__GL_SHARPEN_ENABLE")),
    ("", "^PROTON_LOG_DIR$", _("'Write a Proton log'"), lambda s: s.is_set("PROTON_LOG")),
    ("", "^VKD3D_LOG_FILE$", _("a log level for DirectX 12"), lambda s: bool(s.env.get("VKD3D_DEBUG"))),
    ("", "^dxr12$", _("ray tracing"), lambda s: not s.has("vkd3d:nodxr")),
    ("", "^fps_limit_method$", _("a frame rate limit in MangoHud"), _flag("mangohud:fps_limit")),
    ("", "^WINE_FULLSCREEN_FSR_", _("'Enable AMD FidelityFX Super Resolution' in the Runner options"),
     lambda s: s.is_set("WINE_FULLSCREEN_FSR") or (s.runner == "wine" and _is_true(s.runner_config.get("fsr")))),
    ("", "^DXVK_SHADER_CACHE_PATH$", _("DXVK's shader cache"), _flag("env:DXVK_SHADER_CACHE")),
    ("", "^DXVK_NVAPI_VKREFLEX_", _("'NVIDIA Reflex in Vulkan games'"), lambda s: s.is_set("DXVK_NVAPI_VKREFLEX")),
]  # fmt: skip


def get_missing(flag: Flag, situation: Situation) -> str | None:
    """What a flag needs that is not there, or None if it works"""
    for layer, pattern, needed, check in RULES:
        if layer in ("", flag.layer) and re.search(pattern, flag.name) and not check(situation):
            return needed
    return None
