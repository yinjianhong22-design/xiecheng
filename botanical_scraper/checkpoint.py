# -*- coding: utf-8 -*-
"""保存运行状态与当日已采集条数，不推测浏览器分页位置。"""
import json
import os
import tempfile
from pathlib import Path

from config import CHECKPOINT_FILE


def load_checkpoint(filepath=None) -> dict:
    path = Path(filepath or CHECKPOINT_FILE)
    if path.exists():
        with path.open(encoding="utf-8") as stream:
            return json.load(stream)
    return {}


def save_checkpoint(data: dict, filepath=None):
    path = Path(filepath or CHECKPOINT_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, suffix=".json.tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
