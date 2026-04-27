from __future__ import annotations

import csv
import re
from datetime import datetime
from pathlib import Path
from typing import Iterable, List

LOG_PATH = Path("data/logs/collection_log.csv")


def ensure_dirs() -> None:
    for p in [
        Path("data/raw"),
        Path("data/processed"),
        Path("data/html_cache"),
        Path("reports"),
        Path("data/logs"),
    ]:
        p.mkdir(parents=True, exist_ok=True)


def log_event(step: str, level: str, message: str) -> None:
    ensure_dirs()
    now = datetime.utcnow().isoformat(timespec="seconds") + "Z"
    print(f"[collection_log] {now} [{step}] [{level}] {message}")
    write_header = not LOG_PATH.exists()
    with LOG_PATH.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if write_header:
            w.writerow(["ts_utc", "step", "level", "message"])
        w.writerow([now, step, level, message])


def split_multi_label(text: str) -> List[str]:
    if not text or text == "unknown":
        return []
    return [x.strip() for x in text.split("|") if x.strip()]


def uniq_join(values: Iterable[str]) -> str:
    seen = []
    for v in values:
        if v and v not in seen:
            seen.append(v)
    return "|".join(seen) if seen else "unknown"


def normalize_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()
