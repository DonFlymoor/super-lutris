"""How flags are shown: a short title instead of the variable's name, and a group by purpose."""

import re
from gettext import gettext as _

from lutris.util.flags.catalog import Flag

IN_USE = _("Set for this game")
UNDOCUMENTED = _("Undocumented")

# In the order they are shown. The first pattern that fits a name decides; GROUP_OF goes before them.
GROUPS: list[tuple[str, str]] = [
    (_("HDR and display"), r"HDR|hdr-|--backend|--display-index|--prefer-output|--sdr-gamut|"
        r"MONITOR|DISPLAY_DEVICE"),
    (_("Upscaling and frame generation"), r"DLSS|DLAA|DLSSG|FSR|FFX|XESS|MLFG|OPTISCALER|STREAMLINE|NGX|NVPRESENT|"
        r"--scaler|--filter|--max-scale|INTEGER_SCALING"),
    (_("Frame rate, sync and latency"), r"FRAME_?RATE|framerate|FrameRate|FrameLatency|presentInterval|LATENCY|"
        r"latency|LowLatency|"
        r"VKREFLEX|Reflex|vsync|VBLANK|VRR|adaptive-sync|syncInterval|tearFree|immediate-flips|PRESENT_MODE|"
        r"fps_limit|refresh|SWAPCHAIN|framePace|YIELD"),
    (_("Performance"), r"THREADED|NTSYNC|TOPOLOGY|--rt$|csmt|no_upload_hvv|rebar|single_queue|numCompilerThreads|"
        r"relaxed|WOW64|PERFTEST|SUBMIT_THREAD|NO_ERROR|force_static_cbv|cachedDynamic|GPLASYNC|UnifiedImage"),
    (_("Image quality"), r"ANISO|aniso|FSAA|FXAA|SHARPEN|[Ll]od|LOD|[Mm]saa|MSAA|^af$|picmip|SampleRate|TEX_|VRS|"
        r"reshade|dither"),
    (_("Shader cache"), r"SHADER_CACHE|STATE_CACHE|DISK_CACHE|shader_cache|PSO_|pipeline_library"),
    (_("Ray tracing"), r"dxr|DXR|rtas|RAYTRACING"),
    (_("Window, mouse and keyboard"), r"DECORATION|KWIN|WAYLANDDRV|VIDEODRIVER|VIDEO_DRIVER|QPA_PLATFORM|GDK_BACKEND|"
        r"FOCUS|XIM|cursor|--grab|mouse|expose-wayland|fullscreen|OPWR|XALIA|orientation|deferSurface|EXCLUSIVE"),
    (_("Controllers"), r"SDL$|HIDRAW|STEAMINPUT|STEAM_INPUT|DUAL|SONY|GAMEPAD|WINEBTH|VIDPID"),
    (_("Sound and video"), r"PIPEWIRE|ALSA|AUDIO|PULSE|MEDIA|GST_|VIDEO_CONVERT|DEMUX|DXGI_DEVICE_MANAGER"),
    (_("What the game sees of the GPU"), r"HIDE|hide|SPOOF|custom(Device|Vendor)|GPU_ARCH|DRIVER_VERSION|NVAPI|nvapi|"
        r"NVIDIA_|ZLUDA|AGS|DEVICE|[mM]axFeatureLevel|FEATURE_LEVEL|SHADER_MODEL|MemorySize|maxDeviceMemory|"
        r"maxSharedMemory|VideoPci|MaxShaderModel|MaxVersionGL|VERSION_OVERRIDE|EXTENSION|^1[12]_\d$"),
    (_("Overlays"), r"HUD|INDICATOR|OSD|no_display|VKBASALT|WineLogo"),
    (_("Logs and troubleshooting"), r"LOG|DEBUG|[Dd]ebug|DUMP|dump|TRACE|breadcrumbs|QA_|qa_checks|CRASH|CAPTURE|"
        r"PROFILE|profile|vk_debug|fault|VALIDATE|SHADER_(READ|OVERRIDE)|skip_\w+_workarounds|--disable-|--force-comp"),
    (_("Fixes for certain games"), r"WINE_|PROTON_|LARGE_ADDRESS|HEAP"),
    (_("Direct3D 8 and 9"), r"^d3d[89]\."),
    (_("Direct3D 10 and 11"), r"^(d3d1[01]|dxgi)\."),
    (_("Vulkan layers"), r"^VK_|LAYER"),
]  # fmt: skip
OTHER = _("Other")
ORDER = [IN_USE, *(name for name, _pattern in GROUPS), OTHER, UNDOCUMENTED]
_FIXES, _LOGS, _WINDOW, _OVERLAYS = (
    _("Fixes for certain games"),
    _("Logs and troubleshooting"),
    _("Window, mouse and keyboard"),
    _("Overlays"),
)
GROUP_OF = {
    "PROTON_LOG": _LOGS,
    "PROTON_LOG_DIR": _LOGS,
    "DXVK_NVAPI_LOG_LEVEL": _LOGS,
    "DXVK_NVAPI_LOG_PATH": _LOGS,
    "DXVK_NVAPI_VKREFLEX_LAYER_LOG_LEVEL": _LOGS,
    "WAYLAND_DEBUG": _LOGS,
    "PROTON_ENABLE_WAYLAND": _("HDR and display"),
    "PROTON_DLSS_INDICATOR": _OVERLAYS,
    "PROTON_FSR4_INDICATOR": _OVERLAYS,
    "WAYLANDDRV_PRIMARY_MONITOR": _("HDR and display"),
    "PROTON_NO_STEAMINPUT": _("Controllers"),
    "HOST_LC_ALL": _FIXES,
    "VK_INSTANCE_LAYERS": _("Vulkan layers"),
}

TITLES = {
    # HDR and display
    "DXVK_HDR": _("HDR in DirectX games"),
    "DXVK_NO_HDR": _("Never use HDR"),
    "PROTON_FORCE_HDR": _("Report HDR even if the desktop doesn't"),
    "PROTON_ENABLE_HDR": _("Enable HDR"),
    "PROTON_ENABLE_WAYLAND": _("Use Wayland instead of X11"),
    "ENABLE_HDR_WSI": _("HDR layer for older drivers"),
    "dxgi.enableHDR": _("Let the game turn on HDR"),
    "--hdr-sdr-content-nits": _("Brightness of SDR content (nits)"),
    "--hdr-itm-enabled": _("Turn SDR into HDR"),
    "--hdr-itm-sdr-nits": _("SDR to HDR: input brightness (nits)"),
    "--hdr-itm-target-nits": _("SDR to HDR: target brightness (nits)"),
    "--sdr-gamut-wideness": _("SDR colour range (0 to 1)"),
    "--backend": _("Gamescope's way of drawing"),
    "--display-index": _("Display number"),
    "--prefer-output": _("Preferred outputs"),
    "WAYLANDDRV_PRIMARY_MONITOR": _("Main monitor for the game"),
    "__GL_SYNC_DISPLAY_DEVICE": _("Display to sync to"),
    # Upscaling and frame generation
    "PROTON_DLSS_UPGRADE": _("Use a newer DLSS"),
    "PROTON_FSR4_UPGRADE": _("Upgrade FSR 3.1 to FSR 4"),
    "PROTON_FSR4_MODEL": _("FSR 4 model"),
    "PROTON_XESS_UPGRADE": _("Use a newer XeSS"),
    "PROTON_FFX3_UPGRADE": _("Use a newer FSR 3"),
    "PROTON_FFX4_UPGRADE": _("Use a newer FSR 4"),
    "PROTON_MLFG_UPGRADE": _("FSR 4 machine learning frame generation"),
    "PROTON_USE_OPTISCALER": _("OptiScaler (swap DLSS, FSR and XeSS)"),
    "PROTON_STREAMLINE_UPGRADE": _("Use a newer NVIDIA Streamline"),
    "PROTON_ENABLE_NGX_UPDATER": _("Let the NVIDIA driver update DLSS"),
    "DXVK_NVAPI_DRS_NGX_DLSS_SR_OVERRIDE": _("DLSS upscaling: use the driver's version"),
    "DXVK_NVAPI_DRS_NGX_DLSS_SR_OVERRIDE_RENDER_PRESET_SELECTION": _("DLSS upscaling: preset"),
    "DXVK_NVAPI_DRS_NGX_DLSS_SR_MODE": _("DLSS upscaling: quality mode"),
    "DXVK_NVAPI_DRS_NGX_DLSS_SR_OVERRIDE_SCALING_RATIO": _("DLSS upscaling: resolution scale (%)"),
    "DXVK_NVAPI_DRS_NGX_DLSS_RR_OVERRIDE": _("DLSS ray reconstruction: use the driver's version"),
    "DXVK_NVAPI_DRS_NGX_DLSS_RR_OVERRIDE_RENDER_PRESET_SELECTION": _("DLSS ray reconstruction: preset"),
    "DXVK_NVAPI_DRS_NGX_DLSS_RR_MODE": _("DLSS ray reconstruction: quality mode"),
    "DXVK_NVAPI_DRS_NGX_DLSS_RR_OVERRIDE_SCALING_RATIO": _("DLSS ray reconstruction: resolution scale (%)"),
    "DXVK_NVAPI_DRS_NGX_DLSS_FG_OVERRIDE": _("DLSS frame generation: use the driver's version"),
    "DXVK_NVAPI_DRS_NGX_DLSS_FG_OVERRIDE_RENDER_PRESET_SELECTION": _("DLSS frame generation: preset"),
    "DXVK_NVAPI_DRS_NGX_DLSSG_MODE": _("DLSS frame generation: mode"),
    "DXVK_NVAPI_DRS_NGX_DLSSG_MULTI_FRAME_COUNT": _("DLSS frame generation: generated frames"),
    "DXVK_NVAPI_DRS_NGX_DLSSG_DYNAMIC_MULTI_FRAME_COUNT_MAX": _("DLSS frame generation: most generated frames"),
    "DXVK_NVAPI_DRS_NGX_DLSSG_DYNAMIC_TARGET_FRAME_RATE": _("DLSS frame generation: target frame rate"),
    "DXVK_NVAPI_DRS_NGX_DLAA_OVERRIDE": _("Force DLAA"),
    "DXVK_NVAPI_DRS_SL_DLSS_OVERRIDE": _("Streamline DLSS: use the driver's version"),
    "NVPRESENT_ENABLE_SMOOTH_MOTION": _("NVIDIA Smooth Motion"),
    "NVPRESENT_QUEUE_FAMILY": _("Smooth Motion: fix for overlays"),
    "WINE_FULLSCREEN_FSR_STRENGTH": _("FSR sharpening (0 is sharpest)"),
    "WINE_FULLSCREEN_FSR_CUSTOM_MODE": _("FSR: extra resolution for the game"),
    "WINE_FULLSCREEN_INTEGER_SCALING": _("Sharp pixels when upscaling"),
    "--scaler": _("How to fit the picture"),
    "--filter": _("Upscaling filter"),
    "--max-scale": _("Largest scale factor"),
    # Frame rate, sync and latency
    "PROTON_DXVK_LOWLATENCY": _("Low latency DXVK (DirectX 8 to 11)"),
    "PROTON_VKD3D_LOWLATENCY": _("Low latency VKD3D (DirectX 12)"),
    "DXVK_NVAPI_VKREFLEX": _("NVIDIA Reflex in Vulkan games"),
    "DXVK_NVAPI_FAKE_VKREFLEX": _("Pretend to have Vulkan Reflex"),
    "LOW_LATENCY_LAYER": _("Low latency layer for Vulkan"),
    "DXVK_FRAME_RATE": _("Frame rate limit (DirectX 8 to 11)"),
    "dxvk.maxFrameRate": _("Frame rate limit (DirectX 8 to 11)"),
    "dxgi.maxFrameRate": _("Frame rate limit (DirectX 10 and 11)"),
    "d3d9.maxFrameRate": _("Frame rate limit (DirectX 8 and 9)"),
    "VKD3D_FRAME_RATE": _("Frame rate limit (DirectX 12)"),
    "fps_limit": _("Frame rate limit"),
    "fps_limit_method": _("Frame rate limit: smooth or fast"),
    "vsync": _("Vertical sync (Vulkan)"),
    "gl_vsync": _("Vertical sync (OpenGL)"),
    "--framerate-limit": _("Frame rate limit as part of the refresh rate"),
    "--adaptive-sync": _("Variable refresh rate"),
    "--immediate-flips": _("Allow tearing"),
    "--nested-unfocused-refresh": _("Frame rate in the background"),
    "dxvk.tearFree": _("Tear-free picture"),
    "dxgi.maxFrameLatency": _("Queued frames (DirectX 10 and 11)"),
    "d3d9.maxFrameLatency": _("Queued frames (DirectX 9)"),
    "dxgi.syncInterval": _("Vertical sync (DirectX 10 and 11)"),
    "d3d9.presentInterval": _("Vertical sync (DirectX 9)"),
    "VKD3D_SWAPCHAIN_PRESENT_MODE": _("Vertical sync mode (DirectX 12)"),
    "VKD3D_SWAPCHAIN_LATENCY_FRAMES": _("Queued frames (DirectX 12)"),
    "MESA_VK_WSI_PRESENT_MODE": _("Vertical sync mode (Vulkan)"),
    "__GL_SYNC_TO_VBLANK": _("Vertical sync (OpenGL)"),
    "__GL_VRR_ALLOWED": _("Allow G-SYNC (OpenGL)"),
    "__GL_YIELD": _("How the driver waits"),
    # Performance
    "PROTON_NO_NTSYNC": _("Turn off NTSync"),
    "PROTON_USE_WOW64": _("New way to run 32-bit games"),
    "PROTON_CPU_TOPOLOGY": _("CPU cores the game sees"),
    "PROTON_DXVK_GPLASYNC": _("Compile shaders in the background"),
    "__GL_THREADED_OPTIMIZATIONS": _("Multithreaded OpenGL driver"),
    "--rt": _("Realtime priority for gamescope"),
    "no_upload_hvv": _("Save VRAM by not using resizable BAR"),
    "single_queue": _("No asynchronous compute"),
    "force_static_cbv": _("Unsafe speed hack for NVIDIA"),
    "RADV_PERFTEST": _("Experimental AMD features"),
    "csmt": _("Multithreaded drawing"),
    # Image quality
    "__GL_LOG_MAX_ANISO": _("Anisotropic filtering (OpenGL)"),
    "__GL_FSAA_MODE": _("Forced antialiasing (OpenGL)"),
    "__GL_ALLOW_FXAA_USAGE": _("Allow FXAA (OpenGL)"),
    "__GL_SHARPEN_ENABLE": _("Sharpen the image"),
    "__GL_SHARPEN_VALUE": _("Sharpening strength"),
    "__GL_SHARPEN_IGNORE_FILM_GRAIN": _("Sharpening: ignore film grain"),
    "af": _("Anisotropic filtering"),
    "picmip": _("Texture sharpness"),
    "RADV_TEX_ANISO": _("Anisotropic filtering"),
    "d3d11.samplerAnisotropy": _("Anisotropic filtering (DirectX 11)"),
    "d3d9.samplerAnisotropy": _("Anisotropic filtering (DirectX 9)"),
    "d3d11.samplerLodBias": _("Texture sharpness (DirectX 11)"),
    "d3d9.samplerLodBias": _("Texture sharpness (DirectX 9)"),
    "d3d11.disableMsaa": _("Turn off MSAA (DirectX 11)"),
    "--reshade-effect": _("ReShade effect"),
    "--reshade-technique-idx": _("ReShade technique number"),
    # Shader cache
    "PROTON_LOCAL_SHADER_CACHE": _("Shader cache per game"),
    "DXVK_SHADER_CACHE": _("DXVK's shader cache"),
    "DXVK_SHADER_CACHE_PATH": _("Folder of DXVK's shader cache"),
    "DXVK_STATE_CACHE": _("DXVK's state cache"),
    "DXVK_STATE_CACHE_PATH": _("Folder of DXVK's state cache"),
    "VKD3D_SHADER_CACHE_PATH": _("Folder of VKD3D's shader cache"),
    "__GL_SHADER_DISK_CACHE_SIZE": _("Size of NVIDIA's shader cache (bytes)"),
    "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP": _("Keep old shaders"),
    "MESA_SHADER_CACHE_MAX_SIZE": _("Size of Mesa's shader cache"),
    "MESA_SHADER_CACHE_DISABLE": _("Turn off Mesa's shader cache"),
    # Ray tracing
    "nodxr": _("Turn off ray tracing"),
    "dxr": _("Ray tracing even where it is unsafe"),
    "dxr12": _("Experimental DXR 1.2"),
    # Window, mouse and keyboard
    "PROTON_NO_WM_DECORATION": _("No title bar from the desktop"),
    "WINE_USE_KWIN_HACKS": _("Workarounds for older KDE"),
    "WINE_USE_TAKE_FOCUS": _("Fix lost input after Alt+Tab"),
    "WAYLANDDRV_RAWINPUT": _("Raw mouse input (0 is off, or a speed)"),
    "WINE_DISABLE_VULKAN_OPWR": _("Fix for black or flickering windows"),
    "PROTON_NO_XIM": _("Pass every key to the game"),
    "PROTON_USE_XALIA": _("Control launchers with a gamepad"),
    "--expose-wayland": _("Let Wayland programs into gamescope"),
    "--grab": _("Send all keys to the game"),
    "--mouse-sensitivity": _("Mouse speed"),
    "--hide-cursor-delay": _("Hide the cursor after (ms)"),
    "--cursor": _("Cursor image"),
    "--cursor-scale-height": _("Scale the cursor from this height"),
    "--force-windows-fullscreen": _("Force windows to fill gamescope"),
    "SDL_VIDEODRIVER": _("Wayland or X11 (SDL 2)"),
    "SDL_VIDEO_DRIVER": _("Wayland or X11 (SDL 3)"),
    "QT_QPA_PLATFORM": _("Wayland or X11 (Qt)"),
    "GDK_BACKEND": _("Wayland or X11 (GTK)"),
    # Controllers
    "PROTON_PREFER_SDL": _("Controllers through SDL"),
    "PROTON_DISABLE_HIDRAW": _("No direct access to controllers"),
    "PROTON_NO_STEAMINPUT": _("Turn off Steam Input"),
    "PROTON_ENABLE_WINEBTH": _("Bluetooth LE devices"),
    # Sound and video
    "PROTON_USE_PIPEWIRE": _("PipeWire sound"),
    "WINE_AUDIO_DRIVER": _("Sound drivers, in order"),
    "WINEALSA_CHANNELS": _("Number of sound channels (ALSA)"),
    "WINEALSA_SPATIAL": _("Spatial sound (ALSA)"),
    "PROTON_GST_VIDEO_ORIENTATION": _("Rotate videos"),
    "WINE_DO_NOT_CREATE_DXGI_DEVICE_MANAGER": _("Fix for videos that don't play"),
    # What the game sees of the GPU
    "PROTON_HIDE_NVIDIA_GPU": _("Show the NVIDIA GPU as AMD"),
    "PROTON_HIDE_INTEL_GPU": _("Hide the Intel GPU"),
    "PROTON_HIDE_VANGOGH_GPU": _("Hide the Steam Deck's GPU"),
    "PROTON_HIDE_APU": _("Hide the integrated AMD GPU"),
    "PROTON_DISABLE_NVAPI": _("Turn off NVAPI (DLSS and Reflex)"),
    "PROTON_FORCE_NVAPI": _("Force NVAPI on"),
    "PROTON_NVIDIA_LIBS": _("PhysX, CUDA and OptiX"),
    "PROTON_NVIDIA_LIBS_NO_32BIT": _("PhysX and CUDA: only for 64-bit games"),
    "PROTON_NVIDIA_NVCUDA": _("CUDA only"),
    "PROTON_NVIDIA_NVENC": _("NVENC video encoding only"),
    "PROTON_NVIDIA_NVML": _("NVML only"),
    "PROTON_NVIDIA_NVOPTIX": _("OptiX only"),
    "DXVK_NVAPI_GPU_ARCH": _("NVIDIA generation to report"),
    "DXVK_NVAPI_DRIVER_VERSION": _("NVIDIA driver version to report"),
    "DXVK_NVAPI_ALLOW_OTHER_DRIVERS": _("NVAPI on GPUs from others"),
    "DXVK_FILTER_DEVICE_NAME": _("Use the GPU with this name (DirectX 8 to 11)"),
    "VKD3D_FILTER_DEVICE_NAME": _("Use the GPU with this name (DirectX 12)"),
    "VKD3D_VULKAN_DEVICE": _("GPU number (DirectX 12)"),
    "VKD3D_FEATURE_LEVEL": _("Feature level to report (DirectX 12)"),
    "d3d11.maxFeatureLevel": _("Feature level to report (DirectX 11)"),
    "dxgi.maxDeviceMemory": _("VRAM to report (MiB)"),
    "VideoMemorySize": _("VRAM to report (MiB)"),
    # Overlays
    "PROTON_DLSS_INDICATOR": _("Show which DLSS is used"),
    "PROTON_FSR4_INDICATOR": _("Show when FSR 4 is used"),
    "DXVK_HUD": _("DXVK overlay"),
    "ENABLE_VKBASALT": _("Enable vkBasalt"),
    "VKBASALT_CONFIG_FILE": _("Settings file"),
    "MANGOHUD_CONFIGFILE": _("Settings file"),
    "preset": _("What to show"),
    "__GL_SHOW_GRAPHICS_OSD": _("Show the graphics API"),
    "no_display": _("Hide MangoHud's overlay"),
    # Logs and troubleshooting
    "PROTON_LOG": _("Write a Proton log"),
    "PROTON_LOG_DIR": _("Folder for Proton logs"),
    "PROTON_CRASH_REPORT_DIR": _("Folder for crash reports"),
    "VKD3D_DEBUG": _("Log level (DirectX 12)"),
    "VKD3D_SHADER_DEBUG": _("Shader compiler log level (DirectX 12)"),
    "VKD3D_LOG_FILE": _("Log file (DirectX 12)"),
    "DXVK_LOG_PATH": _("Folder for DXVK logs"),
    "DXVK_NVAPI_LOG_LEVEL": _("Log level (NVAPI)"),
    "DXVK_NVAPI_LOG_PATH": _("Folder for NVAPI logs"),
    "VK_LOADER_DEBUG": _("Vulkan loader log"),
    "WAYLAND_DEBUG": _("Log Wayland messages"),
    "dxvk.hud": _("DXVK overlay (setting)"),
    "dxvk.numCompilerThreads": _("Threads for compiling shaders"),
    "dxvk.enableNvLowLatency2": _("NVIDIA low latency mode"),
    "dxvk.maxMemoryBudget": _("Most VRAM to use (MiB)"),
    "dxvk.zeroMappedMemory": _("Clear memory before use (DXVK)"),
    "dxgi.enableUe4Workarounds": _("Workarounds for Unreal Engine 4"),
    "dxgi.forceRefreshRate": _("Refresh rate to report (DirectX 10 and 11)"),
    "d3d9.forceRefreshRate": _("Refresh rate to report (DirectX 9)"),
    "d3d9.forceAspectRatio": _("Only offer resolutions of this shape"),
    "d3d9.dpiAware": _("Ignore the desktop's scaling (DirectX 9)"),
    "d3d9.supportX4R4G4B4": _("Support the X4R4G4B4 format"),
    "d3d9.supportDFFormats": _("Support the DF depth formats"),
    "d3d9.floatEmulation": _("Exact old float behaviour (DirectX 9)"),
    "d3d9.textureMemory": _("Memory for textures (MiB, DirectX 9)"),
    "d3d9.maxAvailableMemory": _("VRAM to report (MiB, DirectX 9)"),
    "d3d9.shaderModel": _("Shader model to report (DirectX 9)"),
    "--keep-alive": _("Keep gamescope open after the game"),
    "--steam": _("Steam integration in gamescope"),
    # Fixes for certain games
    "WINE_ENABLE_TIMEOUT_FIX": _("Fix for Genshin and ZZZ not connecting"),
    "WINE_ENABLE_DISCONNECT": _("Disconnect trick at the start"),
    "WINE_DISABLE_DISCONNECT": _("No disconnect trick at the start"),
    "WINE_BLOCK_HOSTS": _("Block connections to these servers"),
    "PROTON_FORCE_LARGE_ADDRESS_AWARE": _("More memory for 32-bit games"),
    "PROTON_HEAP_DELAY_FREE": _("Fix for crashes from freed memory"),
    "PROTON_HEAP_ZERO_MEMORY": _("Clear memory before use"),
    "PROTON_OLD_GL_STRING": _("Fix for old OpenGL games that crash"),
    "PROTON_NO_D3D10": _("Turn off DirectX 10"),
    "PROTON_NO_D3D11": _("Turn off DirectX 11"),
    "PROTON_DXVK_D3D8": _("DXVK for DirectX 8"),
    "PROTON_DXVK_SAREK": _("DXVK for GPUs without Vulkan 1.3"),
    "PROTON_D7VK_DDRAW": _("D7VK for DirectX 7 and older"),
    "PROTON_SET_GAME_DRIVE": _("Steam library as drive S:"),
    "HOST_LC_ALL": _("Language of the game"),
    "renderer": _("What wined3d draws with"),
    "VK_LOADER_LAYERS_DISABLE": _("Turn off Vulkan layers"),
    "VK_LOADER_LAYERS_ENABLE": _("Turn on Vulkan layers"),
}

_PREFIX = re.compile(
    r"^(--|DXVK_NVAPI_DRS_NGX_|DXVK_NVAPI_|DXVK_|VKD3D_|PROTON_|WINE_|MESA_VK_|MESA_|GALLIUM_|__GL_|"
    r"(dxvk|dxgi|d3d\d+)\.)"
)
_ACRONYMS = {
    word.lower(): word
    for word in "AGS API BLP CBV CPU D3D DLL DXGI DXR FSR GL GLSL GPU HDR HUD ID IDs LOD MSAA NVAPI PSO QA SDR SPIRV "
    "SRV UAV UAVs USB VA VK VR VRAM VRS WSI WoW64 XWM".split()
}


def humanize(name: str) -> str:
    """'d3d11.maxTessFactor' to 'Max tess factor'"""
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z][a-z])|(?<=[a-z])(?=[A-Z])", " ", _PREFIX.sub("", name))
    words = [word if word in _ACRONYMS.values() else word.lower() for word in re.split(r"[\s_-]+", text) if word]
    words = [_ACRONYMS.get(word, word) for word in words]
    return " ".join([words[0][:1].upper() + words[0][1:], *words[1:]]) if words else name


def _first_sentence(text: str) -> str:
    sentence = re.split(r"(?<=[a-z0-9)])\.(\s|$)|\n\n|;", " ".join(text.split()))[0].strip(" .")
    return sentence[:1].upper() + sentence[1:]


def get_title(flag: Flag, help_text: str) -> str:
    """What a flag does, in a few words"""
    if flag.name in TITLES:
        return TITLES[flag.name]
    sentence = _first_sentence(help_text)
    if 0 < len(sentence) <= 45 and flag.name not in sentence:
        return sentence
    return humanize(flag.name)


def get_group(flag: Flag, help_text: str) -> str:
    if flag.name in GROUP_OF:
        return GROUP_OF[flag.name]
    if not help_text and flag.name not in TITLES:
        return UNDOCUMENTED
    for group, pattern in GROUPS:
        if re.search(pattern, flag.name):
            return group
    return OTHER
