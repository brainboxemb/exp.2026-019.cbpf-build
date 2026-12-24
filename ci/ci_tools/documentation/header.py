"""
---
kind: implementation
component: context
purpose: Load and validate the canonical documentation header API. Reject unknown fields, duplicate YAML keys and invalid field types; callers validate referenced targets in their own repository context.
context:
  architecture: ci/docs/architecture/publication.md
  requirements: ci/docs/requirements/context.yml
---
"""

from functools import lru_cache
from importlib.resources import files


@lru_cache(maxsize=1)
def _api() -> dict:
    import yaml

    return yaml.safe_load(files(__package__).joinpath("header-api.yml").read_text(encoding="utf-8"))


def parse_header(text: str, *, profile: str = "python", required: bool = False) -> dict:
    """Parse metadata without importing the documented source.

    Implements context-06.

    Args:
        text: Module docstring or Markdown text containing front matter.
        profile: Header profile defined by the canonical API.
        required: Enforce the full authored-file contract, including layout.

    Returns:
        Validated field mapping, or an empty mapping for headerless external source.

    Raises:
        ValueError: A present header has invalid syntax, fields, values or layout,
            or a required header is missing.
    """
    import yaml

    from ..execution.yaml_loader import UniqueLoader

    api = _api()
    rules = api["profiles"][profile]
    fields = api["fields"]
    lines = text.strip().splitlines() if rules["layout"] == "header_only" else text.splitlines()
    markers = [i for i, line in enumerate(lines) if line == "---"]
    if not markers and not required:
        return {}
    if len(markers) < 2:
        raise ValueError("Missing documentation header delimiters")
    if required and (
        markers[0] != 0 or (rules["layout"] == "header_only" and markers != [0, len(lines) - 1])
    ):
        raise ValueError("Invalid documentation header layout")
    raw = "\n".join(lines[markers[0] + 1 : markers[1]])
    try:
        data = yaml.load(raw, Loader=UniqueLoader)
    except yaml.YAMLError as exc:
        raise ValueError("Invalid documentation header YAML") from exc
    if not isinstance(data, dict):
        raise ValueError("Invalid documentation header")
    allowed = set(rules["allowed_fields"])
    if set(data) - allowed:
        raise ValueError("Unknown documentation header field: " + str(sorted(set(data) - allowed)))
    mandatory = set(
        rules["required"] if required else rules.get("external_required", rules["required"])
    )
    if mandatory - set(data):
        raise ValueError(
            "Missing documentation header field: " + str(sorted(mandatory - set(data)))
        )
    for key, value in data.items():
        field_type = fields[key]["type"]
        string = isinstance(value, str) and bool(value.strip())
        sequence = isinstance(value, list) and all(
            isinstance(item, str) and item.strip() for item in value
        )
        mapping = isinstance(value, dict) and all(
            name.strip() and isinstance(item, str) and item.strip() for name, item in value.items()
        )
        valid = {
            "string": string,
            "list": sequence,
            "string_or_list": string or (sequence and bool(value)),
            "mapping": mapping and bool(value),
        }[field_type]
        if not valid:
            raise ValueError("Invalid documentation header field: " + key)
        if "allowed_values" in fields[key] and value not in fields[key]["allowed_values"]:
            raise ValueError("Invalid documentation header value: " + key)
    if "kind" in data and "allowed_kinds" in rules and data["kind"] not in rules["allowed_kinds"]:
        raise ValueError("Invalid documentation header kind")
    return data


def module_purpose(doc: str) -> str:
    """Return the sole YAML purpose, without exposing metadata in CLI help."""
    return parse_header(doc, required=True)["purpose"]
