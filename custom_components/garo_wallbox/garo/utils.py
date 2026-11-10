import logging

_LOGGER = logging.getLogger(__name__)

def read_enum(json, key, type, default_value):
    if key not in json:
        return default_value
    try:
        return type(json[key])
    except (ValueError, TypeError) as es:
        _LOGGER.warning("Error reading property '%s' with value '%s'", key, json[key], exc_info=es)
    return default_value

def read_value(json, key, default_value):    
    return json[key] if key in json else default_value


def read_bool(json, key, default_value=False):
    value = json.get(key, default_value)
    if value is None or isinstance(value, bool):
        return value
    if value in ("true", "TRUE", 1):
        return True
    if value in ("false", "FALSE", 0):
        return False
    raise ValueError(f"Invalid boolean value for {key}")