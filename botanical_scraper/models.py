# -*- coding: utf-8 -*-
"""五字段数据模型与 CSV 工具。"""
import csv
import os
import re
import shutil
import tempfile
from datetime import date
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List

from config import CSV_FIELDS


@dataclass
class Comment:
    content: str
    publish_date: str
    platform: str
    spot_name: str
    url: str

    def to_row(self) -> dict:
        return asdict(self)


def normalize_date(value) -> str:
    match = re.search(r"(?<!\d)(20\d{2})[-/.年]\s*(\d{1,2})[-/.月]\s*(\d{1,2})(?!\d)", str(value or ""))
    if not match:
        return ""
    try:
        return date(*(int(part) for part in match.groups())).isoformat()
    except ValueError:
        return ""


def read_csv(filepath: str) -> List[Comment]:
    path = Path(filepath)
    if not path.exists() or path.stat().st_size == 0:
        return []
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not {"content", "platform", "spot_name"}.issubset(reader.fieldnames or []):
            raise ValueError(f"CSV 缺少必需字段: {path}")
        return [Comment(**{field: row.get(field) or "" for field in CSV_FIELDS}) for row in reader]


def write_csv(comments: List[Comment], filepath: str) -> int:
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size:
        with path.open(newline="", encoding="utf-8-sig") as stream:
            old_fields = next(csv.reader(stream), [])
        if old_fields != CSV_FIELDS:
            backup = path.with_suffix(path.suffix + ".legacy.bak")
            if backup.exists():
                raise FileExistsError(f"旧格式备份已存在，拒绝覆盖: {backup}")
            shutil.copy2(path, backup)
    fd, temporary = tempfile.mkstemp(dir=path.parent, suffix=".csv.tmp")
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
            writer.writeheader()
            writer.writerows(comment.to_row() for comment in comments)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return len(comments)
