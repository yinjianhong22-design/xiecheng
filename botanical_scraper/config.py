# -*- coding: utf-8 -*-
"""采集配置。"""
from pathlib import Path

SPOT_NAME = "厦门园林植物园"
SPOT_ALIASES = (SPOT_NAME, "厦门植物园")
DELAY_MIN = 3.0
DELAY_MAX = 5.0

AGED_KEYWORDS = [
    "老人", "老年", "长者", "长辈", "高龄", "年迈", "年长", "银发", "退休", "老伴",
    "爸妈", "父母", "父亲", "母亲", "爸爸", "妈妈", "老爸", "老妈", "公婆", "岳父", "岳母",
    "爷爷", "奶奶", "外公", "外婆", "姥姥", "姥爷", "祖父", "祖母", "老两口", "老俩口",
    "六旬", "七旬", "八旬", "九旬", "年过六十", "年过七十", "年过八十", "年过九十",
    "适老", "敬老", "助老", "养老", "老年卡", "敬老卡", "老年证", "优待证",
    "轮椅", "无障碍", "拐杖", "助行器", "扶手", "坡道", "坡太陡", "坡很陡", "坡度大",
    "台阶多", "台阶太高", "楼梯太多", "行动不便", "腿脚不便", "腿脚不好", "膝盖不好",
    "走不动", "走不远", "走得累", "走得好累", "走路累", "走路很累", "爬不动", "体力不支",
    "观光车", "游览车", "电瓶车", "摆渡车", "接驳车", "代步车", "扶梯", "电梯",
    "休息座椅", "休息椅", "休息凳", "休息长椅", "休息区", "休憩", "座椅", "长椅", "遮阳棚", "遮雨棚",
    "无障碍厕所", "无障碍卫生间", "第三卫生间", "蹲厕", "坐便", "坐厕", "紧急呼叫", "急救点", "医务室",
    "看不清", "字太小", "字体太小", "字号太小", "大字版", "语音导览", "语音讲解",
    "标识不清", "指示不清", "指示牌不清", "找不到路", "指路不清",
    "不会预约", "不会操作", "不会扫码", "不会买票", "不会用手机", "手机买票", "手机购票",
    "人工窗口", "人工售票", "人工服务", "线下购票", "现场购票", "纸质票", "纸质地图", "现金购票",
]
AGED_PATTERNS = [
    r"(?<!\d)(?:[6-9]\d|1[01]\d|120)\s*(?:周岁|岁)",
    r"[六七八九]十[一二三四五六七八九]?\s*(?:周岁|岁)",
    r"(?:六七|七八|八九)十\s*(?:周岁|岁)",
]
CSV_FIELDS = ["content", "publish_date", "platform", "spot_name", "url"]
BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"
RAW_CSV = OUTPUT_DIR / "raw_comments.csv"
AGED_CSV = OUTPUT_DIR / "aged_related.csv"
CHECKPOINT_FILE = OUTPUT_DIR / "checkpoint.json"

PLATFORMS = {
    "ctrip": {"daily_limit": None, "domains": ("ctrip.com",)},
    "mafengwo": {"daily_limit": 2000, "domains": ("mafengwo.cn",)},
    "baidu_map": {"daily_limit": 2000, "domains": ("map.baidu.com",)},
    "amap": {"daily_limit": 2000, "domains": ("amap.com",)},
    "dianping": {"daily_limit": 500, "domains": ("dianping.com",)},
}

# 仅匹配评论正文；不使用整张评论卡片作为兜底。
PLATFORM_SELECTORS = {
    "ctrip": {
        "comment_body": ".commentDetail, .comment_detail, [class*='comment-content'], [class*='review-content']",
        "comment_tab": ("用户点评", "用户评价", "点评", "评论"),
        "comment_card": ".commentItem, .comment-item, .review-item",
        "publish_date": ".commentTime, .comment-time, .publish-time, .comment-date, time[datetime], time",
        "review_link": "a[href*='/review/'], a[href*='/comment/'], a[href*='commentId=']",
    },
    "mafengwo": {
        "comment_body": ".rev-txt, .comment-txt, [class*='review-content'], [class*='comment-content']",
        "comment_tab": ("蜂蜂点评", "点评", "评论"),
        "comment_card": ".rev-item, .comment-item, .review-item",
        "publish_date": ".time, .rev-time, .publish-time, time",
        "review_link": "a[href*='/comment/'], a[href*='/review/']",
    },
    "baidu_map": {
        "comment_body": ".comment-text, .comment-content, .comment-desc, [class*='review-content']",
        "comment_tab": ("评价", "评论", "点评"),
        "comment_card": ".comment-item, .review-item, .comment-list-item",
        "publish_date": ".comment-date, .comment-time, .publish-time, time",
        "review_link": "a[href*='comment_id='], a[href*='/review/']",
    },
    "amap": {
        "comment_body": ".comment-content, .comment-text, .review-content, .eval-content",
        "comment_tab": ("用户评价", "评价", "评论", "点评"),
        "comment_card": ".comment-item, .review-item, .eval-item",
        "publish_date": ".comment-date, .comment-time, .eval-time, time",
        "review_link": "a[href*='/review/'], a[href*='comment_id=']",
    },
    "dianping": {
        "comment_body": ".review-words, .review-words-bd, .review-content",
        "comment_tab": ("全部评价", "网友点评", "评价", "点评"),
        "comment_card": ".review-item, .reviews-items > ul > li, .review-list > li",
        "publish_date": ".time, .review-time, time",
        "review_link": "a[href*='/review/']",
    },
}
