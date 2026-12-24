"""Handle the game, runner and global system configurations."""

import os
import time
from collections.abc import Iterable
from shutil import copyfile
from typing import Any, TypeAlias

from lutris import settings, sysoptions
from lutris.runners import InvalidRunnerError, import_runner
from lutris.util import extended_config, launch_string, super_config
from lutris.util.flags.values import split_env
from lutris.util.game_tools import split_prefix
from lutris.util.log import logger
from lutris.util.system import path_exists
from lutris.util.yaml import read_yaml_from_file, write_yaml_to_file

GameConfigDict: TypeAlias = dict[str, Any]
LaunchConfigDict: TypeAlias = dict[str, Any]
RunnerConfigDict: TypeAlias = dict[str, Any]
SystemConfigDict: TypeAlias = dict[str, Any]


def make_game_config_id(game_slug: str) -> str:
    """Return an unique config id to avoid clashes between multiple games"""
    return "{}-{}".format(game_slug, int(time.time()))


def write_game_config(game_slug: str, config: dict[str, Any]) -> str:
    """Writes a game config to disk"""
    configpath = make_game_config_id(game_slug)
    logger.debug("Writing game config to %s", configpath)
    config_filename = os.path.join(settings.CONFIG_DIR, "games/%s.yml" % configpath)
    write_yaml_to_file(config, config_filename)
    return configpath


def duplicate_game_config(game_slug: str, source_config_id: str) -> str:
    """Copies an existing configuration file, giving it a new id that this
    function returns."""
    new_config_id = make_game_config_id(game_slug)
    src_path = os.path.join(settings.CONFIG_DIR, "games/%s.yml" % source_config_id)
    dest_path = os.path.join(settings.CONFIG_DIR, "games/%s.yml" % new_config_id)
    copyfile(src_path, dest_path)
    super_config.duplicate(src_path, dest_path)
    extended_config.duplicate(source_config_id, new_config_id)
    return new_config_id


def rename_config(old_config_id: str, new_slug: str) -> str | None:
    old_slug, timestamp = old_config_id.rsplit("-", 1)
    if old_slug == new_slug:
        return None
    new_config_id = f"{new_slug}-{timestamp}"
    src_path = f"{settings.GAME_CONFIG_DIR}/{old_config_id}.yml"
    dest_path = f"{settings.GAME_CONFIG_DIR}/{new_config_id}.yml"
    if os.path.exists(src_path):
        os.rename(src_path, dest_path)
    super_config.rename(src_path, dest_path)
    extended_config.rename(old_config_id, new_config_id)
    return new_config_id


def find_option(options: Iterable[dict[str, Any]], option_name: str) -> dict[str, Any] | None:
    """Retrieve an option dict from a list of options, like a runner's 'game_options' or
    'runner_options'; returns None if the option is not in the list."""
    for option in options:
        if option["option"] == option_name:
            return option
    return None


def is_option_visible(options: Iterable[dict[str, Any]], option_name: str, config: "LutrisConfig") -> bool:
    """True if an option is visible to the user in the configuration dialogs. An option the
    user can't even see must not do anything, so this gates applying such settings; an option
    that merely carries a 'warning' is still visible, and still applies.

    Options missing from 'options' count as visible, as do options with no 'visible' entry."""
    option = find_option(options, option_name)
    visible = option.get("visible", True) if option else True
    if callable(visible):
        visible = visible(option_name, config)
    return bool(visible)


class LutrisConfig:
    """Class where all the configuration handling happens.

    Description
    ===========
    Lutris' configuration uses a cascading mechanism where
    each higher, more specific level overrides the lower ones

    The levels are (highest to lowest): `game`, `runner` and `system`.
    Each level has its own set of options (config section), available to and
    overridden by upper levels:
    ```
     level | Config sections
    -------|----------------------
      game | system, runner, game
    runner | system, runner
    system | system
    ```
    Example: if requesting runner options at game level, their returned value
    will be from the game level config if it's set at this level; if not it
    will be the value from runner level if available; and if not, the default
    value set in the runner's module, or None.

    The config levels are stored in separate YAML format text files.

    Usage
    =====
    The config level will be auto set depending on what you pass to __init__:
    - For game level, pass game_config_id and optionally runner_slug (better perfs)
    - For runner level, pass runner_slug
    - For system level, pass nothing
    If need be, you can pass the level manually.

    To read, use the config sections dicts: game_config, runner_config and
    system_config.

    To write, modify the relevant `raw_*_config` section dict, then run
    `save()`.

    """

    def __init__(
        self,
        runner_slug: str | None = None,
        game_config_id: str | None = None,
        level: str | None = None,
        options_supported: set[str] | None = None,
    ):
        self.game_config_id: str = game_config_id
        if runner_slug:
            self.runner_slug: str | None = str(runner_slug)
        else:
            self.runner_slug: str | None = runner_slug

        self.options_supported = options_supported
        # Cascaded config sections (for reading)
        self.game_config = {}
        self.runner_config = {}
        self.system_config = {}

        # Raw (non-cascaded) sections (for writing)
        self.raw_game_config = {}
        self.raw_runner_config = {}
        self.raw_system_config = {}

        self.raw_config = {}

        # Set config level
        self.level = level
        if not level:
            if game_config_id:
                self.level = "game"
            elif runner_slug:
                self.level = "runner"
            else:
                self.level = "system"
        self.initialize_config()

    def __repr__(self) -> str:
        return "LutrisConfig(level=%s, game_config_id=%s, runner=%s)" % (
            self.level,
            self.game_config_id,
            self.runner_slug,
        )

    @property
    def system_config_path(self) -> str:
        return os.path.join(settings.CONFIG_DIR, "system.yml")

    @property
    def runner_config_path(self) -> str | None:
        if not self.runner_slug:
            return None
        return os.path.join(settings.RUNNERS_CONFIG_DIR, "%s.yml" % self.runner_slug)

    @property
    def game_config_path(self) -> str | None:
        if not self.game_config_id:
            return None
        return os.path.join(settings.CONFIG_DIR, "games/%s.yml" % self.game_config_id)

    def initialize_config(self) -> None:
        """Init and load config files"""
        self.game_level: dict[str, Any] = {"system": {}, self.runner_slug: {}, "game": {}}
        self.runner_level: dict[str, Any] = {"system": {}, self.runner_slug: {}}
        self.system_level = {"system": {}}
        self.extended: dict[str, Any] = {}  # what Lutris has no option for, from a file of its own
        # For each level, the fork's settings taken out of Lutris' own fields, and the field: see super_config
        self.from_stock: dict[str, dict[str, str]] = {"system": {}, "runner": {}, "game": {}}
        self.stock_values: dict[str, dict[str, Any]] = {"system": {}, "runner": {}, "game": {}}
        if self.game_config_path:
            self.game_level.update(read_yaml_from_file(self.game_config_path))
            super_config.merge(self.game_level, super_config.load(self.game_config_path))
            self.extended = extended_config.load(self.game_config_id)
        if self.runner_config_path:
            self.runner_level.update(read_yaml_from_file(self.runner_config_path))
            super_config.merge(self.runner_level, super_config.load(self.runner_config_path))
        self.system_level.update(read_yaml_from_file(self.system_config_path))
        super_config.merge(self.system_level, super_config.load(self.system_config_path))
        for name, level in (("system", self.system_level), ("runner", self.runner_level), ("game", self.game_level)):
            self._use_own_options(level.get("system"), name)

        self.update_cascaded_config()
        self.update_raw_config()

    def _use_own_options(self, system_config: dict[str, Any] | None, level: str) -> bool:
        """'Environment variables' and 'Command prefix' are for what has no option of its own. Move the rest to
        its option, so that each has one place and levels override each other. Returns whether there was any.
        Saving puts them back, so that Lutris itself keeps them."""
        if not system_config:
            return False
        options, env = split_env(system_config.get("env") or {}, self.runner_slug, self.level != "game")
        tools, prefix = split_prefix(launch_string.split(system_config.get("prefix_command") or ""))
        self.mark_from_stock(options, super_config.ENV, level)
        self.mark_from_stock(tools, super_config.PREFIX, level)
        for key in tools:
            if key in super_config.STOCK_TOOLS:
                self.stock_values[level].setdefault(key, system_config.get(key, super_config.MISSING))
        if options:
            system_config["env"] = env
            if not env:
                del system_config["env"]
        if tools:
            system_config["prefix_command"] = " ".join(prefix)  # even if empty, as it overrides other levels
        system_config.update({**options, **tools})
        return bool(options or tools)

    def mark_from_stock(self, keys: Iterable[str], field: str, level: str | None = None) -> None:
        """Remember that these settings came out of one of Lutris' own fields, to go back there on saving"""
        origins = self.from_stock[level or self.level]
        stock_tools = super_config.STOCK_TOOLS if field == super_config.PREFIX else {}
        origins.update({key: field for key in keys if super_config.is_own_key("system", key) or key in stock_tools})

    def use_own_options(self) -> bool:
        """Do that for what was typed since the configuration was loaded"""
        changed = self._use_own_options(self.raw_system_config, self.level)
        if changed:
            self.update_cascaded_config()
        return changed

    def update_cascaded_config(self) -> None:
        if self.system_level.get("system") is None:
            self.system_level["system"] = {}
        self.system_config.clear()
        self.system_config.update(self.get_defaults("system"))
        self.system_config.update(self.system_level.get("system", {}))

        if self.level in ["runner", "game"] and self.runner_slug:
            if self.runner_level.get(self.runner_slug) is None:
                self.runner_level[self.runner_slug] = {}
            if self.runner_level.get("system") is None:
                self.runner_level["system"] = {}
            self.runner_config.clear()
            self.runner_config.update(self.get_defaults("runner"))
            self.runner_config.update(self.runner_level.get(self.runner_slug, {}))
            self.merge_to_system_config(self.runner_level.get("system"))

        if self.level == "game" and self.runner_slug:
            if self.game_level.get("game") is None:
                self.game_level["game"] = {}
            if self.game_level.get(self.runner_slug) is None:
                self.game_level[self.runner_slug] = {}
            if self.game_level.get("system") is None:
                self.game_level["system"] = {}
            self.game_config.clear()
            self.game_config.update(self.get_defaults("game"))
            self.game_config.update(self.game_level.get("game", {}))
            self.runner_config.update(self.game_level.get(self.runner_slug, {}))
            self.merge_to_system_config(self.game_level.get("system"))

    def merge_to_system_config(self, config: dict[str, Any] | None) -> None:
        """Merge a configuration to the system configuration"""
        if config:
            existing_env = None
            if self.system_config.get("env") and "env" in config:
                # Copy this; it belongs to the config level we cascaded it from, and
                # merging the next level's variables into it would alter that level.
                existing_env = dict(self.system_config["env"])
            self.system_config.update(config)
            if existing_env:
                existing_env.update(config["env"])
                self.system_config["env"] = existing_env

        # Don't save env items where the key is empty; this would crash when used.
        if "env" in self.system_config:
            self.system_config["env"] = {k: v for k, v in self.system_config["env"].items() if k}

    def update_raw_config(self) -> None:
        # Select the right level of config
        if self.level == "game":
            raw_config = self.game_level
        elif self.level == "runner":
            raw_config = self.runner_level
        else:
            raw_config = self.system_level

        # Load config sections
        self.raw_system_config = raw_config["system"]
        if self.level in ["runner", "game"] and self.runner_slug is not None:
            self.raw_runner_config = raw_config[self.runner_slug]
        if self.level == "game":
            self.raw_game_config = raw_config["game"]

        self.raw_config = raw_config

    def remove(self) -> None:
        """Delete the configuration file from disk."""
        if self.game_config_id:
            extended_config.remove(self.game_config_id)
        if self.game_config_path:
            super_config.remove(self.game_config_path)
        if not self.game_config_path or not path_exists(self.game_config_path):
            logger.debug("No config file at %s", self.game_config_path)
            return
        os.remove(self.game_config_path)
        logger.debug("Removed config %s", self.game_config_path)

    def save(self) -> None:
        """Save configuration file according to its type"""

        if self.options_supported is not None:
            raise RuntimeError("LutrisConfig instances that are restricted to only some options can't be saved.")

        self.use_own_options()
        if self.level == "system":
            config = self.system_level
            config_path: str = self.system_config_path
        elif self.level == "runner" and self.runner_config_path:
            config = self.runner_level
            config_path = self.runner_config_path
        elif self.level == "game" and self.game_config_path:
            config = self.game_level
            config_path = self.game_config_path
        else:
            raise ValueError("Invalid config level '%s'" % self.level)
        config, own = super_config.split(config, self.from_stock[self.level], self.stock_values[self.level])
        # Remove keys with no values from config before saving
        config = {key: value for key, value in config.items() if value}
        logger.debug("Saving %s config to %s", self, config_path)
        write_yaml_to_file(config, config_path)
        super_config.save(config_path, own)
        if self.level == "game" and self.game_config_id:
            extended_config.save(self.game_config_id, self.extended)
        self.initialize_config()

    def get_defaults(self, options_type: str) -> dict[str, Any]:
        """Return a dict of options' default value."""
        options_dict = self.options_as_dict(options_type)
        defaults = {}
        for option, params in options_dict.items():
            if "default" in params:
                default = params["default"]
                if callable(default):
                    if self.options_supported is None or option in self.options_supported:
                        try:
                            default = default()
                        except Exception as ex:
                            logger.exception("Unable to generate a default for '%s': %s", option, ex)
                            continue
                    else:
                        # Do not evaluate options we aren't supposed to use, in case
                        # this is expensive or unsafe.
                        default = None
                defaults[option] = default
        return defaults

    def options_as_dict(self, options_type: str) -> dict[str, Any]:
        """Convert the option list to a dict with option name as keys"""
        if options_type == "system":
            options: list[dict[str, Any]] = (
                sysoptions.with_runner_overrides(self.runner_slug) if self.runner_slug else sysoptions.system_options
            )
        else:
            if not self.runner_slug:
                return {}
            attribute_name = options_type + "_options"

            try:
                runner = import_runner(self.runner_slug)
            except InvalidRunnerError:
                options = {}
            else:
                if not getattr(runner, attribute_name):
                    runner = runner()

                options: list[dict[str, Any]] = getattr(runner, attribute_name)
        return dict((opt["option"], opt) for opt in options)
