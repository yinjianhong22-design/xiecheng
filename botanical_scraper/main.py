# -*- coding: utf-8 -*-
"""植物园公开评论采集入口。"""
import argparse
import csv
import json
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

from checkpoint import load_checkpoint, save_checkpoint
from config import AGED_CSV, DELAY_MIN, OUTPUT_DIR, PLATFORMS, RAW_CSV, SPOT_NAME
from dedup import DedupSet
from filter import filter_aged, write_aged_csv
from models import read_csv, write_csv
from platforms.amap import AmapScraper
from platforms.baidu_map import BaiduMapScraper
from platforms.ctrip import CtripScraper
from platforms.dianping import DianpingScraper
from platforms.mafengwo import MafengwoScraper

SCRAPERS = {
    "ctrip": CtripScraper,
    "mafengwo": MafengwoScraper,
    "baidu_map": BaiduMapScraper,
    "amap": AmapScraper,
    "dianping": DianpingScraper,
}


def persist_comments(comments, output=None):
    output = Path(output or RAW_CSV)
    aged = AGED_CSV if output == RAW_CSV else output.with_name(output.stem + ".aged.csv")
    write_csv(comments, output)
    write_aged_csv(filter_aged(comments), aged)


def make_target(platform, url, city=""):
    if platform not in SCRAPERS or not isinstance(url, str) or not url:
        raise ValueError("目标必须包含已支持的平台和非空 HTTPS 地址")
    SCRAPERS[platform](url=url)._validate_url(url)
    spot_id = ""
    if platform == "ctrip":
        if urlsplit(url).hostname != "you.ctrip.com":
            raise ValueError("携程目标须使用 you.ctrip.com 的景区详情页")
        spot_id = str(CtripScraper.resource_id(url))
        if not city and not urlsplit(url).path.startswith("/sight/xiamen"):
            raise ValueError("非厦门携程景点请使用包含 city 列的候选 CSV")
    return {"platform": platform, "city": city, "url": url, "spot_id": spot_id,
            "spot_name": None if city else SPOT_NAME}


def load_targets(path):
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not {"city", "url", "scope", "verification_status"}.issubset(reader.fieldnames or []):
                raise ValueError("候选 CSV 必须包含 city,url,scope,verification_status")
            targets, seen = [], set()
            for row in reader:
                if row["scope"] != "garden_candidate" or row["verification_status"] != "candidate_unverified":
                    continue
                city = (row["city"] or "").strip()
                if not city:
                    raise ValueError("候选城市不能为空")
                target = make_target("ctrip", row["url"], city)
                key = (city, target["spot_id"])
                if key not in seen:
                    seen.add(key)
                    targets.append(target)
            return targets
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict) or not value:
        raise ValueError("JSON 目标必须是非空 {平台: HTTPS 地址}")
    return [make_target(platform, url) for platform, url in value.items()]


def run_platform(platform, max_count, browser="auto", url=None, recheck=False,
                 city="", spot_id="", spot_name=SPOT_NAME, output=None, checkpoint_path=None, headless=False):
    output = Path(output or RAW_CSV)
    checkpoint_path = Path(checkpoint_path or output.with_suffix(".checkpoint.json"))
    comments = DedupSet().filter_new(read_csv(output))
    dedup = DedupSet()
    dedup.filter_new(comments)
    checkpoint = load_checkpoint(checkpoint_path)
    key = f"{platform}:{spot_id or url}"
    state = checkpoint.get(key, {})
    platform_state = checkpoint.get(platform, {})
    today = date.today().isoformat()
    daily_count = platform_state.get("daily_count", 0) if platform_state.get("date") == today else 0
    limit = PLATFORMS[platform]["daily_limit"]
    budget = max_count if limit is None else min(max_count, limit - daily_count)
    if budget <= 0:
        return {"count": 0, "status": "daily_limit", "reason": "达到平台当日新增评论上限"}
    if (platform_state.get("date") == today and platform_state.get("status") == "limited"
            and not recheck):
        return {"count": 0, "status": "skipped", "reason": "平台当日受限，停止后续目标"}
    if (not recheck and state.get("date") == today
            and state.get("status") in ("limited", "no_more_visible")):
        return {"count": 0, "status": "skipped", "reason": "目标当日已受限或无更多可见正文"}

    new_count = 0
    scraper = SCRAPERS[platform](browser=browser, url=url, existing=comments,
                                 city=city, spot_id=spot_id, spot_name=spot_name, headless=headless)

    def save_state(status, reason):
        checkpoint[platform] = {
            "date": today, "daily_count": daily_count + new_count,
            "status": "limited" if scraper.limited else "running", "reason": reason,
        }
        checkpoint[key] = {
            "date": today, "city": city, "spot_id": spot_id,
            "spot_name": scraper.spot_name or "", "url": url,
            "collected": sum(c.platform == platform and c.spot_name == scraper.spot_name for c in comments),
            "status": status, "reason": reason,
        }
        save_checkpoint(checkpoint, checkpoint_path)

    def save_batch(batch):
        nonlocal new_count
        fresh = dedup.filter_new(batch)
        comments.extend(fresh)
        new_count += len(fresh)
        persist_comments(comments, output)
        save_state("running", "已保存当前批次；重跑重新加载并按平台、景区、正文去重")

    scraper.on_batch = save_batch
    try:
        scraper.scrape(max_count=budget)
    except KeyboardInterrupt:
        save_state("interrupted", "用户中断；已采集批次已保存")
        raise
    except (OSError, ValueError):
        raise
    except Exception as exc:
        scraper.status = "error"
        scraper.reason = f"采集器启动失败（{type(exc).__name__}），请检查 Playwright 和本机浏览器安装"
    save_state(scraper.status, scraper.reason)
    return {"count": new_count, "status": scraper.status, "reason": scraper.reason,
            "city": city, "spot_id": spot_id, "spot_name": scraper.spot_name or "", "url": url}


def save_report(results, output=None):
    output = Path(output or RAW_CSV)
    comments = read_csv(output)
    report = {
        "targets": results, "total": len(comments),
        "with_date": sum(bool(c.publish_date) for c in comments),
        "with_url": sum(bool(c.url) for c in comments),
        "note": "链接可能为景区评论列表页而非单条永久链接；日期未知留空；不保证全量或研究有效性。",
    }
    report_path = output.parent / "run_report.json" if output == RAW_CSV else output.with_suffix(".report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def positive_int(value):
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("必须是正整数")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(description="植物园公开评论采集器（五字段）")
    parser.add_argument("--platform", default="", help="平台，逗号分隔：" + ",".join(PLATFORMS))
    parser.add_argument("--max", type=positive_int, default=2000, help="每目标本次新增条数上限；携程不设本地日总额")
    parser.add_argument("--browser", choices=("auto", "chrome", "msedge", "chromium"), default="auto")
    parser.add_argument("--headless", action="store_true", help="无界面运行浏览器，不弹出桌面窗口；遇验证仍停止")
    parser.add_argument("--url", help="单平台厦门景区详情页 HTTPS 地址")
    parser.add_argument("--targets", type=Path, help="城市植物园候选 CSV，或原有多平台 JSON")
    parser.add_argument("--output", type=Path, help="输出 CSV；候选 CSV 默认另存 ctrip_multi_comments.csv")
    parser.add_argument("--checkpoint", type=Path, help="独立断点路径；默认与输出CSV同名的.checkpoint.json")
    parser.add_argument("--recheck", action="store_true", help="重新检查已停止目标，不绕过验证")
    for name in ("baidu", "amap", "dianping"):
        parser.add_argument(f"--skip-{name}", action="store_true")
    args = parser.parse_args(argv)
    platforms = list(dict.fromkeys(p.strip() for p in args.platform.split(","))) if args.platform else list(PLATFORMS)
    if any(platform not in PLATFORMS for platform in platforms):
        parser.error("存在未知平台")
    skipped = {"baidu_map": args.skip_baidu, "amap": args.skip_amap, "dianping": args.skip_dianping}
    platforms = [platform for platform in platforms if not skipped.get(platform)]
    if args.targets and args.url:
        parser.error("--targets 与 --url 不能同时使用")
    if args.url and len(platforms) != 1:
        parser.error("--url 必须与单个平台一起使用")
    try:
        if args.targets:
            targets = load_targets(args.targets)
        elif args.url:
            targets = [make_target(platforms[0], args.url)]
        else:
            targets = [{"platform": p, "city": "", "spot_id": "", "spot_name": SPOT_NAME, "url": None}
                       for p in platforms]
    except (OSError, ValueError, TypeError) as exc:
        parser.error(f"目标配置错误: {exc}")
    targets = [t for t in targets if t["platform"] in platforms]
    if not targets:
        parser.error("未选择可运行的目标")
    is_batch = args.targets and args.targets.suffix.lower() == ".csv"
    output = args.output or (OUTPUT_DIR / "ctrip_multi_comments.csv" if is_batch else RAW_CSV)
    if args.targets and output.resolve() == args.targets.resolve():
        parser.error("输出不能覆盖目标配置文件")
    checkpoint_path = args.checkpoint or output.with_suffix(".checkpoint.json")
    protected = {output.resolve(), output.with_name(output.stem + ".aged.csv").resolve(),
                 output.with_suffix(".report.json").resolve()}
    if checkpoint_path.resolve() in protected or (args.targets and checkpoint_path.resolve() == args.targets.resolve()):
        parser.error("断点文件不能覆盖数据、报告或目标配置")
    results = {}
    from time import sleep
    for index, target in enumerate(targets):
        if index:
            sleep(DELAY_MIN)
        label = f"{target['platform']}:{target['spot_id'] or target['url']}"
        print(f"[开始] {label}，本次新增上限 {args.max}", flush=True)
        results[label] = run_platform(**target, max_count=args.max, browser=args.browser,
                                      recheck=args.recheck, output=output, checkpoint_path=checkpoint_path,
                                      headless=args.headless)
        info = results[label]
        print(f"[{info['status']}] {label}: 新增 {info['count']} 条；{info['reason']}", flush=True)
        if info["status"] == "limited":
            break
    save_report(results, output)
    comments = read_csv(output)
    print(f"[输出] 累计 {len(comments)} 条；五字段 CSV: {output}", flush=True)
    return 0 if all(info["status"] in ("max_reached", "no_more_visible", "daily_limit") for info in results.values()) else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\n已停止，已采集批次保留。")
        raise SystemExit(130)
