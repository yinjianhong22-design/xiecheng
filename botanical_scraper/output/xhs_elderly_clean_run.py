# -*- coding: utf-8 -*-
"""清洗用户提供的小红书数据并提取有效数据：只新建文件，不改原文件与评论正文。"""
import csv
import json
import re
from pathlib import Path
from datetime import datetime

ROOT = Path(r'D:\coding\test 12\botanical_scraper\output')
SRC = ROOT / 'xhs-植物园_老年-1795791718929'
OUT = ROOT / ('xhs_elderly_cleaned_' + datetime.now().strftime('%Y%m%d_%H%M%S'))
FIVE = ['content', 'publish_date', 'platform', 'spot_name', 'url']

# 园区归属：按笔记标题/正文明示判断；未明示者标记“待核实”，不猜
SPOT = {
    '6a44e159000000000f01f42a': '成都植物园',
    '6ab8a6580000000013018519': '成都植物园',
    '6840363f0000000020029c76': '成都植物园',
    '69ca1a3e000000001a02addf': '成都植物园',
    '68ce543f000000000e031158': '成都植物园',
    '69ccf5480000000021004595': '成都植物园',
    '69cf6acc0000000022003445': '成都植物园',
    '6af185e6000000003302924a': '待核实',
    '6aa20d9c0000000012000bc6': '成都植物园',
    '6ab130f1000000003100e43e': '成都植物园',
    '68bcb437000000001c012e62': '成都植物园',
    '6aae7356000000001001e522': '成都植物园',
    '699da779000000002801fc1f': '成都植物园',
    '68c79cff000000001b023743': '待核实',
    '68c5871c000000001d03444b': '成都植物园',
    '68aead44000000001b037507': '成都植物园',
    '6ae979630000000016030789': '待核实',
    '69a65b350000000022023600': '待核实',
    '6ab3e84e0000000013019d3d': '成都植物园',
    '68bea7a2000000001d00b0de': '成都植物园',
    '6b0598b4000000002a02d7c5': '待核实',
    '689b4087000000001d0181c6': '待核实',
    '6ac4d6e60000000018011622': '成都植物园',
    '69f086bc000000003503aff5': '待核实',
    '696106b1000000000c037d40': '成都植物园',
    '6acba9b0000000000b005b56': '待核实',
    '6b01931c000000001603e5bc': '上海植物园',
    '69e050ac0000000023024acf': '成都植物园',
    '6aa526c70000000025036d5b': '成都植物园',
    '6af910de000000002b002a30': '成都植物园',
    '6ab6af35000000001c01dcba': '成都植物园',
    '6ae3134b000000001f037c30': '待核实',
    '6b0374ee000000002a010be3': '待核实',
    '6af867d9000000002a02da0a': '国家植物园(原北京植物园)',
    '6ae2d43d000000000203497d': '成都植物园',
    '6b057612000000002b000eb0': '待核实',
    '6b018afb0000000025008704': '待核实',
    '6acb78f7000000001a032770': '汶川野生植物避难所',
    '6ad597840000000027037165': '成都植物园',
    '69c0c7fb0000000020038035': '成都植物园',
}

# 标题或正文明确以老年群体/适老服务为主题的笔记
AGED_NOTES = {
    '6b0598b4000000002a02d7c5': '造景审美面向老年人，作者自称老年人',
    '689b4087000000001d0181c6': '60岁+、退休慢生活',
    '69f086bc000000003503aff5': '带90岁奶奶赏花',
    '696106b1000000000c037d40': '60岁以上老人凭身份证免票',
    '6acba9b0000000000b005b56': '“老了老了就要亲近大自然”',
    '6ab6af35000000001c01dcba': '轮椅租赁咨询',
    '6ae3134b000000001f037c30': '“老年人和儿童特别多”',
    '6b0374ee000000002a010be3': '#老年人生活',
    '6af867d9000000002a02da0a': '拍到一对老爷爷老奶奶',
    '6ae2d43d000000000203497d': '1.3米以下/60岁以上老人免票',
    '6b057612000000002b000eb0': '82岁爸爸带百岁爷爷奶奶',
    '6b018afb0000000025008704': '加入老大爷逛公园队伍',
    '6acb78f7000000001a032770': '老人为访客讲解植物',
    '6ad597840000000027037165': '带爸妈、总体很适合老年人、可租婴儿车',
    '69c0c7fb0000000020038035': '老年人可坐观光车直达山顶、配餐食',
}

ELDERLY_TERM = re.compile(
    r'老人|老年人|老年|老大爷|奶奶|爷爷|姥姥|姥爷|外婆|外公|长辈|高龄|长寿|退休|银发|老伴|'
    r'轮椅|无障碍|助行|拐杖|扶手|坡道|台阶|坐便|坐厕|适老|敬老|助老|养老|老年卡|敬老卡|老年证|优待证|'
    r'人工窗口|人工售票|不会预约|不会扫码|不会买票|不会用手机|纸质票|现金|'
    r'观光车|游览车|电瓶车|摆渡车|接驳车|代步车|扶梯|电梯|休息区|座椅|长椅|遮阳|'
    r'(?:[6-9]\d|1[01]\d)\s*岁|[六七八九]十[一二三四五六七八九]?\s*岁')
SPAM = re.compile(r'加我为好友|取消关注|给我发一个好友请求')


def norm_date(v):
    m = re.search(r'(20\d{2})[/-](\d{1,2})[/-](\d{1,2})', str(v or ''))
    if not m:
        return ''
    try:
        return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).strftime('%Y-%m-%d')
    except ValueError:
        return ''


def clean_url(v):
    return str(v or '').split('?')[0]


def main():
    notes = {n['小红书笔记ID']: n for n in
             csv.DictReader((SRC / '笔记.csv').open(encoding='utf-8-sig', newline=''))}
    rows = list(csv.DictReader((SRC / '评论.csv').open(encoding='utf-8-sig', newline='')))

    seen, cleaned, blank, dup, spam = set(), [], 0, 0, 0
    for r in rows:
        text = (r.get('内容') or '').strip()
        key = (r.get('小红书笔记ID'), r.get('评论ID'))
        if key in seen:
            dup += 1
            continue
        seen.add(key)
        if not text:
            blank += 1
            continue
        nid = r['小红书笔记ID']
        rec = {'content': text, 'publish_date': norm_date(r.get('发布时间')),
               'platform': 'xiaohongshu', 'spot_name': SPOT.get(nid, '待核实'),
               'url': 'https://www.xiaohongshu.com/explore/' + nid,
               'note_id': nid, 'comment_id': r.get('评论ID', ''), 'note_title': r.get('笔记标题', '')}
        if SPAM.search(text):
            spam += 1
            rec['spam'] = True
        cleaned.append(rec)

    # 有效判定：正文命中老年/适老词，或所属笔记本身以老年群体/适老服务为主题
    for rec in cleaned:
        note_theme = rec['note_id'] in AGED_NOTES
        hits = sorted(set(ELDERLY_TERM.findall(rec['content'])))
        rec['note_age_theme'] = note_theme
        rec['hit_terms'] = '、'.join(hits)
        rec['valid'] = (not rec.get('spam')) and (bool(hits) or note_theme)
        rec['tier'] = ('剔除_垃圾' if rec.get('spam') else
                       '有效_正文直接命中' if hits else
                       '有效_所属笔记为老年主题' if note_theme else '非有效')

    valid = [r for r in cleaned if r['valid']]
    by_tier = {}
    for r in cleaned:
        by_tier[r['tier']] = by_tier.get(r['tier'], 0) + 1

    OUT.mkdir(exist_ok=False)

    def save_five(name, recs):
        with (OUT / name).open('x', encoding='utf-8-sig', newline='') as f:
            w = csv.DictWriter(f, fieldnames=FIVE)
            w.writeheader()
            for r in recs:
                w.writerow({k: r[k] for k in FIVE})

    save_five('comments_clean.csv', [r for r in cleaned if not r.get('spam')])
    save_five('comments_valid.csv', valid)

    # 有效数据的审计明细（保留命中词与判定依据，便于复核）
    with (OUT / 'comments_valid_audit.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIVE + ['tier', 'hit_terms', 'note_age_theme', 'note_id', 'comment_id', 'note_title'])
        w.writeheader()
        for r in valid:
            w.writerow({**{k: r[k] for k in FIVE}, **{k: r[k] for k in
                       ('tier', 'hit_terms', 'note_age_theme', 'note_id', 'comment_id', 'note_title')}})

    # 笔记正文中的老年优待/适老服务信息（非评论，单列）
    note_findings = []
    for nid, reason in AGED_NOTES.items():
        n = notes.get(nid, {})
        body = (n.get('正文内容') or '').strip()
        excerpt = ' '.join(s.strip() for s in body.splitlines() if ELDERLY_TERM.search(s))[:400]
        note_findings.append({'note_id': nid, 'title': n.get('标题', ''),
                              'publish_date': norm_date(n.get('发布时间')),
                              'spot_name': SPOT.get(nid, '待核实'),
                              'url': 'https://www.xiaohongshu.com/explore/' + nid,
                              'age_related_excerpt': excerpt or body[:400], 'reason': reason})
    with (OUT / 'note_level_findings.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['note_id', 'title', 'publish_date', 'spot_name', 'url',
                                          'age_related_excerpt', 'reason'])
        w.writeheader()
        w.writerows(note_findings)

    date_issue = [r for r in cleaned if r['publish_date'] and notes.get(r['note_id'], {}).get('发布时间')
                  and r['publish_date'] < norm_date(notes[r['note_id']]['发布时间'])]
    spot_valid = {}
    for r in valid:
        spot_valid[r['spot_name']] = spot_valid.get(r['spot_name'], 0) + 1

    report = {
        'source': str(SRC),
        'exported_at': datetime.now().isoformat(timespec='seconds'),
        'cleaning': {'input_rows': len(rows), 'blank_removed': blank, 'duplicate_ids_removed': dup,
                     'spam_removed': spam, 'clean_rows': len(cleaned) - spam},
        'valid': {'total': len(valid), 'by_tier': by_tier, 'by_spot': spot_valid,
                  'note_level_service_findings': len(note_findings)},
        'date_issue': {'comment_date_before_note_date': len(date_issue),
                       'note': '未用于时间分析前需核实；可能是笔记发布时间实为编辑时间'},
        'caveats': [
            '评论正文与原文件一字未改，只做筛选与标记。',
            '“有效”含两类：正文直接命中老年/适老词，或所属笔记本身以老年群体/适老服务为主题。',
            '部分评论本身只是“真美”“好听”等寒暄，但位于老年主题笔记下，语义价值低。',
            '园区归属按笔记标题/正文明示；标记“待核实”的未作猜测，需人工确认。',
            'url 为笔记链接（已去分享令牌），不是单条评论永久链接；未导出作者昵称。',
            'note_level_findings.csv 是笔记正文中的服务信息（如60岁以上免票、轮椅租赁），不属于评论数据。',
            '日期按原值规范化为YYYY-MM-DD，未猜测缺失年份。',
        ],
    }
    (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'output_directory': str(OUT), 'cleaning': report['cleaning'],
                      'valid': report['valid'], 'date_issue': report['date_issue']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
