"""Hand-written knowledge that upstream sources don't provide in a usable form.

Everything here was checked against the source or documentation named beside it.
"""


def _extra(layer: str, target: str, name: str, type_: str, help_text: str) -> dict:
    return {"layer": layer, "target": target, "name": name, "type": type_, "help": help_text}


# Shown without the Advanced switch
BASIC = {
    "PROTON_NO_NTSYNC", "PROTON_USE_WOW64", "PROTON_ENABLE_WAYLAND", "PROTON_ENABLE_HDR", "PROTON_NO_WM_DECORATION",
    "PROTON_NVIDIA_LIBS", "NVPRESENT_QUEUE_FAMILY", "PROTON_FSR4_INDICATOR", "PROTON_LOG_DIR", "WINE_USE_TAKE_FOCUS",
    "WINE_ENABLE_TIMEOUT_FIX", "--hdr-itm-sdr-nits", "--hdr-itm-target-nits", "PROTON_DXVK_GPLASYNC",
    "PROTON_DLSS_UPGRADE", "PROTON_DLSS_INDICATOR", "PROTON_FSR4_UPGRADE", "PROTON_XESS_UPGRADE",
    "PROTON_DXVK_LOWLATENCY", "PROTON_VKD3D_LOWLATENCY", "PROTON_USE_OPTISCALER", "PROTON_PREFER_SDL",
    "PROTON_HIDE_NVIDIA_GPU", "PROTON_LOG", "PROTON_FORCE_HDR", "PROTON_USE_PIPEWIRE", "PROTON_LOCAL_SHADER_CACHE",
    "WAYLANDDRV_PRIMARY_MONITOR", "WAYLANDDRV_RAWINPUT", "WINE_DISABLE_VULKAN_OPWR", "DXVK_NVAPI_VKREFLEX",
    "DXVK_HDR", "DXVK_NO_HDR", "DXVK_HUD", "DXVK_FRAME_RATE", "VKD3D_FRAME_RATE", "VKD3D_SWAPCHAIN_PRESENT_MODE",
    "dxvk.maxFrameRate", "dxgi.maxFrameRate", "d3d9.maxFrameRate", "dxgi.maxFrameLatency", "dxgi.syncInterval",
    "dxvk.tearFree", "nodxr", "dxr", "no_upload_hvv", "single_queue",
    "--adaptive-sync", "--immediate-flips", "--rt", "--scaler", "--filter", "--sharpness", "--hdr-sdr-content-nits",
    "--hdr-itm-enabled", "--backend", "--expose-wayland", "--framerate-limit", "--prefer-output", "--display-index",
    "renderer", "csmt",
    "__GL_THREADED_OPTIMIZATIONS", "__GL_SYNC_TO_VBLANK", "__GL_VRR_ALLOWED", "__GL_SHADER_DISK_CACHE_SIZE",
    "DXVK_NVAPI_DRS_NGX_DLSS_SR_OVERRIDE", "DXVK_NVAPI_DRS_NGX_DLSS_SR_OVERRIDE_RENDER_PRESET_SELECTION",
    "DXVK_NVAPI_DRS_NGX_DLSS_RR_OVERRIDE", "DXVK_NVAPI_DRS_NGX_DLSS_FG_OVERRIDE",
    "NVPRESENT_ENABLE_SMOOTH_MOTION", "MESA_SHADER_CACHE_MAX_SIZE", "MESA_VK_WSI_PRESENT_MODE", "RADV_PERFTEST",
    "preset", "MANGOHUD_CONFIGFILE", "ENABLE_VKBASALT", "VKBASALT_CONFIG_FILE",
    "fps_limit", "fps_limit_method", "vsync", "SDL_VIDEODRIVER", "SDL_VIDEO_DRIVER", "QT_QPA_PLATFORM", "GDK_BACKEND",
}  # fmt: skip

# What Lutris already has a control for, or sets by itself. The flags page must not offer these twice.
HIDDEN = {
    # System options: Gamescope, GPU, MangoHud
    "--output-width", "--output-height", "--nested-width", "--nested-height", "--nested-refresh", "--fullscreen",
    "--borderless", "--hdr-enabled", "--mangoapp", "--force-grab-cursor", "--fsr-sharpness", "--sharpness",
    "--prefer-vk-device",
    "DRI_PRIME", "VK_DRIVER_FILES", "VK_ICD_FILENAMES",
    # Older names of something else here
    "PROTON_USE_WAYLAND", "PROTON_USE_HDR", "PROTON_USE_SDL",
    # Only for gamescope's or umu's own use
    "--help", "--version", "--ready-fd", "--stats-path", "--label", "--new-session-id", "--respawn", "PROTON_VERB",
    # The separate settings on the flags page end up in these
    "DXVK_CONFIG", "VKD3D_CONFIG", "WINE_D3D_CONFIG", "MANGOHUD_CONFIG",
}  # fmt: skip

# The Wine runner has options for these: Graphics driver, Enable HDR, DXVK, Esync, Fsync, FSR, debugging output.
# Steam's has not, so they are only shown for Steam games.
RUNNER_OPTIONS = {
    "PROTON_ENABLE_WAYLAND", "PROTON_ENABLE_HDR", "PROTON_USE_WINED3D", "PROTON_NO_ESYNC", "PROTON_NO_FSYNC",
    "WINE_FULLSCREEN_FSR", "DXVK_LOG_LEVEL",
}  # fmt: skip

# On unless they are turned off. Sources: dxvk.conf, where the default is the value given; proton READMEs
DEFAULT_ON = {
    "dxgi.enableHDR", "d3d9.hideIntelGpu", "d3d11.exposeDriverCommandLists", "dxvk.enableUnifiedImageLayouts",
    "dxvk.enableImplicitResolves", "dxvk.enableNvRawAccessChains", "dxvk.enableNvCudaInterop", "d3d9.dpiAware",
    "d3d9.supportDFFormats", "d3d9.supportX4R4G4B4", "d3d9.enumerateByDisplays", "d3d9.adapterGroups",
    "d3d9.countLosableResources",
    "DXVK_SHADER_CACHE", "DXVK_STATE_CACHE", "PROTON_FORCE_LARGE_ADDRESS_AWARE", "PROTON_USE_PIPEWIRE",
    "PROTON_NVIDIA_NVML", "PROTON_DUALSENSE_BT_AS_USB", "PROTON_DUALSENSE_BT_HAPTICS", "PROTON_DUALSHOCK4_BT_AS_USB",
    "PROTON_DUALSHOCK4_BT_AUDIO", "PROTON_SONY_AUTO_XINPUT", "PROTON_SONY_BT_STEADY_REPORTS",
    "__GL_VRR_ALLOWED", "__GL_ALLOW_FXAA_USAGE", "__GL_SYNC_TO_VBLANK",
}  # fmt: skip

# gamescope's one-letter options, from its --help
GAMESCOPE_SHORT = {
    "--max-scale": "-m", "--scaler": "-S", "--filter": "-F", "--mouse-sensitivity": "-s", "--hide-cursor-delay": "-C",
    "--steam": "-e", "--nested-unfocused-refresh": "-o", "--grab": "-g", "--prefer-output": "-O",
}  # fmt: skip

# Old name to new name. Sources: the "Retired environment variables" table in proton-cachyos' README; dxvk's
# v3.0 source, which has dxvk.maxFrameRate and no longer reads DXVK_FRAME_RATE; gamescope 3.16's main.cpp
REPLACED_BY = {
    "PROTON_VKREFLEX": "DXVK_NVAPI_VKREFLEX",
    "PROTON_MEDIA_USE_GST": "PROTON_MEDIA_FORCE_GST",
    "DXVK_FRAME_RATE": "dxvk.maxFrameRate",
    "DXVK_STATE_CACHE": "DXVK_SHADER_CACHE",
    "DXVK_STATE_CACHE_PATH": "DXVK_SHADER_CACHE_PATH",
    "dxvk.disableNvLowLatency2": "dxvk.enableNvLowLatency2",
    "PROTON_ENABLE_NVAPI": "PROTON_DISABLE_NVAPI",
    "PROTON_USE_D7VK": "PROTON_NO_D7VK",
    "--hdr-itm-enable": "--hdr-itm-enabled",
}

TYPES = {
    "DXVK_HDR": "bool",
    "DXVK_NO_HDR": "bool",
    "DXVK_SHADER_CACHE": "bool",
    "DXVK_STATE_CACHE": "bool",
    "DXVK_ENABLE_NVAPI": "bool",
    "WINE_USE_KWIN_HACKS": "bool",
    "WINE_DISABLE_VULKAN_OPWR": "bool",
    "WINE_DO_NOT_CREATE_DXGI_DEVICE_MANAGER": "bool",
    "WINE_FULLSCREEN_INTEGER_SCALING": "bool",
    # These take other values too, which can still be typed in the 'Environment variables' table
    "PROTON_LOG": "bool",
    "DXVK_NVAPI_VKREFLEX": "bool",
    "WINEALSA_SPATIAL": "bool",
    "WAYLAND_DEBUG": "bool",
    "MESA_SHADER_CACHE_DISABLE": "bool",
    "MESA_NO_ERROR": "bool",
    "PROTON_DISABLE_LSTEAMCLIENT": "bool",
    "PROTON_NO_STEAMINPUT": "bool",
}


def _same(*values: str) -> tuple[tuple[str, str], ...]:
    return tuple((value, value) for value in values)


CHOICES = {
    # gamescope --help
    "--backend": _same("auto", "wayland", "sdl", "drm", "headless", "openvr"),
    "--scaler": _same("auto", "integer", "fit", "fill", "stretch"),
    "--filter": _same("linear", "nearest", "fsr", "nis", "pixel", "sgsr"),
    # vkd3d-proton README
    "VKD3D_SWAPCHAIN_PRESENT_MODE": _same("IMMEDIATE", "MAILBOX", "FIFO", "FIFO_RELAXED", "FIFO_LATEST_READY"),
    "VKD3D_DEBUG": _same("none", "err", "info", "fixme", "warn", "trace"),
    "VKD3D_SHADER_DEBUG": _same("none", "err", "info", "fixme", "warn", "trace"),
    # dxvk README
    "DXVK_LOG_LEVEL": _same("none", "error", "warn", "info", "debug"),
    "DXVK_HUD": (("Device and FPS", "1"), ("Everything", "full"), ("FPS", "fps")),
    # wined3d_main.c
    "renderer": _same("gl", "vulkan", "gdi"),
    # Mesa docs/envvars.rst
    "MESA_VK_WSI_PRESENT_MODE": _same("fifo", "relaxed", "mailbox", "immediate"),
    # MangoHud README
    "preset": (("Nothing", "0"), ("Only FPS", "1"), ("Horizontal bar", "2"), ("Extended", "3"), ("Detailed", "4")),
    "fps_limit_method": _same("late", "early"),
    "vsync": (("Adaptive", "0"), ("Off", "1"), ("Mailbox", "2"), ("On", "3")),
    # NVIDIA driver README, chapter 11
    "__GL_YIELD": _same("NOTHING", "USLEEP"),
    "__GL_LOG_MAX_ANISO": (("Off", "0"), ("2x", "1"), ("4x", "2"), ("8x", "3"), ("16x", "4")),
    # SDL_hints.h; Qt and GTK documentation
    "SDL_VIDEODRIVER": _same("wayland", "x11"),
    "SDL_VIDEO_DRIVER": _same("wayland", "x11"),
    "QT_QPA_PLATFORM": _same("wayland", "xcb"),
    "GDK_BACKEND": _same("wayland", "x11"),
}

HELP = {
    "DXVK_FRAME_RATE": "Limits the frame rate. DXVK 3.0 dropped it for the dxvk.maxFrameRate setting; the "
    "dxvk-low-latency fork still reads it.",
    "DXVK_SHADER_CACHE": "DXVK 3.0 and newer: set to 0 to turn off its shader cache.",
    "DXVK_STATE_CACHE": "DXVK up to 2.6: set to 0 to turn off the state cache.",
    "DXVK_HUD": "Shows DXVK's overlay. Takes a comma-separated list, such as devinfo,fps,frametimes.",
    "DXVK_CONFIG_FILE": "Path to a dxvk.conf. The DXVK settings on this page are passed in DXVK_CONFIG instead.",
    "DXVK_LOG_LEVEL": "How much DXVK logs. Lutris also sets this from 'Output debugging info'.",
    "DXVK_FILTER_DEVICE_NAME": "Only use GPUs whose Vulkan device name contains this.",
    "DXVK_FILTER_DEVICE_UUID": "Only use the GPU with this Vulkan device UUID: 32 hexadecimal digits, no dashes.",
    "renderer": "What wined3d draws with. Only used when DXVK is off.",
    "csmt": "Multithreaded command stream; 0 turns it off, 1 turns it on, 3 also serializes commands.",
    "VideoMemorySize": "Video memory to report to the game, in MiB.",
}

_NVIDIA_README = " (NVIDIA driver README)"
# These belong to a tool, whatever component reads them
LAYER_OF = {"ENABLE_VKBASALT": "vkbasalt"}

EXTRA = [
    # vkBasalt README and vkBasalt.json
    _extra("vkbasalt", "env", "ENABLE_VKBASALT", "bool", "Applies effects such as sharpening, antialiasing or ReShade "
           "shaders to Vulkan games, which includes DXVK and VKD3D-Proton. The Home key turns them on and off."),
    _extra("vkbasalt", "env", "VKBASALT_CONFIG_FILE", "file", "The vkBasalt.conf to use for this game, with the "
           "effects and their settings."),
    # MangoHud README
    _extra("mangohud", "env", "MANGOHUD_CONFIGFILE", "file", "The MangoHud.conf to use for this game."),
    _extra("mangohud", "mangohud", "preset", "string", "How much MangoHud shows."),
    # proton-ge-custom README
    _extra("proton", "env", "WINE_FULLSCREEN_FSR_STRENGTH", "string", "Sharpening for 'Enable AMD FidelityFX Super "
           "Resolution', 0 to 5. 0 is the sharpest."),
    _extra("proton", "env", "WINE_FULLSCREEN_FSR_CUSTOM_MODE", "string", "Extra resolution to offer to the game, as "
           "WIDTHxHEIGHT."),
    # dwproton README, in a list instead of a table
    _extra("proton", "env", "PROTON_DXVK_GPLASYNC", "bool", "Use dxvk-gplasync."),
    _extra("proton", "env", "WINE_USE_TAKE_FOCUS", "bool", "Fix for games that drop inputs after alt-tab."),
    _extra("proton", "env", "WINE_DISABLE_DISCONNECT", "bool", "Turn off the disconnecting trick that is on by "
           "default for certain games."),
    _extra("proton", "env", "WINE_ENABLE_DISCONNECT", "bool", "Turn on the disconnecting trick for any game."),
    _extra("proton", "env", "WINE_ENABLE_TIMEOUT_FIX", "bool", "Fix for Genshin Impact and Zenless Zone Zero not "
           "starting because of connection problems."),
    # vkd3d-proton README; it reads these through a macro
    _extra("vkd3d", "env", "VKD3D_DEBUG", "string", "How much VKD3D-Proton logs."),
    _extra("vkd3d", "env", "VKD3D_SHADER_DEBUG", "string", "How much the shader compilers log."),
    _extra("vkd3d", "env", "VKD3D_VULKAN_DEVICE", "string", "Use the Vulkan device with this number, from 0."),
    # /usr/share/doc/nvidia/html/openglenvvariables.html and nvpresent.html, driver 620.85.02
    _extra("nvidia", "env", "__GL_THREADED_OPTIMIZATIONS", "bool", "Run the OpenGL driver's CPU work in another "
           "thread. Helps CPU-bound OpenGL games, hurts some others." + _NVIDIA_README),
    _extra("nvidia", "env", "__GL_SYNC_TO_VBLANK", "bool", "Vertical sync for OpenGL." + _NVIDIA_README),
    _extra("nvidia", "env", "__GL_VRR_ALLOWED", "bool", "Set to off to forbid G-SYNC for this game." + _NVIDIA_README),
    _extra("nvidia", "env", "__GL_YIELD", "string", "What the driver does while it waits." + _NVIDIA_README),
    _extra("nvidia", "env", "__GL_LOG_MAX_ANISO", "string", "Anisotropic filtering for OpenGL." + _NVIDIA_README),
    _extra("nvidia", "env", "__GL_FSAA_MODE", "string", "Forced antialiasing; the values are listed by "
           "'nvidia-settings --query=fsaa --verbose'." + _NVIDIA_README),
    _extra("nvidia", "env", "__GL_ALLOW_FXAA_USAGE", "bool", "Set to off to keep global FXAA out of this game."
           + _NVIDIA_README),
    _extra("nvidia", "env", "__GL_SYNC_DISPLAY_DEVICE", "string", "The display to sync to, such as DP-4. Also used "
           "by Vulkan in FIFO modes." + _NVIDIA_README),
    _extra("nvidia", "env", "__GL_SHADER_DISK_CACHE_SIZE", "string", "Shader cache limit in bytes. Lutris gives each "
           "game its own cache." + _NVIDIA_README),
    _extra("nvidia", "env", "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP", "bool", "Don't delete old cached shaders."),
    _extra("nvidia", "env", "__GL_SHOW_GRAPHICS_OSD", "bool", "Show which graphics API is presenting."),
    _extra("nvidia", "env", "__GL_SHARPEN_ENABLE", "bool", "Image sharpening."),
    _extra("nvidia", "env", "__GL_SHARPEN_VALUE", "string", "Image sharpening strength."),
    _extra("nvidia", "env", "__GL_SHARPEN_IGNORE_FILM_GRAIN", "string", "How much film grain sharpening ignores."),
    _extra("nvidia", "env", "NVPRESENT_ENABLE_SMOOTH_MOTION", "bool", "NVIDIA Smooth Motion frame generation. "
           "Needs an RTX 40 series GPU or newer; Vulkan only, which includes DXVK and VKD3D-Proton." + _NVIDIA_README),
    _extra("nvidia", "env", "NVPRESENT_QUEUE_FAMILY", "bool", "Smooth Motion: present from the graphics queue. Works "
           "around overlay problems at some cost in performance." + _NVIDIA_README),
    # MangoHud README. Only what changes how the game runs; the overlay's look belongs in MangoHud.conf
    _extra("mangohud", "mangohud", "fps_limit", "string", "Frame rate limit. Several, such as 141+60, can be "
           "switched between with the hotkey."),
    _extra("mangohud", "mangohud", "fps_limit_method", "string", "Early is smoother, late has less latency."),
    _extra("mangohud", "mangohud", "vsync", "string", "Vertical sync for Vulkan."),
    _extra("mangohud", "mangohud", "gl_vsync", "string", "Vertical sync for OpenGL: 0 is off, n syncs to refresh "
           "rate divided by n, -1 is adaptive."),
    _extra("mangohud", "mangohud", "af", "string", "Anisotropic filtering, 0 to 16."),
    _extra("mangohud", "mangohud", "picmip", "string", "Mip-map LoD bias, -16 to 16; negative is sharper."),
    _extra("mangohud", "mangohud", "no_display", "flag", "Hide the overlay, keeping the limiter and logging."),
    # SDL_hints.h: SDL 2 reads SDL_VIDEODRIVER, SDL 3 reads SDL_VIDEO_DRIVER
    _extra("toolkit", "env", "SDL_VIDEODRIVER", "string", "Wayland or X11 for games using SDL 2."),
    _extra("toolkit", "env", "SDL_VIDEO_DRIVER", "string", "Wayland or X11 for games using SDL 3."),
    _extra("toolkit", "env", "QT_QPA_PLATFORM", "string", "Wayland or X11 for Qt programs, such as most emulators."),
    _extra("toolkit", "env", "GDK_BACKEND", "string", "Wayland or X11 for GTK programs."),
    _extra("toolkit", "env", "WAYLAND_DEBUG", "string", "Set to 1 to log all Wayland messages."),
    # Vulkan-Loader documentation
    _extra("vulkan", "env", "VK_LOADER_DEBUG", "string", "Vulkan loader logging: error, warn, info, layer, all."),
    _extra("vulkan", "env", "VK_LOADER_LAYERS_DISABLE", "string", "Vulkan layers to turn off, such as ~implicit~."),
    _extra("vulkan", "env", "VK_LOADER_LAYERS_ENABLE", "string", "Vulkan layers to turn on, by name."),
    _extra("vulkan", "env", "VK_INSTANCE_LAYERS", "string", "Older way to turn on Vulkan layers."),
    # VK_hdr_layer README; proton-cachyos README for the driver version
    _extra("vulkan", "env", "ENABLE_HDR_WSI", "bool", "Turns on VK_hdr_layer. Only for Mesa before 25.1 or NVIDIA "
           "drivers before 595; never together with gamescope."),
]  # fmt: skip
