# -*- coding: utf-8 -*-
"""笔记主题（正文）与评论同等并入有效数据；不改原文件与正文。"""
import csv
import json
import re
from pathlib import Path
from datetime import datetime

ROOT = Path(r'D:\coding\test 12\botanical_scraper\output')
SRC = ROOT / 'xhs-植物园_老年-1795791718929'
PREV_VALID = ROOT / 'final_valid_20261127_221654' / 'comments.csv'
OUT = ROOT / ('valid_with_notes_' + datetime.now().strftime('%Y%m%d_%H%M%S'))
FIVE = ['content', 'publish_date', 'platform', 'spot_name', 'url']

SPOT = {
    '6a44e159000000000f01f42a': '成都植物园', '6ab8a6580000000013018519': '成都植物园',
    '6840363f0000000020029c76': '成都植物园', '69ca1a3e000000001a02addf': '成都植物园',
    '68ce543f000000000e031158': '成都植物园', '69ccf5480000000021004595': '成都植物园',
    '69cf6acc0000000022003445': '成都植物园', '6af185e6000000003302924a': '待核实',
    '6aa20d9c0000000012000bc6': '成都植物园', '6ab130f1000000003100e43e': '成都植物园',
    '68bcb437000000001c012e62': '成都植物园', '6aae7356000000001001e522': '成都植物园',
    '699da779000000002801fc1f': '成都植物园', '68c79cff000000001b023743': '待核实',
    '68c5871c000000001d03444b': '成都植物园', '68aead44000000001b037507': '成都植物园',
    '6ae979630000000016030789': '待核实', '69a65b350000000022023600': '待核实',
    '6ab3e84e0000000013019d3d': '成都植物园', '68bea7a2000000001d00b0de': '成都植物园',
    '6b0598b4000000002a02d7c5': '待核实', '689b4087000000001d0181c6': '待核实',
    '6ac4d6e60000000018011622': '成都植物园', '69f086bc000000003503aff5': '待核实',
    '696106b1000000000c037d40': '成都植物园', '6acba9b0000000000b005b56': '待核实',
    '6b01931c000000001603e5bc': '上海植物园', '69e050ac0000000023024acf': '成都植物园',
    '6aa526c70000000025036d5b': '成都植物园', '6af910de000000002b002a30': '成都植物园',
    '6ab6af35000000001c01dcba': '成都植物园', '6ae3134b000000001f037c30': '待核实',
    '6b0374ee000000002a010be3': '待核实', '6af867d9000000002a02da0a': '国家植物园(原北京植物园)',
    '6ae2d43d000000000203497d': '成都植物园', '6b057612000000002b000eb0': '待核实',
    '6b018afb0000000025008704': '待核实', '6acb78f7000000001a032770': '汶川野生植物避难所',
    '6ad597840000000027037165': '成都植物园', '69c0c7fb0000000020038035': '成都植物园',
}

# 以老年群体或适老服务为主题的笔记（正文本身即有效数据）
NOTE_REASON = {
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
    '69c0c7fb0000000020038035': '老年人可坐观光车直达山顶、含餐食',
}

# 评论层面逐条人工判定：只保留真的讲到老年群体/适老服务的评论
KEEP = [
    (r'观光车到山顶', '代步接驳'),
    (r'坐着休息的地方', '休息设施咨询'),
    (r'这里台阶多吗', '台阶通行咨询'),
    (r'70岁爹', '明确长辈年龄'),
    (r'推婴儿车方便进去', '推车通行'),
    (r'可以推婴儿车吗', '推车通行'),
    (r'小木屋里面坐着休息', '休息设施'),
    (r'^台阶多吗$', '台阶通行咨询'),
    (r'很多指示牌', '标识寻路'),
    (r'指示牌上就有大草坪', '标识寻路'),
    (r'全程可推车', '推车通行'),
    (r'让老年人先走', '老年群体'),
    (r'想周末带老人去', '长辈同行＋代步'),
    (r'大门口游客中心', '轮椅租赁答复'),
    (r'可租可货拉拉', '轮椅租赁答复'),
    (r'^有$', '轮椅租赁答复', '6ab6af35000000001c01dcba'),
    (r'老头老太', '老年群体'),
    (r'^能停 但一般', '接驳停靠答复'),
    (r'吃饭也有 就在牡丹旁边', '园内餐食答复'),
    (r'停了之后再上车', '接驳车费咨询'),
    (r'^回复 逃避 : 不会$', '接驳车费答复'),
    (r'吃饭是在哪里呀', '园内餐食咨询'),
    (r'看牡丹的广场', '园内餐食答复'),
]
SPAM = re.compile(r'加我为好友|取消关注|给我发一个好友请求')


def norm_date(v):
    m = re.search(r'(20\d{2})[/-](\d{1,2})[/-](\d{1,2})', str(v or ''))
    if not m:
        return ''
    try:
        return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3))).strftime('%Y-%m-%d')
    except ValueError:
        return ''


def main():
    notes = {n['小红书笔记ID']: n for n in
             csv.DictReader((SRC / '笔记.csv').open(encoding='utf-8-sig', newline=''))}
    rows = list(csv.DictReader((SRC / '评论.csv').open(encoding='utf-8-sig', newline='')))

    # 一、笔记主题作为数据行
    note_rows = []
    for nid, reason in NOTE_REASON.items():
        n = notes[nid]
        body = re.sub(r'\n{2,}', '\n', (n.get('正文内容') or '').strip())
        title = (n.get('标题') or '').strip()
        note_rows.append({'content': (title + '\n' + body).strip() if body else title,
                          'publish_date': norm_date(n.get('发布时间')), 'platform': 'xiaohongshu',
                          'spot_name': SPOT.get(nid, '待核实'),
                          'url': 'https://www.xiaohongshu.com/explore/' + nid,
                          'row_type': '笔记主题', 'why': reason, 'note_id': nid})

    # 二、评论逐条判定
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
        if SPAM.search(text):
            spam += 1
            continue
        nid = r['小红书笔记ID']
        cleaned.append({'content': text, 'publish_date': norm_date(r.get('发布时间')),
                        'platform': 'xiaohongshu', 'spot_name': SPOT.get(nid, '待核实'),
                        'url': 'https://www.xiaohongshu.com/explore/' + nid,
                        'note_id': nid, 'row_type': '评论'})

    comment_rows = []
    for rec in cleaned:
        for rule in KEEP:
            pattern, why = rule[0], rule[1]
            scoped = rule[2] if len(rule) > 2 else None
            if scoped and rec['note_id'] != scoped:
                continue
            if re.search(pattern, rec['content']):
                comment_rows.append({**rec, 'why': why})
                break

    batch = note_rows + comment_rows

    OUT.mkdir(exist_ok=False)
    with (OUT / 'batch2_valid.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIVE)
        w.writeheader()
        for r in batch:
            w.writerow({k: r[k] for k in FIVE})
    with (OUT / 'batch2_valid_audit.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIVE + ['row_type', 'why', 'note_id'])
        w.writeheader()
        for r in batch:
            w.writerow({**{k: r[k] for k in FIVE}, **{k: r[k] for k in ('row_type', 'why', 'note_id')}})

    prev = list(csv.DictReader(PREV_VALID.open(encoding='utf-8-sig', newline='')))
    combined, seenk, added = [], set(), 0
    for r in prev + [{k: r[k] for k in FIVE} for r in batch]:
        k = (r['platform'], r['spot_name'], r['content'])
        if k in seenk:
            continue
        seenk.add(k)
        if len(combined) >= len(prev):
            added += 1
        combined.append({k2: r.get(k2, '') for k2 in FIVE})
    with (OUT / 'merged_valid_all.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIVE)
        w.writeheader()
        w.writerows(combined)

    report = {
        'source': str(SRC), 'exported_at': datetime.now().isoformat(timespec='seconds'),
        '口径': '笔记主题（正文）与评论同等作为数据；评论仍须真的讲到老年群体或适老服务，纯寒暄与误匹配剔除',
        'batch2': {'input_rows': len(rows), 'blank_removed': blank, 'duplicate_removed': dup,
                   'spam_removed': spam, 'clean_rows': len(cleaned),
                   'note_theme_rows': len(note_rows), 'comment_rows': len(comment_rows),
                   'total_valid': len(batch)},
        'merged': {'previous_valid': len(prev), 'new_valid_added': added, 'total_valid': len(combined)},
        'files': {
            'merged_valid_all.csv': f'{len(combined)} 条，合并全部有效数据，五字段',
            'batch2_valid.csv': f'{len(batch)} 条，本批有效（笔记主题{len(note_rows)}＋评论{len(comment_rows)}）',
            'batch2_valid_audit.csv': '含行类型（笔记主题/评论）、保留理由、笔记ID',
        },
        'caveats': [
            '评论正文与笔记正文、原文件均一字未改。',
            '日期按原值规范化保留，未因日期异常排除记录。',
            '园区归属未明示者标记“待核实”，仍保留。',
            '笔记主题行的content为“标题＋正文”，url为笔记链接，非单条评论永久链接。',
            '未导出作者昵称与分享令牌。',
        ],
    }
    (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'output_directory': str(OUT), 'batch2': report['batch2'],
                      'merged': report['merged'], 'files': report['files']}, ensure_ascii=False, indent=2))
    print('\n=== 本批%d条（笔记主题%d＋评论%d）===' % (len(batch), len(note_rows), len(comment_rows)))
    for i, r in enumerate(batch, 1):
        print('%2d. [%s|%s] %s' % (i, r['row_type'], r['why'], r['content'][:58].replace('\n', ' ')))


if __name__ == '__main__':
    main()
