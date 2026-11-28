# -*- coding: utf-8 -*-
"""平台采集器包"""
from platforms.base import BaseScraper
from platforms.ctrip import CtripScraper

__all__ = ["BaseScraper", "CtripScraper"]
