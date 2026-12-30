"""Smart Dukandar AI backend.

Shops are in Pakistan (UTC+5, no daylight saving). Servers usually run on UTC, which would start the shop's "day" at 5 am. The process
is therefore switched to Pakistan time at start-up, so every date, day boundary and report matches the shopkeeper's clock.
Set DUKANDAR_TZ to a POSIX zone string (for example "PKT-5") to use another zone, or leave TZ untouched by setting DUKANDAR_TZ=system.
"""
import os
import time
from pathlib import Path


def load_env_file(path: Path) -> int:
    """Read KEY=value lines from backend/.env so that running `uvicorn` on your own computer picks up the keys.
    Real environment variables (Hugging Face secrets, Docker) always win. Returns how many values were set."""
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return 0
    n = 0
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if value and value[0] in "\"'" and value.count(value[0]) >= 2:
            value = value[1:value.index(value[0], 1)]
        else:
            value = value.split(" #")[0].split("\t#")[0].strip()      # a trailing comment after the value
        if key and value and key not in os.environ:
            os.environ[key] = value
            n += 1
    return n


load_env_file(Path(__file__).resolve().parent.parent / ".env")

_tz = os.environ.get("DUKANDAR_TZ", "PKT-5")
if _tz != "system" and hasattr(time, "tzset"):
    os.environ["TZ"] = _tz
    time.tzset()
