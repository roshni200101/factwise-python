import json

from errors import ValidationError


def parse(request, required=()):
    """JSON string ko dict mein badlo aur check karo ki zaroori keys hain."""
    try:
        data = json.loads(request) if isinstance(request, (str, bytes)) else None
    except ValueError:
        raise ValidationError("request is not valid JSON")
    if not isinstance(data, dict):
        raise ValidationError("request must be a JSON object")
    for key in required:
        if key not in data:
            raise ValidationError(f"'{key}' is required")
    return data


def text(value, field, max_len, allow_empty=False):
    """String check karo: type, khaali na ho, aur max length."""
    if not isinstance(value, str):
        raise ValidationError(f"'{field}' must be a string")
    value = value.strip()
    if not value and not allow_empty:
        raise ValidationError(f"'{field}' cannot be empty")
    if len(value) > max_len:
        raise ValidationError(f"'{field}' can be max {max_len} characters")
    return value


def id_list(value, field, max_items):
    """IDs ki list check karo: khaali na ho, max items, sab strings, duplicates hatao."""
    if not isinstance(value, list) or not value:
        raise ValidationError(f"'{field}' must be a non-empty list")
    if len(value) > max_items:
        raise ValidationError(f"'{field}' can have max {max_items} entries")
    if not all(isinstance(v, str) and v for v in value):
        raise ValidationError(f"'{field}' must contain only id strings")
    return list(dict.fromkeys(value))