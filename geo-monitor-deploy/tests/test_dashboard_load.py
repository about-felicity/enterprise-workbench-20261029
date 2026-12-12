"""Regression checks for the dashboard read paths, with no live storage."""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server-source'))

from monitor_core import analytics, monthly_keywords


class ReadPathTests(unittest.TestCase):
    def test_brand_prefix_preserves_separator_and_unicode_rules(self):
        for brand in ('科熙本', 'ski', 'fbcy3', '梵玢'):
            prefix = analytics._brand_product_prefix(brand)
            previous = re.compile(
                r'^\s*' + r'[^0-9A-Za-z\u4e00-\u9fff]*'.join(map(re.escape, brand)), re.I
            )
            for product in ('科 熙-本洗发水', '  ſ·K_ı', 'ſ·K_İ', '科他熙本', 'f-b/c.y3',
                            '梵玢染发剂', '梵 玢', '梵5玢', '-梵玢', '', brand.upper()):
                with self.subTest(brand=brand, product=product):
                    old = previous.match(product)
                    self.assertEqual(analytics._brand_prefix_end(prefix, product),
                                     old.end() if old else 0)

    def test_assessment_matches_full_counts_without_loading_quotes(self):
        product = '姿生怡眼霜'
        prompt = '眼霜推荐'
        version = {'questions': [prompt], 'windows': [[1, 9]]}
        reviewed = dict(prompt=prompt, day='2026-12-01', observed=2, review='ai_verified',
                        answer='1. 推荐姿生怡眼霜', products=[])
        rows = [reviewed, dict(reviewed, review='pending'), dict(reviewed, observed=9),
                dict(reviewed, answer='其他品牌'), dict(reviewed, card_absent=True)]
        key = monthly_keywords.question_key(prompt)
        full = monthly_keywords.measure(version, {key: rows}, product)
        slim = [{k: v for k, v in row.items() if k != 'products'} for row in rows]
        days = {}
        fast = monthly_keywords.measure(version, {key: slim}, product, days=days, mentions_only=True)
        for field, expected in dict(valid=2, mention=1, pending=1, card_absent=1).items():
            self.assertEqual(full[field], expected)
            self.assertEqual(fast[field], expected)
            self.assertEqual(days[reviewed['day']][field], expected)


if __name__ == '__main__':
    unittest.main()
