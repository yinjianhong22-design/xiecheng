# -*- coding: utf-8 -*-
"""高德地图公开评论采集。"""
from urllib.parse import urlencode

from config import SPOT_NAME
from platforms.base import BaseScraper


class AmapScraper(BaseScraper):
    platform = "amap"
    start_url = "https://www.amap.com/search?" + urlencode({"query": SPOT_NAME, "city": "350200"})
    search_results = True
