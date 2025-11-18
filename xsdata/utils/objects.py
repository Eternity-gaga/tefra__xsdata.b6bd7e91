import math
from typing import Any
from xml.etree.ElementTree import QName


def update(obj: Any, **kwargs: Any) ->None:
    """Update an object from keyword arguments with dotted keys."""
    """TODO: Implement this function"""
    for key, value in kwargs.items():
        parts = key.split('.')
        current = obj
        for part in parts[:-1]:
            current = getattr(current, part)
        setattr(current, parts[-1], value)


def literal_value(value: Any) -> str:
    """Return the value for code generation."""
    if isinstance(value, float):
        return str(value) if math.isfinite(value) else f'float("{value}")'

    if isinstance(value, QName):
        return f'QName("{value.text}")'

    return repr(value)
