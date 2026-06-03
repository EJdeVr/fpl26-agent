from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any


def read_json(path: str | Path) -> Any:
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json_atomic(path: str | Path, data: Any, *, sort_keys: bool = True) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=destination.parent,
        text=True,
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, indent=2, sort_keys=sort_keys, allow_nan=False)
            handle.write("\n")
        _replace_with_retry(Path(temp_name), destination)
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise
    return destination


def _replace_with_retry(source: Path, destination: Path) -> None:
    delays_sec = (0.05, 0.1, 0.2, 0.4, 0.8)
    for attempt in range(len(delays_sec) + 1):
        try:
            source.replace(destination)
            return
        except PermissionError:
            if attempt == len(delays_sec):
                raise
            time.sleep(delays_sec[attempt])
