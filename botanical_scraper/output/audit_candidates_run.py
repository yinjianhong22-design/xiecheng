# -*- coding: utf-8 -*-
"""候选有效性初审：只生成新的审计文件，不改动任何原 CSV 与评论正文。

分级口径（对应用户既定标准“涉及老年群体或适老化服务的评论均为有效数据”）：
  有效   —— 明确出现老年群体/长辈同行/年龄数字，或明确的无障碍与适老服务障碍
  相关   —— 代步接驳、休息座椅、标识寻路、步行坡道台阶等适老服务议题，但无老年群体明确表述
  存疑   —— 关键词命中但语义含混（亲子语境、疲劳表述等），需人工确认
  无效   —— 关键词误匹配（口语、商品名、儿童语境等）
"""
import csv
import json
import re
from pathlib import Path
from datetime import datetime

ROOT = Path(r'D:\coding\test 12\botanical_scraper\output')
SRC = ROOT / 'merged_final_20261127_220103' / 'comments.aged.csv'
OUT = ROOT / ('audit_candidates_' + datetime.now().strftime('%Y%m%d_%H%M%S'))

ELDERLY = ['老人', '老年人', '老年', '长者', '长辈', '高龄', '年迈', '年长', '银发', '退休', '老伴',
           '公婆', '岳父', '岳母', '爷爷', '奶奶', '外公', '外婆', '姥姥', '姥爷', '祖父', '祖母',
           '老两口', '老俩口', '六旬', '七旬', '八旬', '九旬',
           '年过六十', '年过七十', '年过八十', '年过九十',
           '老年卡', '敬老卡', '老年证', '优待证', '适老', '敬老', '助老', '养老']
PARENTS = ['爸妈', '父母', '父亲', '母亲', '爸爸', '妈妈', '老爸', '老妈']
ACCESS = ['轮椅', '无障碍', '拐杖', '助行器', '扶手', '坡道', '坐便', '坐厕', '蹲厕',
          '第三卫生间', '无障碍厕所', '无障碍卫生间', '紧急呼叫', '急救点', '医务室',
          '大字版', '字太小', '字体太小', '字号太小', '语音导览', '语音讲解']
TICKET_STRONG = ['不会预约', '不会操作', '不会扫码', '不会买票', '不会用手机', '人工窗口',
                 '人工售票', '人工服务', '现金购票', '纸质票', '纸质地图']
TICKET_NEUTRAL = ['手机买票', '手机购票', '线下购票', '现场购票']
TRANSPORT = ['观光车', '游览车', '电瓶车', '摆渡车', '接驳车', '代步车', '扶梯', '电梯']
SEAT = ['休息座椅', '休息椅', '休息凳', '休息长椅', '休息区', '休憩', '座椅', '长椅', '遮阳棚', '遮雨棚']
SIGN = ['标识不清', '指示不清', '指示牌不清', '找不到路', '指路不清']
FATIGUE = ['走不动', '走不远', '走得累', '走得好累', '走路累', '走路很累', '爬不动', '体力不支',
           '台阶多', '台阶太高', '楼梯太多', '坡太陡', '坡很陡', '坡度大',
           '腿脚不便', '腿脚不好', '膝盖不好', '行动不便']
CHILD = ['孩子', '小孩', '小朋友', '宝宝', '娃', '儿子', '女儿', '儿童', '亲子', '幼儿园', '小学', '婴儿', '孙子', '孙女']
SLANG = ['妈的', '妈呀', '妈耶', '奶盖', '牛奶', '酸奶', '奶茶', '奶昔', '马奶', '羊奶', '奶油']
AGE_RE = re.compile(r'(?<!\d)(?:[6-9]\d|1[01]\d|120)\s*(?:周岁|岁)'
                    r'|[六七八九]十[一二三四五六七八九]?\s*(?:周岁|岁)'
                    r'|(?:六七|七八|八九)十\s*(?:周岁|岁)')


def hits(text, terms):
    return [t for t in terms if t in text]


def classify(text):
    if not text.strip():
        return '无效', '空正文', []
    elderly = hits(text, ELDERLY)
    age_num = bool(AGE_RE.search(text))
    access = hits(text, ACCESS)
    parent = hits(text, PARENTS)
    ticket_s = hits(text, TICKET_STRONG)
    ticket_n = hits(text, TICKET_NEUTRAL)
    transport = hits(text, TRANSPORT)
    seat = hits(text, SEAT)
    sign = hits(text, SIGN)
    fatigue = hits(text, FATIGUE)
    child = hits(text, CHILD)
    slang = hits(text, SLANG)
    all_hits = elderly + access + parent + ticket_s + ticket_n + transport + seat + sign + fatigue + slang

    if slang and not (elderly or access or age_num):
        return '无效', f'口语或商品名误匹配（{"、".join(slang)}）', all_hits
    if elderly or age_num or access:
        why = []
        if elderly or age_num:
            why.append('出现老年群体/年龄表述')
        if access:
            why.append('出现无障碍或适老设施表述')
        return '有效', '；'.join(why), all_hits
    if ticket_s:
        return '有效', f'数字/人工票务障碍，属适老服务议题（{"、".join(ticket_s)}）', all_hits
    if parent:
        return ('存疑' if child else '有效',
                '亲子语境中的年轻父母，需人工确认' if child else '与父母长辈同行相关',
                all_hits)
    if fatigue:
        if child:
            return '存疑', '疲劳/通行表述出现在儿童语境，需人工确认', all_hits
        return '相关', f'步行/坡道/台阶负担，属通行适老议题（{"、".join(fatigue)}），无老年群体明确表述', all_hits
    if transport:
        return '相关', f'代步/接驳服务讨论（{"、".join(transport)}），属适老服务议题，无老年群体明确表述', all_hits
    if seat:
        return '相关', '休息/座椅/遮阴服务讨论', all_hits
    if sign:
        return '相关', '标识/寻路问题，属适老服务议题', all_hits
    if ticket_n:
        return '相关', '票务方式讨论', all_hits
    return '存疑', '关键词命中但语义需人工确认', all_hits


def main():
    with SRC.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    out_rows = []
    tally = {}
    for r in rows:
        tier, reason, hs = classify(r['content'])
        tally[tier] = tally.get(tier, 0) + 1
        out_rows.append({**r, 'audit_tier': tier, 'audit_reason': reason, 'hit_terms': '、'.join(hs)})
    OUT.mkdir(exist_ok=False)
    fields = ['content', 'publish_date', 'platform', 'spot_name', 'url', 'audit_tier', 'audit_reason', 'hit_terms']
    with (OUT / 'audit_candidates.csv').open('x', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(out_rows)
    # 平台交叉
    cross = {}
    for r in out_rows:
        cross.setdefault(r['platform'], {}).setdefault(r['audit_tier'], 0)
        cross[r['platform']][r['audit_tier']] += 1
    report = {
        'source': str(SRC),
        'audited_at': datetime.now().isoformat(timespec='seconds'),
        'total': len(out_rows),
        'tier_counts': tally,
        'tier_by_platform': cross,
        'usable_strict_valid': tally.get('有效', 0),
        'usable_with_related': tally.get('有效', 0) + tally.get('相关', 0),
        'rules': {
            '有效': '明确老年群体/年龄数字/无障碍设施；或明确数字与人工票务障碍；或与父母长辈同行',
            '相关': '代步接驳、休息座椅、标识寻路、票务方式、步行坡道台阶等适老服务议题，无老年群体明确表述',
            '存疑': '亲子语境的年轻父母、儿童语境的疲劳表述、或命中词义含混，需人工确认',
            '无效': '口语（妈的等）、商品名（奶茶/奶盖等）、空正文等误匹配',
        },
        'caveats': [
            '本文件为审计产物，原始五字段 CSV 与评论正文一字未改。',
            '“相关”层按既定标准（涉及适老化服务即有效）可计入有效，但语义强度低于“有效”层。',
            '规则分级是机器初审，不替代逐条人工核读；存疑层必须人工复核。',
            '“3000条有效”目标仅在候选口径达到，未经审计的候选不能当作最终有效数据。',
        ],
    }
    (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    # 样例，供人工抽查
    samples = {}
    for r in out_rows:
        samples.setdefault(r['audit_tier'], [])
        if len(samples[r['audit_tier']]) < 6:
            samples[r['audit_tier']].append({'content': r['content'][:90], 'reason': r['audit_reason']})
    print(json.dumps({'output_directory': str(OUT), 'tier_counts': tally,
                      'tier_by_platform': cross, 'samples': samples}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
