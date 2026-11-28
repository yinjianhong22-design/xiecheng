# -*- coding: utf-8 -*-
"""关键词筛选：全量评论到适老相关评论。"""
import re
from typing import List

from models import Comment, write_csv
from config import AGED_KEYWORDS, AGED_PATTERNS

AGE_REGEX = re.compile("|".join(AGED_PATTERNS))


def filter_aged(comments: List[Comment]) -> List[Comment]:
    return [comment for comment in comments
            if any(keyword in comment.content for keyword in AGED_KEYWORDS)
            or AGE_REGEX.search(comment.content)]


def write_aged_csv(aged: List[Comment], filepath: str) -> int:
    return write_csv(aged, filepath)
