"""逐园搜索携程并立即采集；复用现有解析、访问检查、采集与五字段存储。"""
import argparse
import csv
import ctypes
import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import quote, urlencode

from checkpoint import load_checkpoint, save_checkpoint
from dedup import DedupSet
from discover_ctrip import blocked_reason, normalize_sight_url, request_delay
from filter import filter_aged
from main import run_platform
from models import read_csv, write_csv
from platforms.base import browser_options
from platforms.ctrip import CtripScraper


@dataclass(frozen=True)
class Garden:
    province: str
    city: str
    name: str
    aliases: tuple

    @property
    def names(self):
        return tuple(dict.fromkeys((self.name,) + self.aliases))

    @property
    def key(self):
        return '|'.join((self.province, self.city, self.name))


class StopPipeline(Exception):
    def __init__(self, status, reason):
        super().__init__(reason)
        self.status = status


def normalized(text):
    return re.sub(r'[\s（）()··，,、\[\]]', '', text or '')


def load_inventory(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, delimiter='\t')
        if not {'province', 'city', 'name'}.issubset(reader.fieldnames or []):
            raise ValueError('名单必须包含province、city、name列')
        gardens = []
        for row in reader:
            if not (row.get('city') or '').strip() or not (row.get('name') or '').strip():
                raise ValueError('名单中的城市和园区名称不能为空')
            gardens.append(Garden(row['province'].strip(), row['city'].strip(), row['name'].strip(),
                                  tuple(n.strip() for n in (row.get('aliases') or '').split('|') if n.strip())))
        return list(dict.fromkeys(gardens))


def title_name_matches(garden, title):
    label = re.sub(r'^【携程攻略】', '', title.strip())
    label = re.split(r'游玩攻略|旅游攻略|门票多少钱|门票价格|_携程|【携程', label)[0].strip()
    accepted = {normalized(n) for n in garden.names}
    for _ in range(3):
        if normalized(label) in accepted:
            return True
        if label.startswith(garden.city):
            label = label[len(garden.city):]
        else:
            break
    return False


def select_candidates(garden, items):
    result, seen = [], set()
    for item in items:
        title = item.get('title') or ''
        if garden.city not in title + ' ' + (item.get('snippet') or ''):
            continue
        if not title_name_matches(garden, title):
            continue
        url = normalize_sight_url(item.get('href'))
        if not url:
            continue
        sid = str(CtripScraper.resource_id(url))
        if sid not in seen:
            seen.add(sid)
            result.append({'url': url, 'spot_id': sid, 'search_title': title})
    return result


def verified_name(garden, headings, title):
    if garden.city not in title + ' '.join(headings):
        return ''
    accepted = {normalized(n) for n in garden.names}
    return next((h.strip() for h in headings if normalized(h) in accepted), '')


def sight_id(url):
    canonical = normalize_sight_url(url)
    return str(CtripScraper.resource_id(canonical)) if canonical else ''


def run_pipeline(gardens, workdir, baselines, search, collect):
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    output, cp = workdir/'comments.csv', workdir/'comments.checkpoint.json'
    state_path = workdir/'pipeline.json'
    state = load_checkpoint(state_path) or {'status': 'ready', 'gardens': {}, 'spots': {}}
    if state.get('status') == 'blocked':
        return state  # 不因重新运行就绕过已有安全验证/限流停止状态
    own_platform = load_checkpoint(cp).get('ctrip', {})
    if own_platform.get('status') == 'limited':
        state.update(status='blocked', reason='当前批次断点已有风控记录，不能通过重新运行绕过')
        save_checkpoint(state, state_path)
        return state
    existing = read_csv(output)
    for path in baselines:
        path = Path(path)
        if path.resolve() == output.resolve():
            raise ValueError('基线不能指向本次输出')
        if not path.is_file():
            raise FileNotFoundError(path)
        baseline_cp = load_checkpoint(path.with_suffix('.checkpoint.json'))
        platform = baseline_cp.get('ctrip', {})
        if platform.get('date') == date.today().isoformat() and platform.get('status') == 'limited':
            state.update(status='blocked', reason='基线任务今日已触发风控，停止而非使用新断点绕过')
            save_checkpoint(state, state_path)
            return state
        existing.extend(c for c in read_csv(path) if c.platform == 'ctrip')
    existing = DedupSet().filter_new(existing)
    if existing or not output.exists():
        write_csv(existing, output)
        write_csv(filter_aged(existing), workdir/'comments.aged.csv')
    names = {normalized(c.spot_name) for c in existing}
    known_ids = {sight_id(c.url) for c in existing} - {''}
    # 中断中的本批次园区虽然已落盘部分正文，仍允许恢复；基线园区则不重复搜索。
    resumable = {v.get('target', {}).get('spot_id') for v in state['gardens'].values()
                 if v.get('status') in ('running', 'interrupted')}
    known_ids.difference_update(resumable)
    state.setdefault('baseline_count', len(existing))
    state.update(status='running', reason='')
    save_checkpoint(state, state_path)
    current = None
    try:
        for garden in gardens:
            current = garden.key
            previous = state['gardens'].get(current, {})
            if previous.get('status') not in (None, 'running', 'interrupted'):
                continue
            restoring = previous.get('status') in ('running', 'interrupted') and bool(previous.get('target'))
            if not restoring and any(normalized(n) in names for n in garden.names):
                state['gardens'][current] = {'status': 'already_saved', 'reason': '名称或明确别名已有评论，不重复采集'}
                save_checkpoint(state, state_path)
                continue
            state['gardens'][current] = {**previous, 'status': 'running', 'name': garden.name, 'city': garden.city}
            save_checkpoint(state, state_path)
            print(f'[搜索] {garden.city} {garden.name}', flush=True)
            target = previous['target'] if restoring else search(garden, state)
            if target is None:
                state['gardens'][current].update(status='unresolved', reason='未找到名称及城市都核实通过的详情页，不代表不存在')
                save_checkpoint(state, state_path)
                continue
            sid = target['spot_id']
            claimed = state['spots'].get(sid)
            if sid in known_ids or (claimed and not (claimed['garden'] == current and restoring)):
                state['gardens'][current].update(status='duplicate_spot', spot_id=sid, url=target['url'])
                save_checkpoint(state, state_path)
                continue
            state['spots'][sid] = {'garden': current, 'status': 'running', 'url': target['url']}
            state['gardens'][current]['target'] = target
            save_checkpoint(state, state_path)  # 采集前记账，进程中断后可恢复，避免不同名称争抢同一ID
            print(f'[采集] {garden.name} ID={sid}', flush=True)
            result = collect(garden, target, output, cp)
            state['spots'][sid]['status'] = result['status']
            state['gardens'][current].update(status=result['status'], result=result)
            save_checkpoint(state, state_path)
            print(f"[{result['status']}] {garden.name} 新增 {result.get('count', 0)} 条", flush=True)
            if result['status'] == 'limited':
                raise StopPipeline('blocked', result.get('reason', '采集被限制'))
            known_ids.add(sid)
            saved = read_csv(output)
            names.update(normalized(c.spot_name) for c in saved)
        state['status'] = 'finished'
    except StopPipeline as exc:
        state.update(status=exc.status, reason=str(exc))
        if current:
            state['gardens'][current].update(status=exc.status, reason=str(exc))
    except KeyboardInterrupt:
        state.update(status='interrupted', reason='用户中断，已保存批次保留')
        if current:
            state['gardens'][current]['status'] = 'interrupted'
    except Exception as exc:
        state.update(status='error', reason=f'{type(exc).__name__}: {exc}')
    finally:
        saved = DedupSet().filter_new(read_csv(output))
        state.update(raw_count=len(saved), keyword_count=len(filter_aged(saved)),
                     updated_at=time.strftime('%Y-%m-%d %H:%M:%S'))
        save_checkpoint(state, state_path)
    return state


class LiveRunner:
    def __init__(self, workdir, browser='auto', headless=True, pages=2, delay=15, max_count=10000):
        self.workdir = Path(workdir)
        self.browser, self.headless, self.pages = browser, headless, pages
        self.delay, self.max_count, self.last_action = delay, max_count, 0.0

    def pause(self):
        elapsed = time.monotonic() - self.last_action
        if elapsed < self.delay:
            time.sleep(self.delay - elapsed)
        self.last_action = time.monotonic()

    def audit(self, entry):
        with (self.workdir/'search_events.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(entry, ensure_ascii=False) + '\n')

    def search(self, garden, state):
        from playwright.sync_api import sync_playwright, Error as PlaywrightError
        # 只在本函数拥有搜索/核验浏览器；返回前关闭，再进入评论采集器，避免同时占用内存。
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=self.headless, **browser_options(self.browser))
                try:
                    page = browser.new_context(locale='zh-CN', viewport={'width': 1280, 'height': 900}).new_page()
                    for number in range(1, self.pages + 1):
                        query = f'site:you.ctrip.com/sight/ "{garden.name}" {garden.city}'
                        url = 'https://cn.bing.com/search?' + urlencode({'q': query, 'first': (number-1)*10+1}, quote_via=quote)
                        self.pause()
                        response = page.goto(url, wait_until='domcontentloaded', timeout=30000)
                        if response and response.status != 200:
                            raise StopPipeline('blocked' if response.status in (401,403,429,430,432) else 'http_error',
                                               f'搜索页HTTP {response.status}，整批停止，不自动重试')
                        page.wait_for_timeout(4000)
                        if reason := blocked_reason(page):
                            raise StopPipeline('blocked', reason)
                        items = page.locator('li.b_algo').evaluate_all('''elements => elements.map(e => ({
                            title:e.querySelector('h2 a')?.textContent?.trim() || '',
                            href:e.querySelector('h2 a')?.href || '',
                            snippet:e.querySelector('.b_caption p')?.textContent?.trim() || ''
                        }))''')
                        candidates = select_candidates(garden, items)
                        self.audit({'garden': garden.name, 'city': garden.city, 'query': query, 'page': number,
                                    'result_cards': len(items), 'candidates': candidates})
                        print(f'[发现] {garden.name} 第{number}页：{len(items)}结果，{len(candidates)}个严格名称候选', flush=True)
                        for candidate in candidates[:2]:
                            # 公共文档中的候选不当作事实：实际打开前检查规则，打开后核实h1、城市、ID。
                            checker = CtripScraper(url=candidate['url'], headless=self.headless)
                            self.pause()
                            if not checker._robots_allowed():
                                self.audit({'url': candidate['url'], 'status': checker.status, 'reason': checker.reason})
                                continue
                            self.pause()
                            detail = page.goto(candidate['url'], wait_until='domcontentloaded', timeout=30000)
                            page.wait_for_timeout(1500)
                            if detail and detail.status in (401,403,429,430,432):
                                raise StopPipeline('blocked', f'景区详情页HTTP {detail.status}')
                            if checker._check_blocked(page):
                                raise StopPipeline('blocked', checker.reason)
                            checker._validate_url(page.url)
                            if not checker.robot_rules.can_fetch('BotanicalResearch', page.url):
                                self.audit({'url': candidate['url'], 'status': 'robots_denied_redirect'})
                                continue
                            if sight_id(page.url) != candidate['spot_id']:
                                continue
                            headings = [node.inner_text().strip() for node in page.locator('h1').all() if node.is_visible()]
                            name = verified_name(garden, headings, page.title())
                            if name:
                                candidate['name'] = name
                                self.audit({'url': candidate['url'], 'status': 'verified', 'name': name, 'city': garden.city})
                                return candidate
                        if not items:
                            break
                    return None
                finally:
                    browser.close()
        except PlaywrightError as exc:
            raise StopPipeline('error', f'浏览器搜索/核验失败（{type(exc).__name__}），停止不重试') from exc

    def collect(self, garden, target, output, checkpoint):
        self.pause()
        # city在实际详情核验阶段检查；传入精确已核实名称，让现有采集器兼容树木园/药用园。
        # 原采集器仍再次检查HTTPS域名、景点ID、名称、robots和验证码，无签名/反爬绕过。
        result = run_platform('ctrip', self.max_count, browser=self.browser, url=target['url'],
                              spot_id=target['spot_id'], spot_name=target['name'], city='',
                              output=output, checkpoint_path=checkpoint, headless=self.headless)
        self.last_action = time.monotonic()
        return result


def process_alive(pid):
    if os.name != 'nt':
        try:
            os.kill(pid, 0)
            return True
        except ProcessLookupError:
            return False
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = kernel.OpenProcess(0x1000, False, int(pid))
    if not handle:
        if ctypes.get_last_error() == 87:
            return False
        raise OSError('无法核实进程是否退出，不冒险重复启动')
    try:
        code = ctypes.c_ulong()
        if not kernel.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code)):
            raise OSError('进程状态读取失败')
        return code.value == 259
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inventory', required=True, type=Path)
    parser.add_argument('--workdir', required=True, type=Path)
    parser.add_argument('--baseline', nargs='*', type=Path, default=[])
    parser.add_argument('--wait-for-pid', nargs='*', type=int, default=[])
    parser.add_argument('--pages', type=int, choices=range(1, 6), default=2)
    parser.add_argument('--delay', type=request_delay, default=15)
    parser.add_argument('--max', type=int, default=10000)
    parser.add_argument('--browser', choices=('auto','chrome','msedge','chromium'), default='auto')
    parser.add_argument('--headless', action='store_true')
    parser.add_argument('--limit-gardens', type=int, help='本轮只处理名单前N项，用于小范围验证')
    args = parser.parse_args(argv)
    if args.max <= 0 or (args.limit_gardens is not None and args.limit_gardens <= 0):
        parser.error('条数和园区预算必须大于0')
    gardens = load_inventory(args.inventory)
    if args.limit_gardens:
        gardens = gardens[:args.limit_gardens]
    digest = hashlib.sha256(args.inventory.read_bytes()).hexdigest()
    args.workdir.mkdir(parents=True, exist_ok=True)
    lock = args.workdir/'run.lock'
    if lock.exists():
        old = json.loads(lock.read_text(encoding='utf-8'))
        if process_alive(old['pid']):
            parser.error('同批次仍有进程，拒绝重复启动')
        lock.unlink()  # 只删除已确证失效的本调度锁，不删除采集数据
    with lock.open('x', encoding='utf-8') as stream:
        json.dump({'pid': os.getpid()}, stream)
    try:
        manifest_path = args.workdir/'manifest.json'
        manifest = {'inventory': str(args.inventory.resolve()), 'sha256': digest,
                    'baselines': [str(p.resolve()) for p in args.baseline]}
        if manifest_path.exists() and load_checkpoint(manifest_path) != manifest:
            parser.error('此工作目录已有不同名单或基线，使用新目录')
        save_checkpoint(manifest, manifest_path)
        while any(process_alive(pid) for pid in args.wait_for_pid):
            print('[等待] 已批准的旧采集任务仍运行，不开启第二个浏览器', flush=True)
            time.sleep(30)
        runner = LiveRunner(args.workdir, args.browser, args.headless, args.pages, args.delay, args.max)
        result = run_pipeline(gardens, args.workdir, args.baseline, runner.search, runner.collect)
        print(json.dumps({key: result.get(key) for key in ('status','raw_count','keyword_count','reason')}, ensure_ascii=False), flush=True)
        return 0 if result['status'] == 'finished' else 1
    finally:
        lock.unlink(missing_ok=True)


if __name__ == '__main__':
    raise SystemExit(main())
