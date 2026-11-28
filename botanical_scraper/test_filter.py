import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from filter import filter_aged
from models import Comment


class AgedFilterTests(unittest.TestCase):
    def check_match(self, text, expected):
        comment = Comment(text, "", "ctrip", "植物园", "https://you.ctrip.com/")
        self.assertEqual(bool(filter_aged([comment])), expected)

    def test_elderly_groups_and_family_names(self):
        for text in ("带公婆出游", "陪岳父岳母散步", "爷爷奶奶很喜欢", "退休后常来", "长者门票免费", "老伴走得慢"):
            with self.subTest(text=text):
                self.check_match(text, True)

    def test_specific_accessibility_and_age_friendly_services(self):
        for text in ("观光车很方便", "摆渡车排队很久", "没有休息座椅", "无障碍厕所不好找", "坡道太陡", "指示牌字体太小",
                     "不会扫码买票", "人工售票窗口态度好", "老年卡可以用", "带父母来很合适", "走不动了", "拐杖借用方便"):
            with self.subTest(text=text):
                self.check_match(text, True)

    def test_age_expressions(self):
        for text in ("带70岁妈妈", "六十岁以上免票", "65周岁游客有优惠", "七旬游客", "年过七十的父亲"):
            with self.subTest(text=text):
                self.check_match(text, True)

    def test_positive_and_negative_feedback_both_count(self):
        self.check_match("无障碍设施完善，老人玩得开心", True)
        self.check_match("没有无障碍设施，老人上不去", True)

    def test_generic_words_do_not_match(self):
        for text in ("植物好看", "大家都喜欢", "小朋友拍照开心", "老师组织来玩", "车很多", "服务不错", "窗口风景好", "花卉品种丰富"):
            with self.subTest(text=text):
                self.check_match(text, False)

    def test_original_text_and_five_columns_are_unchanged(self):
        comment = Comment("带爷爷奶奶来\n观光车很方便", "2026-11-26", "ctrip", "植物园", "https://you.ctrip.com/")
        self.assertEqual(filter_aged([comment]), [comment])
        self.assertEqual(len(comment.to_row()), 5)
        self.assertEqual(comment.content, "带爷爷奶奶来\n观光车很方便")


if __name__ == "__main__":
    unittest.main()
