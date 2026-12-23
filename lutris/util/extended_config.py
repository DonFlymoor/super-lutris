"""Per-game data that has no place among Lutris' own options, like lists of suggested launch arguments.

It has a file of its own next to the game configurations, so those stay readable for any other
version of Lutris. Anything Lutris has an option for belongs in the game configuration, not here.
"""

import os
import shutil
from typing import Any

from lutris import settings
from lutris.util.yaml import read_yaml_from_file, write_yaml_to_file


def get_path(game_config_id: str) -> str:
    return os.path.join(settings.CONFIG_DIR, "extended", game_config_id + ".yml")


def load(game_config_id: str) -> dict[str, Any]:
    content = read_yaml_from_file(get_path(game_config_id))
    return content if isinstance(content, dict) else {}


def save(game_config_id: str, content: dict[str, Any]) -> None:
    """Write the file, or remove it when there is nothing left to keep."""
    path = get_path(game_config_id)
    content = {key: value for key, value in content.items() if value}
    if content:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        write_yaml_to_file(content, path)
    else:
        remove(game_config_id)


def remove(game_config_id: str) -> None:
    if os.path.exists(get_path(game_config_id)):
        os.remove(get_path(game_config_id))


def rename(old_config_id: str, new_config_id: str) -> None:
    if os.path.exists(get_path(old_config_id)):
        os.rename(get_path(old_config_id), get_path(new_config_id))


def duplicate(source_config_id: str, new_config_id: str) -> None:
    if os.path.exists(get_path(source_config_id)):
        shutil.copyfile(get_path(source_config_id), get_path(new_config_id))
