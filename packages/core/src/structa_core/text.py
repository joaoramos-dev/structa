"""Text from outside: drop what a person cannot see, and load YAML that cannot explode."""

from __future__ import annotations

from typing import Any

import yaml


def visible(text: str) -> str:
    """Line breaks become spaces; control, zero-width and direction characters go away."""
    return "".join(c if c.isprintable() else " " if c.isspace() else "" for c in text)


class _NoAliasLoader(yaml.SafeLoader):
    """A few hundred bytes of nested aliases expand to gigabytes. No file here needs them."""

    def compose_node(self, parent: Any, index: Any) -> Any:
        if self.check_event(yaml.AliasEvent):
            raise yaml.YAMLError("aliases are not accepted")
        return super().compose_node(parent, index)


def load_yaml(text: str) -> Any:
    return yaml.load(text, Loader=_NoAliasLoader)  # noqa: S506 - a SafeLoader
