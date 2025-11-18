import math
from typing import Any
from xml.etree.ElementTree import QName


def update(obj: Any, **kwargs: Any) -> None:
    """Update an object from keyword arguments with dotted keys."""

    def attrsetter(obj: Any, attr: str, value: Any) ->None:
        """TODO: Implement this function"""
        parts = attr.split('.')
        for part in parts[:-1]:
            obj = getattr(obj, part)
        setattr(obj, parts[-1], value)

    for key, value in kwargs.items():
        attrsetter(obj, key, value)


def literal_value(value: Any) -> str:
    """Return the value for code generation."""
    if isinstance(value, float):
        return str(value) if math.isfinite(value) else f'float("{value}")'

    if isinstance(value, QName):
        return f'QName("{value.text}")'

    return repr(value)
