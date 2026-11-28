# -*- coding: utf-8 -*-
"""大众点评公开明文评论采集，不解密字体。"""
from urllib.parse import quote

from config import SPOT_NAME
from platforms.base import BaseScraper


class DianpingScraper(BaseScraper):
    platform = "dianping"
    start_url = "https://www.dianping.com/search/keyword/17/0_" + quote(SPOT_NAME)
    search_results = True
