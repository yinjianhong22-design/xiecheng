# -*- coding: utf-8 -*-
"""按人工逐条判定导出最终有效数据：只新建文件，不改动任何原始 CSV 与评论正文。"""
import csv
import json
from pathlib import Path
from datetime import datetime

ROOT = Path(r'D:\coding\test 12\botanical_scraper\output')
AGED = ROOT / 'merged_final_20261127_220103' / 'comments.aged.csv'
AUDIT = ROOT / 'audit_candidates_20261127_220440' / 'audit_candidates.csv'
OUT = ROOT / ('final_valid_' + datetime.now().strftime('%Y%m%d_%H%M%S'))
FIELDS = ['content', 'publish_date', 'platform', 'spot_name', 'url']

# 存疑110条中判定“不沾边/无效”的序号及理由
EXCLUDED = {
    1: '文学化叙述（园丁与儿童），无老年群体或适老服务',
    5: '儿童随父亲游玩，无老年群体与服务议题',
    13: '“美少女妈妈们/爸爸们”指年轻父母，非老年群体',
    16: '仅儿童走不动，无服务议题',
    22: '夜间光线导致看不清花，非视觉可读性或适老服务',
    30: '儿童口吻称呼“妈妈”，无老年群体',
    35: '“鸭子妈妈”指动物，关键词误匹配',
    40: '萤火虫本身昏暗，非观看设施问题',
    45: '玻璃隔窗导致看不清动物，属展示维护问题',
    46: '“人多走不动”指拥挤，非行动能力',
    49: '铁丝网导致看不清动物，属展示问题',
    51: '照片卡片尺寸问题，与适老服务无关',
    52: '“费爸妈”指年轻父母育儿负担',
    53: '玻璃脏导致看不清，属维护问题',
    54: '水雾导致看不清，属维护问题',
    62: '“走不动”指孩子被萌宠吸引舍不得走，非体力',
    63: '“老母亲”为作者自称，非老年群体',
    65: '“巧克力的妈妈”指可可，误匹配',
    66: '儿童口吻叙述，父母为年轻父母',
    75: '“做巧克力的妈妈。可可”误匹配',
    81: '雨天看不清，属天气与展示问题',
    87: '仅儿童走不动，无服务议题',
    92: '夜场看不清树木，属光线与展示问题',
    93: '昏暗看不清植物，属光线问题',
    96: '“母亲节半价”为节日促销，非老年优待',
    99: '“走不动”指孩子在灯光秀处玩耍，非体力',
    102: '“工作人员眼睛看不清”指员工，非游客',
    103: '光线暗看不清植物，属光线问题',
    104: '夜场看不清植物，属光线问题',
    105: '夜景看不清，属光线问题',
    107: '夜场看不清，属光线问题',
    109: '仅儿童走不动，无服务议题',
    110: '“爸爸妈妈们”指随行年轻父母，非老年群体',
}


def main():
    with AGED.open(encoding='utf-8-sig', newline='') as f:
        aged = list(csv.DictReader(f))
    with AUDIT.open(encoding='utf-8-sig', newline='') as f:
        audit = list(csv.DictReader(f))
    assert len(aged) == 3009 and len(audit) == 3009

    uncertain_rows = [(i, r) for i, r in enumerate(audit, 1) if r['audit_tier'] == '存疑']
    assert len(uncertain_rows) == 110

    decisions = []
    uncertain_pass = []
    for position, (global_idx, row) in enumerate(uncertain_rows, 1):
        ok = position not in EXCLUDED   # EXCLUDED 的序号对应存疑子集内的第几条
        decisions.append({
            'position': position, 'global_row': global_idx,
            'decision': '沾边_有效' if ok else '不沾边_剔除',
            'reason': '涉及长辈同行/行动负担/代步接驳/座椅休息/标识寻路/字迹可读/票务障碍等任一维度'
                      if ok else EXCLUDED[position],
            'content': row['content'], 'platform': row['platform'],
            'spot_name': row['spot_name'], 'publish_date': row['publish_date'], 'url': row['url'],
        })
        if ok:
            uncertain_pass.append(row)

    by_key = {}
    for r in audit:
        by_key[(r['platform'], r['spot_name'], r['content'])] = r
    pass_keys = {(r['platform'], r['spot_name'], r['content']) for r in uncertain_pass}

    valid, strict = [], []
    for r in aged:
        k = (r['platform'], r['spot_name'], r['content'])
        a = by_key[k]
        if a['audit_tier'] in ('有效', '相关') or k in pass_keys:
            valid.append(r)
        if a['audit_tier'] == '有效':
            strict.append(r)
    excluded = [r for r in aged
                if by_key[(r['platform'], r['spot_name'], r['content'])]['audit_tier'] == '存疑'
                and (r['platform'], r['spot_name'], r['content']) not in pass_keys]

    OUT.mkdir(exist_ok=False)

    def save(name, rows, extra=()):
        fields = FIELDS + list(extra)
        with (OUT / name).open('x', encoding='utf-8-sig', newline='') as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            for r in rows:
                w.writerow({**{k: r.get(k, '') for k in FIELDS},
                            **{k: r.get(k, '') for k in extra}})

    save('comments.csv', valid)                       # 宽口径有效数据
    save('strict_valid.csv', strict)                  # 明确有效子集
    save('excluded.csv', excluded)                    # 剔除项，保留复核
    with (OUT / 'review_decisions.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['position', 'global_row', 'decision', 'reason', 'platform',
                                          'spot_name', 'publish_date', 'content', 'url'])
        w.writeheader()
        w.writerows(decisions)

    assert len(excluded) == 33, f'应剔除33条，实际{len(excluded)}'
    assert len(valid) == 3009 - 33, len(valid)

    report = {
        'source_candidates': 3009,
        'exported_at': datetime.now().isoformat(timespec='seconds'),
        '口径': {
            '宽口径有效（建议作主分析集）': len(valid),
            '明确有效（严格子集）': len(strict),
            '适老服务相关（需语义弱）': sum(1 for r in audit if r['audit_tier'] == '相关'),
            '存疑经人工判定沾边并纳入': len(uncertain_pass),
            '存疑判定不沾边已剔除': len(excluded),
        },
        'files': {
            'comments.csv': f'{len(valid)} 条，五字段，主分析集',
            'strict_valid.csv': f'{len(strict)} 条，五字段，明确有效子集',
            'excluded.csv': f'{len(excluded)} 条，剔除项供复核',
            'review_decisions.csv': '存疑110条逐条判定与理由',
        },
        'caveats': [
            '评论正文与原始 CSV 一字未改，仅做筛选标记。',
            '“明确有效”= 明确老年群体/年龄数字/无障碍设施/票务障碍/与父母长辈同行。',
            '“适老服务相关”多为代步接驳、座椅休息、标识寻路等议题，语义强度低于明确有效。',
            '小红书日期异常（508条）仍在 date_issues.json，未用于时间分析。',
            '评论采集均以“无更多可见正文”或中断结束，不代表平台全量。',
        ],
    }
    (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'output_directory': str(OUT), '口径': report['口径'],
                      'files': report['files']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
