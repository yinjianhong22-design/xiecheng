"""按城市搜索携程植物园详情页候选，不抓取评论。"""
import argparse
import base64
import csv
import json
import os
import random
import re
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import parse_qs, quote, urlencode, urlsplit

from platforms.base import browser_options

BASE_DIR = Path(__file__).resolve().parent
FIELDS = ["city", "title", "url", "source_url", "search_url", "query", "scope", "verification_status"]
DEFAULT_CITIES = [
    "北京", "上海", "天津", "重庆", "广州", "深圳", "杭州", "南京", "苏州", "武汉",
    "成都", "昆明", "西安", "长沙", "厦门", "福州", "合肥", "济南", "郑州", "南昌",
    "南宁", "海口", "贵阳", "太原", "石家庄", "沈阳", "长春", "哈尔滨", "兰州",
    "西宁", "银川", "呼和浩特", "乌鲁木齐", "拉萨",
]


@dataclass
class Candidate:
    city: str
    title: str
    url: str
    source_url: str
    search_url: str
    query: str
    scope: str
    verification_status: str = "candidate_unverified"


def build_query(city):
    return f"site:ctrip.com {city} 植物园"


def build_search_url(city, page=1):
    return "https://cn.bing.com/search?" + urlencode({"q": build_query(city), "first": (page - 1) * 10 + 1}, quote_via=quote)


def read_cities(cities, cities_file):
    values = list(cities)
    if cities_file:
        values.extend(line.strip() for line in Path(cities_file).read_text(encoding="utf-8-sig").splitlines()
                      if line.strip() and not line.lstrip().startswith("#"))
    return list(dict.fromkeys(value.strip() for value in (values or DEFAULT_CITIES) if value.strip()))


def unwrap_bing_url(url):
    parsed = urlsplit(url)
    if parsed.hostname in ("www.bing.com", "cn.bing.com") and parsed.path == "/ck/a":
        encoded = parse_qs(parsed.query).get("u", [""])[0]
        if encoded.startswith("a1"):
            try:
                token = encoded[2:]
                return base64.b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True).decode("utf-8")
            except (ValueError, UnicodeError):
                return ""
        if encoded.startswith("https://"):
            return encoded
        return ""
    return url


def normalize_sight_url(url):
    if not isinstance(url, str):
        return None
    try:
        parsed = urlsplit(unwrap_bing_url(url))
        if parsed.scheme not in ("https", "http") or parsed.username or parsed.password or parsed.port not in (None, 80, 443):
            return None
        if parsed.hostname == "you.ctrip.com":
            path = parsed.path
        elif parsed.hostname == "gs.ctrip.com" and parsed.path.startswith("/html5/you/sight/"):
            path = parsed.path.removeprefix("/html5/you")
        else:
            return None
        if not re.fullmatch(r"/sight/[A-Za-z]+\d+/\d+\.html", path):
            return None
        return "https://you.ctrip.com" + path
    except ValueError:
        return None


def extract_candidates(city, items, search_url, include_subspots=False):
    rows, seen = [], set()
    for item in items:
        title = (item.get("title") or "").strip()
        snippet = item.get("snippet") or ""
        context = title + " " + snippet
        if city not in context or "植物园" not in context:
            continue
        url = normalize_sight_url(item.get("href"))
        if not url or url in seen:
            continue
        is_subspot = bool(re.search(r"植物园\s*[-—－·（(]\s*[^\s]", title))
        if is_subspot and not include_subspots:
            continue
        seen.add(url)
        rows.append(Candidate(city, title, url, unwrap_bing_url(item["href"]), search_url, build_query(city),
                              "subspot_candidate" if is_subspot else "garden_candidate"))
    return rows


def save_candidates(filepath, candidates):
    path = Path(filepath)
    rows = {}
    if path.exists() and path.stat().st_size:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != FIELDS:
                raise ValueError(f"候选 CSV 表头不匹配，拒绝覆盖: {path}")
            for row in reader:
                rows[(row["city"], row["url"])] = row
    for candidate in candidates:
        row = asdict(candidate)
        rows.setdefault((candidate.city, candidate.url), row)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, suffix=".csv.tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows.values())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return len(rows)


def blocked_reason(page):
    if re.search(r"captcha|/challenge|/login|/verify", page.url, re.I):
        return "搜索页面要求登录或安全验证"
    if re.search(r"access denied|验证|访问受限", page.title(), re.I):
        return "搜索页面被限制或要求验证"
    for node in page.locator("#b_captcha, iframe[src*='captcha'], #challenge-form").all():
        if node.is_visible():
            return "搜索页面出现验证码，不绕过"
    for text in ("请完成验证", "验证您是人类", "Verify you are human", "访问过于频繁", "Our systems have detected unusual traffic"):
        if any(node.is_visible() for node in page.get_by_text(text, exact=False).all()):
            return "搜索页面要求验证或限制访问，不绕过"
    return ""


def search_city(page, city, args, report, all_seen):
    from playwright.sync_api import Error as PlaywrightError
    state = {"status": "running", "pages": 0, "candidates": 0, "reason": ""}
    report["cities"][city] = state
    city_seen = set()
    for number in range(1, args.pages + 1):
        if report["requests"]:
            time.sleep(random.uniform(args.delay, args.delay + 2))
        report["requests"] += 1
        try:
            response = page.goto(build_search_url(city, number), wait_until="domcontentloaded", timeout=30000)
            if response and response.status != 200:
                state.update(status="blocked" if response.status in (401, 403, 429, 430, 432) else "http_error",
                             reason=f"搜索页 HTTP {response.status}，停止本次运行")
                return False
            page.wait_for_timeout(4000)
            if reason := blocked_reason(page):
                state.update(status="blocked", reason=reason)
                return False
            items = page.locator("li.b_algo").evaluate_all("""elements => elements.map(element => ({
                title: element.querySelector('h2 a')?.textContent?.trim() || '',
                href: element.querySelector('h2 a')?.href || '',
                snippet: element.querySelector('.b_caption p')?.textContent?.trim() || ''
            }))""")
            state["pages"] += 1
            if not items:
                state.update(status="no_results_or_layout_changed", reason="未发现结果卡片，不代表该城市没有植物园")
                return True
            rows = extract_candidates(city, items, page.url, args.include_subspots)
            fresh = [row for row in rows if row.url not in city_seen]
            city_seen.update(row.url for row in rows)
            state["candidates"] = len(city_seen)
            save_candidates(args.output, fresh)
            all_seen.update((row.city, row.url) for row in fresh)
            print(f"[{city}] 第 {number} 页：{len(items)} 个结果，新增候选 {len(fresh)} 个", flush=True)
            if not fresh and number > 1:
                break
            if not page.locator("a.sb_pagN").count():
                break
        except PlaywrightError as exc:
            state.update(status="error", reason=f"搜索页面操作失败（{type(exc).__name__}），停止运行，不自动重试")
            return False
    state["status"] = "candidates_found" if city_seen else "no_matching_candidates"
    state["reason"] = "仅为搜索候选，未访问携程核验；不是完整景区列表"
    return True


def positive_int(value):
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("必须大于 0")
    return number


def request_delay(value):
    delay = float(value)
    if not 3 <= delay <= 3600:
        raise argparse.ArgumentTypeError("搜索间隔必须在 3 到 3600 秒之间")
    return delay


def main(argv=None):
    parser = argparse.ArgumentParser(description="搜索携程城市植物园详情页候选，不抓取评论、不保证地点正确或完整")
    parser.add_argument("--cities", nargs="+", default=[], help="城市列表；默认使用内置省会及旅游城市")
    parser.add_argument("--cities-file", type=Path, help="UTF-8 文本，每行一个城市，# 为注释；与 --cities 合并去重")
    parser.add_argument("--pages", type=positive_int, default=1, help="每城市最多搜索页数，默认 1")
    parser.add_argument("--delay", type=request_delay, default=5, help="搜索间隔秒数，默认 5–7 秒")
    parser.add_argument("--browser", choices=("auto", "chrome", "msedge", "chromium"), default="auto")
    parser.add_argument("--headless", action="store_true", help="无界面运行，仍在验证/限流时停止")
    parser.add_argument("--include-subspots", action="store_true", help="保留标题中明确标识的园内子景点，默认排除")
    parser.add_argument("--output", type=Path, default=BASE_DIR / "output" / "ctrip_botanical_links.csv")
    args = parser.parse_args(argv)
    if args.pages > 5:
        parser.error("每城市最多 5 页；先用少量城市验证结果")
    cities = read_cities(args.cities, args.cities_file)
    report_path = args.output.with_suffix(".report.json")
    report = {"started_at": time.strftime("%Y-%m-%d %H:%M:%S"), "status": "running", "requests": 0,
              "cities": {}, "note": "仅搜索候选；移动版转桌面地址未验证，不能直接视作正确园区或可抓取评论。"}
    all_seen = set()
    save_candidates(args.output, [])
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=args.headless, **browser_options(args.browser))
            try:
                context = browser.new_context(locale="zh-CN", viewport={"width": 1280, "height": 900})
                page = context.new_page()
                for city in cities:
                    if not search_city(page, city, args, report, all_seen):
                        report["status"] = "stopped"
                        break
                else:
                    report["status"] = "finished"
            finally:
                browser.close()
    except KeyboardInterrupt:
        report["status"] = "interrupted"
        for state in report["cities"].values():
            if state["status"] == "running":
                state.update(status="interrupted", reason="用户中断，已保存批次保留")
    except Exception as exc:
        report.update(status="error", reason=f"运行失败（{type(exc).__name__}）：请检查网络、浏览器或输出路径")
    finally:
        report["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        report["observed_city_url_pairs"] = len(all_seen)
        report["total_saved"] = save_candidates(args.output, [])
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[{report['status']}] CSV: {args.output}；累计候选 {report['total_saved']} 条；报告: {report_path}", flush=True)
    return 0 if report["status"] == "finished" else 1


if __name__ == "__main__":
    raise SystemExit(main())
