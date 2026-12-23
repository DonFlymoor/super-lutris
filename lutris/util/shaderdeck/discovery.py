"""The part of ShaderDeck's discovery that looks at a game folder; Lutris knows the games itself."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from .models import Game

_BAD_EXE_PARTS = {
    "unins", "uninstall", "crash", "report", "redist", "vc_redist", "setup",
    "benchmark", "launcher", "bootstrap", "helper", "unitycrashhandler",
}

_WINE_SYSTEM_DIRS = (
    "drive_c/windows", "drive_c/program files/windows", "drive_c/program files (x86)/windows",
)


@dataclass(slots=True)
class DirectoryScan:
    """Everything discovery needs from one walk of a game directory."""

    executables: list[Path] = field(default_factory=list)
    unreal: bool = False
    unity: bool = False
    source_engine_dll: bool = False
    source_gameinfo: bool = False
    re_engine: bool = False  # re_chunk_000.pak: every RE Engine game has it (as RHI checks)


def scan_directory(directory: Path, limit: int = 250) -> DirectoryScan:
    """Walk a game directory once, collecting executables and engine markers.

    Older versions walked the tree several times with pathlib globs, which took
    seconds per large game. ``os.walk`` uses ``scandir`` and lets us prune Wine
    system folders before descending into them.
    """
    result = DirectoryScan()
    if not directory.is_dir():
        return result
    root = str(directory)
    prefix_length = len(root.rstrip(os.sep)) + 1
    try:
        for current, folders, files in os.walk(root, onerror=lambda _error: None):
            relative = current[prefix_length:].replace("\\", "/").casefold()
            if relative:
                if relative.startswith(_WINE_SYSTEM_DIRS):
                    folders.clear()
                    continue
            else:
                result.unreal = result.unreal or any(
                    name.casefold() == "engine" and os.path.isdir(os.path.join(current, name, "Binaries"))
                    for name in folders
                )
            lower_relative = "/" + relative
            in_paks = lower_relative.endswith("/content/paks")
            in_unity_data = lower_relative.rsplit("/", 1)[-1].endswith("_data")
            in_bin = lower_relative.endswith("/bin")
            for name in files:
                lower = name.casefold()
                if lower.endswith(".exe"):
                    if len(result.executables) < limit:
                        path = os.path.join(current, name)
                        if not os.path.islink(path):
                            result.executables.append(Path(path))
                elif in_paks and lower.endswith(".pak"):
                    result.unreal = True
                elif lower == "unityplayer.dll" or (in_unity_data and lower == "globalgamemanagers"):
                    result.unity = True
                elif in_bin and lower == "engine.dll":
                    result.source_engine_dll = True
                elif lower == "gameinfo.txt":
                    result.source_gameinfo = True
                elif lower == "re_chunk_000.pak" and relative.count("/") < 1:
                    result.re_engine = True
    except OSError:
        pass
    result.executables.sort(key=lambda path: executable_score(path, directory), reverse=True)
    return result


def engine_from_scan(scan: DirectoryScan) -> str | None:
    if scan.unreal or any("win64-shipping" in path.name.casefold() for path in scan.executables):
        return "Unreal Engine 4/5"
    if scan.re_engine:
        return "RE Engine"
    if scan.unity:
        return "Unity"
    # Source 2 uses engine2.dll/gameinfo.gi and needs a different mod. Keep
    # this fallback deliberately limited to recognizable Source 1 layouts.
    if scan.source_engine_dll and scan.source_gameinfo:
        return "Source Engine 1"
    return None


def find_windows_executables(directory: Path, limit: int = 250) -> list[Path]:
    return scan_directory(directory, limit).executables


def executable_score(path: Path, root: Path) -> tuple[int, int, int]:
    relative = str(path.relative_to(root)).lower() if path.is_relative_to(root) else str(path).lower()
    stem = path.stem.lower()
    score = 0
    if "win64-shipping" in stem:
        score += 100
    if "shipping" in stem:
        score += 35
    if any(part in relative for part in _BAD_EXE_PARTS):
        score -= 100
    if "binaries/win64" in relative.replace("\\", "/"):
        score += 30
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    score += min(size // (5 * 1024 * 1024), 20)
    depth = len(path.relative_to(root).parts) if path.is_relative_to(root) else 99
    return score, -depth, size


def executable_labels(executables: Iterable[Path]) -> list[str]:
    """Return compact dropdown labels without hiding executable filenames."""
    paths = list(executables)
    counts: dict[str, int] = {}
    for path in paths:
        key = path.name.casefold()
        counts[key] = counts.get(key, 0) + 1
    return [
        path.name if counts[path.name.casefold()] == 1
        else f"{path.name} — {path.parent.name}"
        for path in paths
    ]


def _game(
    game_id: str, name: str, store: str, install_dir: Path,
    preferred: Path | None = None, **kwargs: object,
) -> Game:
    scan = scan_directory(install_dir)
    executables = scan.executables
    if preferred is not None:
        # The launcher names the exe it starts (Bottles): put it first, even outside the scan.
        executables = [preferred] + [path for path in executables if path != preferred]
    executable = executables[0] if executables else None
    engine = engine_from_scan(scan)
    return Game(
        id=game_id,
        name=name,
        store=store,
        install_dir=install_dir,
        executable=executable,
        executables=executables,
        engine=engine,
        native_linux=not executables and has_native_linux_executable(install_dir),
        **kwargs,
    )


def has_native_linux_executable(directory: Path) -> bool:
    """Recognize a native game entry point without treating arbitrary assets as executables."""
    try:
        candidates = list(directory.iterdir())
    except OSError:
        return False
    for path in candidates:
        try:
            if path.is_file() and not path.is_symlink() and os.access(path, os.X_OK):
                with path.open("rb") as source:
                    if source.read(4) == b"\x7fELF":
                        return True
        except OSError:
            continue
    return False


def detect_engine(directory: Path, executables: Iterable[Path] = ()) -> str | None:
    if any("win64-shipping" in path.name.casefold() for path in executables):
        return "Unreal Engine 4/5"
    return engine_from_scan(scan_directory(directory, limit=0))
