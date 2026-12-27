"""Short tool descriptions for agents, made from the same models that check the input."""

from typing import Any

from pydantic import BaseModel

NOISE = {
    "title",
    "default",
    "additionalProperties",
    "propertyNames",
    "maxLength",
    "minItems",
    "maxItems",
    "minimum",
    "maximum",
}


def input_schema(model: type[BaseModel]) -> dict[str, Any]:
    full = model.model_json_schema(by_alias=True)
    return _short(full, full.get("$defs", {}))


def _short(node: Any, parts: dict) -> Any:
    """Puts the parts in place and leaves out what does not help to fill in a call."""
    if isinstance(node, list):
        return [_short(item, parts) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        extra = {name: value for name, value in node.items() if name != "$ref"}
        return _short(parts[node["$ref"].rpartition("/")[2]] | extra, parts)
    if "anyOf" in node:
        # A name or a number, or nothing: say it is text, because names always work.
        kinds = [option for option in node["anyOf"] if option.get("type") != "null"]
        rest = {name: value for name, value in node.items() if name != "anyOf"}
        return _short(kinds[0] | rest, parts)
    return {
        name: {key: _short(part, parts) for key, part in value.items()}
        if name == "properties"
        else _short(value, parts)
        for name, value in node.items()
        if name not in NOISE and name != "$defs"
    }
