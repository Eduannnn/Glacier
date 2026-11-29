"""Validation shared by the installer, settings service and client."""
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SCHEMA = json.loads(Path(__file__).with_name("settings.schema.json").read_text())
FIELDS = SCHEMA["properties"]


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate field: {key}")
        result[key] = value
    return result


def decode(data):
    return json.loads(data, object_pairs_hook=unique_object)


def validate(settings):
    if not isinstance(settings, dict):
        raise ValueError("Preferences must be a JSON object.")
    version = settings.get("schemaVersion", 0)
    if type(version) is not int or version not in (0, 1):
        raise ValueError("Unsupported preferences schema version.")
    values = dict(settings, schemaVersion=1)
    if version == 0 and "hostName" in values:
        if "hostname" in values:
            raise ValueError("Conflicting hostname fields in old preferences.")
        values["hostname"] = values.pop("hostName")
    for key, value in values.items():
        if key not in FIELDS:
            raise ValueError(f"Unsupported setting: {key}")
        rule = FIELDS[key]
        if "enum" in rule and value not in rule["enum"]:
            raise ValueError(f"Unsupported value for {key}.")
        if rule.get("type") == "boolean" and type(value) is not bool:
            raise ValueError(f"{key} must be true or false.")
        if rule.get("type") == "integer" and (
            type(value) is not int or not rule["minimum"] <= value <= rule["maximum"]
        ):
            raise ValueError(f"{key} must be a whole number from {rule['minimum']} to {rule['maximum']}.")
        if "pattern" in rule and (
            not isinstance(value, str) or not re.fullmatch(rule["pattern"], value)
        ):
            raise ValueError(f"Invalid value for {key}.")
    if "timezone" in values:
        try:
            ZoneInfo(values["timezone"])
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError("Select a valid IANA timezone such as Europe/London.") from None
    return values
