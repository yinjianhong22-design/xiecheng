# -*- coding: utf-8 -*-
"""按平台、地点、正文去重。"""
from typing import Set, List
from models import Comment


class DedupSet:
    def __init__(self):
        self._seen: Set[tuple] = set()

    def _key(self, comment: Comment) -> tuple:
        return comment.platform, comment.spot_name, comment.content

    def is_duplicate(self, comment: Comment) -> bool:
        return self._key(comment) in self._seen

    def add(self, comment: Comment) -> bool:
        """返回 True 表示是新评论，False 表示重复"""
        key = self._key(comment)
        if key in self._seen:
            return False
        self._seen.add(key)
        return True

    def filter_new(self, comments: List[Comment]) -> List[Comment]:
        """过滤出新评论"""
        return [c for c in comments if self.add(c)]

    @property
    def count(self) -> int:
        return len(self._seen)
