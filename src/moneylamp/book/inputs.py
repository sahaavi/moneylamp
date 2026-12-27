from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator

# The database adds up a whole entry for each of its lines, so thousands would keep it busy.
MOST_LINES = 50


def _is_readable(value: Any) -> bool:
    if isinstance(value, dict):
        return all(_is_readable(part) for pair in value.items() for part in pair)
    if isinstance(value, list):
        return all(map(_is_readable, value))
    return not isinstance(value, str) or "\x00" not in value


class Input(BaseModel):
    """Unknown fields are refused, so a misspelled field is never ignored."""

    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_max_length=500, coerce_numbers_to_str=True
    )

    @field_validator("*")
    @classmethod
    def readable(cls, value):
        if not _is_readable(value):
            raise ValueError("This text has a character that cannot be saved.")
        return value
