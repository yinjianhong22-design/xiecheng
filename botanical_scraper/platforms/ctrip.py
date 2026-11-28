"""携程评论 JSON 解析与可见页面采集。"""
import re
from urllib.parse import urlparse

from models import Comment, normalize_date
from platforms.base import BaseScraper


class CtripScraper(BaseScraper):
    platform = "ctrip"
    start_url = ""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.response_comments = []
        self.api_error = ""

    @staticmethod
    def resource_id(url):
        match = re.fullmatch(r"/sight/[^/]+/(\d+)\.html", urlparse(url).path)
        if not match:
            raise ValueError("携程景点地址应包含 /sight/城市/景点数字ID.html，不使用城市列表页 ID")
        return int(match.group(1))

    def parse_response(self, payload, source_url):
        if not isinstance(payload, dict) or str(payload.get("code")) != "200":
            raise ValueError("携程评论接口未返回成功状态")
        result = payload.get("result")
        if not isinstance(result, dict) or "items" not in result:
            raise ValueError("携程评论接口缺少 result.items")
        items = result["items"]
        if items is None:
            return []
        if not isinstance(items, list):
            raise ValueError("携程评论接口 items 不是列表")
        comments = []
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("携程评论项不是对象")
            content = item.get("content")
            if not isinstance(content, str) or not content.strip() or self._has_font_encryption(content):
                continue
            comments.append(Comment(
                content=content.strip(),
                publish_date=normalize_date(item.get("publishTypeTag")),
                platform=self.platform, spot_name=self.spot_name or "",
                url=source_url,
            ))
        return comments

    def _observe_response(self, response):
        parsed = urlparse(response.url)
        if (not (parsed.hostname or "").endswith(".ctrip.com")
                or not parsed.path.endswith("/getCommentCollapseList")):
            return
        if response.status != 200 or self.limited:
            return
        try:
            request = response.request.post_data_json
            if not isinstance(request, dict):
                return
            if int(request.get("arg", {}).get("resourceId", 0)) != self.resource_id(self.url):
                return
            payload = response.json()
            self.parse_response(payload, self.url)
            self.response_comments.append(payload)
        except (ValueError, TypeError):
            self.api_error = "评论 JSON 结构或景点标识未匹配；仅尝试页面正文，不将接口异常视作全量完成"
        except Exception:
            self.api_error = "未能读取浏览器评论响应；仅尝试可见页面正文"

    def _spot_confirmed(self, page):
        try:
            expected = self.resource_id(self.url)
            if self.resource_id(page.url) != expected:
                return False
            if self.spot_id and str(expected) != self.spot_id:
                return False
        except ValueError:
            return False
        return super()._spot_confirmed(page)

    def _extract_comments(self, page):
        pending, self.response_comments = self.response_comments, []
        comments = [comment for payload in pending for comment in self.parse_response(payload, self.url)]
        return comments + super()._extract_comments(page)
