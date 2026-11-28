# -*- coding: utf-8 -*-
"""本机浏览器公开评论采集。"""
import os
import random
import re
import time
from pathlib import Path
from typing import List
from urllib import robotparser
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

from config import DELAY_MIN, DELAY_MAX, PLATFORM_SELECTORS, PLATFORMS, SPOT_ALIASES, SPOT_NAME
from models import Comment, normalize_date


def browser_options(browser: str) -> dict:
    if browser == "chromium":
        return {}
    channels = ("chrome", "msedge") if browser == "auto" else (browser,)
    if os.name != "nt":
        return {"channel": channels[0]}
    locations = {
        "chrome": Path("Google/Chrome/Application/chrome.exe"),
        "msedge": Path("Microsoft/Edge/Application/msedge.exe"),
    }
    for channel in channels:
        for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            root = os.environ.get(variable)
            if root and (path := Path(root) / locations[channel]).is_file():
                return {"executable_path": str(path)}
    raise RuntimeError("未找到指定的本机浏览器；请安装 Chrome / Edge，或显式使用 --browser chromium")


class BaseScraper:
    platform: str = ""
    start_url: str = ""
    search_results: bool = False

    def __init__(self, browser="auto", url=None, existing=None, on_batch=None, city="", spot_id="", spot_name=None,
                 headless=False):
        self.browser = browser
        self.headless = headless
        self.url = url or self.start_url
        self.city = city
        self.spot_id = spot_id
        self.spot_name = spot_name if spot_name is not None else (None if city else SPOT_NAME)
        self.existing = {(c.platform, c.spot_name, c.content) for c in (existing or [])}
        self.on_batch = on_batch
        self.comments: List[Comment] = []
        self.limited = False
        self.limited_reason = ""
        self.status = "pending"
        self.reason = ""

    def _sleep(self):
        minimum = getattr(self, "minimum_delay", DELAY_MIN)
        time.sleep(random.uniform(minimum, max(minimum, DELAY_MAX)))

    def _mark_limited(self, reason: str):
        self.limited = True
        self.limited_reason = reason
        self.status = "limited"
        self.reason = reason

    def _validate_url(self, url):
        parsed = urlparse(url)
        host = parsed.hostname or ""
        domains = PLATFORMS[self.platform]["domains"]
        if (parsed.scheme != "https" or parsed.username or parsed.password
                or not any(host == domain or host.endswith("." + domain) for domain in domains)):
            raise ValueError("目标必须是该平台的 HTTPS 页面，不允许其他域名或网址内凭据")

    def _check_blocked(self, page):
        if self.limited:
            return True
        title = page.title()
        if re.search(r"验证|安全检查|访问受限|登录|captcha|access denied", title, re.I):
            self._mark_limited("页面要求登录或安全验证，已停止，不绕过")
            return True
        if re.search(r"captcha|/verify|/login|/passport", page.url, re.I):
            self._mark_limited("页面跳转至登录或验证，已停止，不绕过")
            return True
        for frame in page.locator("iframe[src*='captcha'], iframe[src*='verify']").all():
            if frame.is_visible():
                self._mark_limited("页面显示验证码，已停止，不绕过")
                return True
        for phrase in ("请完成安全验证", "拖动滑块", "访问过于频繁", "访问频繁", "请先登录", "登录后查看", "账号验证"):
            if any(node.is_visible() for node in page.get_by_text(phrase, exact=False).all()):
                self._mark_limited("页面要求登录、验证或限制访问，已停止")
                return True
        return False

    def _spot_confirmed(self, page):
        if self.city:
            headings = page.locator("h1").all()
            names = [node.inner_text().strip() for node in headings if node.is_visible()]
            name = next((text for text in names if "植物园" in text and len(text) <= 80), "")
            if not name or self.city not in (name + page.title()):
                return False
            if self.spot_name and self.spot_name != name:
                return False
            self.spot_name = name
            return True
        aliases = SPOT_ALIASES if self.spot_name == SPOT_NAME else (self.spot_name,)
        nodes = page.locator("h1, h2, .poi-name, .poi-title, .detail-name, .scenic-name, .shop-name")
        for node in nodes.all():
            if node.is_visible() and any(name and name in node.inner_text() for name in aliases):
                return True
        return any(name and name in page.title() for name in aliases)

    def _open_reviews(self, page):
        if not self._spot_confirmed(page) and self.search_results:
            for name in SPOT_ALIASES:
                matches = page.get_by_text(name, exact=True)
                for target in matches.all():
                    if target.is_visible():
                        from playwright.sync_api import TimeoutError as PlaywrightTimeout
                        try:
                            with page.expect_popup(timeout=2000) as popup:
                                target.click(timeout=3000)
                            return popup.value
                        except PlaywrightTimeout:
                            return page
        return page

    def _extract_comments(self, page) -> List[Comment]:
        settings = PLATFORM_SELECTORS[self.platform]
        bodies = page.locator(settings["comment_body"])
        comments = []
        seen = set()
        for body in bodies.all():
            if not body.is_visible():
                continue
            container = self._comment_container(body, settings["comment_card"])
            if not self._expand_comment(container, page):
                continue
            content = body.inner_text().strip()
            if not content or content in seen or self._has_font_encryption(content):
                continue
            seen.add(content)
            comments.append(Comment(
                content=content, publish_date=self._extract_date(container),
                platform=self.platform, spot_name=self.spot_name or "",
                url=self._extract_url(container, page.url),
            ))
        return comments

    def _comment_container(self, body, selector):
        container = body
        for _ in range(6):
            if container.evaluate("(element, selector) => element.matches(selector)", selector):
                return container
            parent = container.locator("..")
            if not parent.count():
                break
            if parent.locator(PLATFORM_SELECTORS[self.platform]["comment_body"]).count() > 1:
                break
            if parent.evaluate("element => ['BODY', 'HTML'].includes(element.tagName)"):
                break
            container = parent
        return container

    def _expand_comment(self, container, page):
        selector = "button, a, [role='button'], [class*='expand'], [class*='unfold']"
        for control in container.locator(selector).all():
            if (control.is_visible()
                    and re.fullmatch(r"(?:展开全文|查看全文|显示全部|展开|全文|更多)\s*[>›»]?", control.inner_text().strip())):
                if not control.is_enabled():
                    return False
                href = control.get_attribute("href")
                if href and not href.startswith(("#", "javascript:")):
                    return False
                control.click(timeout=3000)
                self._sleep()
                if self._check_blocked(page):
                    return False
                for remaining in container.locator(selector).all():
                    if remaining.is_visible() and re.fullmatch(
                            r"(?:展开全文|查看全文|显示全部|展开|全文|更多)\s*[>›»]?", remaining.inner_text().strip()):
                        return False
                return True
        return True

    def _extract_date(self, container):
        for node in container.locator(PLATFORM_SELECTORS[self.platform]["publish_date"]).all():
            value = node.get_attribute("datetime") or node.inner_text()
            if parsed := normalize_date(value):
                return parsed
        return ""

    def _extract_url(self, container, fallback):
        for node in container.locator(PLATFORM_SELECTORS[self.platform]["review_link"]).all():
            href = node.get_attribute("href")
            if not href or href.startswith(("javascript:", "#")):
                continue
            candidate = urljoin(fallback, href)
            try:
                self._validate_url(candidate)
            except ValueError:
                continue
            return candidate
        return fallback

    @staticmethod
    def _has_font_encryption(text):
        return any("\ue000" <= char <= "\uf8ff" or char in "□■▯▢" for char in text)

    def _advance(self, page):
        for text in ("加载更多", "更多点评", "下一页"):
            for node in page.get_by_text(text, exact=True).all():
                if node.is_visible() and node.is_enabled() and node.get_attribute("aria-disabled") != "true":
                    node.click(timeout=3000)
                    return
        selector = PLATFORM_SELECTORS[self.platform]["comment_body"]
        page.evaluate("""selector => {
            const body = [...document.querySelectorAll(selector)].find(el => el.getClientRects().length);
            let panel = body && body.parentElement;
            while (panel && panel !== document.body) {
                const style = getComputedStyle(panel);
                if (/(auto|scroll)/.test(style.overflowY) && panel.scrollHeight > panel.clientHeight) {
                    panel.scrollBy(0, Math.max(panel.clientHeight * 0.8, 400));
                    return;
                }
                panel = panel.parentElement;
            }
            window.scrollBy(0, Math.max(window.innerHeight * 0.8, 600));
        }""", selector)

    def _collect(self, page, max_count):
        observed = set()
        stale_rounds = 0
        for _ in range(max_count // 5 + 30):
            if self._check_blocked(page):
                return
            extracted = self._extract_comments(page)
            if self.limited:
                return
            contents = {c.content for c in extracted}
            progress = contents - observed
            observed.update(contents)
            batch = []
            for comment in extracted:
                key = (comment.platform, comment.spot_name, comment.content)
                if key not in self.existing:
                    self.existing.add(key)
                    self.comments.append(comment)
                    batch.append(comment)
                    if len(self.comments) >= max_count:
                        break
            if batch and self.on_batch:
                self.on_batch(batch)
            if len(self.comments) >= max_count:
                self.status = "max_reached"
                self.reason = "达到本次采集上限"
                return
            stale_rounds = 0 if progress else stale_rounds + 1
            if stale_rounds >= 3:
                self.status = "no_more_visible" if observed else "no_content"
                self.reason = ("连续三轮未出现新正文，不代表已获取全部评论" if observed else
                               "未定位到公开评论正文；请确认目标详情页及 config.py 正文选择器")
                return
            self._advance(page)
            self._sleep()
            page.wait_for_timeout(1000)
        self.status = "round_limit"
        self.reason = "达到加载轮数上限，未确认所有评论已加载"

    def _robots_allowed(self):
        parsed = urlparse(self.url)
        robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
        parser = robotparser.RobotFileParser(robots_url)
        try:
            with urlopen(Request(robots_url, headers={"User-Agent": "BotanicalResearch/1.0"}), timeout=15) as response:
                parser.parse(response.read(1024 * 1024).decode("utf-8", errors="replace").splitlines())
        except OSError:
            self.status = "robots_unavailable"
            self.reason = "无法读取 robots.txt，停止自动采集；请确认平台规则"
            return False
        if not parser.can_fetch("BotanicalResearch", self.url):
            self.status = "robots_denied"
            self.reason = "robots.txt 不允许采集此页面，已停止"
            return False
        self.robot_rules = parser
        delay = max(parser.crawl_delay("BotanicalResearch") or 0, parser.crawl_delay("*") or 0)
        self.minimum_delay = max(DELAY_MIN, delay)
        return True

    def _observe_response(self, response):
        pass

    def scrape(self, max_count: int = 2000) -> List[Comment]:
        if max_count <= 0:
            raise ValueError("采集上限必须大于 0")
        if not self.url:
            self.status = "missing_url"
            self.reason = "请通过 --platform 和 --url 提供已核实的景区详情页地址"
            return []
        self._validate_url(self.url)
        if not self._robots_allowed():
            return []
        from playwright.sync_api import sync_playwright
        from playwright.sync_api import Error as PlaywrightError

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=self.headless, **browser_options(self.browser))
            try:
                context = browser.new_context(locale="zh-CN", viewport={"width": 1280, "height": 800})
                page = context.new_page()

                def observe_response(response):
                    host = urlparse(response.url).hostname or ""
                    domains = PLATFORMS[self.platform]["domains"]
                    if (response.status in (403, 429, 430)
                            and any(host == domain or host.endswith("." + domain) for domain in domains)):
                        self._mark_limited(f"HTTP {response.status}，已停止")

                context.on("response", observe_response)
                page.on("response", self._observe_response)
                page.goto(self.url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(3000)
                if self._check_blocked(page):
                    return self.comments
                page = self._open_reviews(page)
                page.wait_for_load_state("domcontentloaded")
                page.wait_for_timeout(1500)
                if self._check_blocked(page):
                    return self.comments
                self._validate_url(page.url)
                if not self.robot_rules.can_fetch("BotanicalResearch", page.url):
                    self.status = "robots_denied"
                    self.reason = "robots.txt 不允许采集跳转后的页面，已停止"
                    return self.comments
                if not self._spot_confirmed(page):
                    self.status = "wrong_spot"
                    self.reason = "详情页植物园名称或城市未匹配，已停止"
                    return self.comments
                for text in PLATFORM_SELECTORS[self.platform]["comment_tab"]:
                    targets = page.get_by_text(text, exact=True)
                    visible = next((node for node in targets.all() if node.is_visible()), None)
                    if visible is not None:
                        visible.click(timeout=3000)
                        page.wait_for_timeout(1500)
                        break
                self._collect(page, max_count)
            except PlaywrightError:
                if not self.limited:
                    self.status = "error"
                    self.reason = "浏览器页面加载或操作失败，请检查网络和页面结构"
            finally:
                browser.close()
        return self.comments
