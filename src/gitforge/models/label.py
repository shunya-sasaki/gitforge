"""Data model for repository labels."""

import re
from pathlib import Path

import yaml
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import TypeAdapter
from pydantic import field_validator

from gitforge.utils.alias import to_camel

_COLOR_PATTERN = re.compile(r"[0-9a-fA-F]{6}")


class LabelSpec(BaseModel):
    """Definition of a label to create in a repository."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )

    name: str
    color: str | None = None
    description: str | None = None

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("label name must not be empty")
        return value

    @field_validator("color")
    @classmethod
    def _check_color(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().removeprefix("#")
        if not _COLOR_PATTERN.fullmatch(value):
            raise ValueError(
                f"color must be six hexadecimal digits, got {value!r}"
            )
        return value.lower()

    @classmethod
    def load_file(cls, path: Path) -> list["LabelSpec"]:
        """Load label definitions from a YAML file.

        The file must hold a list of mappings with a ``name`` key and
        optional ``color`` and ``description`` keys.

        Args:
            path (Path): Path to the YAML file.

        Returns:
            list[LabelSpec]: The validated label definitions.

        Raises:
            OSError: If the file cannot be read.
            yaml.YAMLError: If the file is not valid YAML.
            pydantic.ValidationError: If the content does not match the
                expected structure.

        """
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return TypeAdapter(list[LabelSpec]).validate_python(data or [])
