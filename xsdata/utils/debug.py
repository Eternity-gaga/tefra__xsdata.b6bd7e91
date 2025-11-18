import json
from pathlib import Path
from typing import Any


def dump(obj: Any) -> None:
    """Write any object into a dump json file.

    For internal troubleshooting purposes only!!!
    """
    with Path.cwd().joinpath("xsdata_dump.json").open("w+") as f:
        json.dump(convert(obj), f, indent=4)


def convert(obj: Any) -> Any:
    """Dump any obj into a readable dictionary."""
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    elif isinstance(obj, (list, tuple, set)):
        return [convert(item) for item in obj]
    elif isinstance(obj, dict):
        return {str(key): convert(value) for key, value in obj.items()}
    elif hasattr(obj, '__dict__'):
        return {str(key): convert(value) for key, value in vars(obj).items()}
    else:
        return str(obj)
