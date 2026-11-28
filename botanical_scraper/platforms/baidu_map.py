# -*- coding: utf-8 -*-
"""百度地图公开评论采集。"""
from urllib.parse import quote

from config import SPOT_NAME
from platforms.base import BaseScraper


class BaiduMapScraper(BaseScraper):
    platform = "baidu_map"
    start_url = f"https://map.baidu.com/search/{quote(SPOT_NAME)}/@13524000,3650000,12z"
    search_results = True
