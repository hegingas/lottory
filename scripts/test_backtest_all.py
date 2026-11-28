#!/usr/bin/env python3
"""backtest_all 随机基线单元测试。

重点锁定按位彩种(PL5/QXC)的基线口径：
- 组合型: 单格出现率 = pick / n
- 快乐八: 每期开 draw_pick 个 → draw_pick / n
- 按位型: 数字在任一位出现 → 1 - (1 - 1/n)^位数
"""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backtest_all import CFG, cell_baselines, cell_prob, z_vs_random


class TestCellBaselines(unittest.TestCase):
    def test_ssq(self):
        p_main, p_sub = cell_baselines(CFG["SSQ"])
        self.assertAlmostEqual(p_main, 6 / 33, places=12)
        self.assertAlmostEqual(p_sub, 1 / 16, places=12)

    def test_dlt(self):
        p_main, p_sub = cell_baselines(CFG["DLT"])
        self.assertAlmostEqual(p_main, 5 / 35, places=12)
        self.assertAlmostEqual(p_sub, 2 / 12, places=12)

    def test_kl8_uses_draw_pick(self):
        p_main, p_sub = cell_baselines(CFG["KL8"])
        self.assertAlmostEqual(p_main, 20 / 80, places=12)
        self.assertIsNone(p_sub)

    def test_pl5_positional(self):
        p_main, p_sub = cell_baselines(CFG["PL5"])
        self.assertAlmostEqual(p_main, 1 - 0.9 ** 5, places=12)
        self.assertIsNone(p_sub)

    def test_qxc_positional_main_and_sub(self):
        p_main, p_sub = cell_baselines(CFG["QXC"])
        self.assertAlmostEqual(p_main, 1 - 0.9 ** 6, places=12)
        self.assertAlmostEqual(p_sub, 1 / 15, places=12)

    def test_positional_baseline_is_not_pick_over_n(self):
        """回归测试：PL5 旧版误用 5/10=50%，正确值约 41.0%。"""
        p_main, _ = cell_baselines(CFG["PL5"])
        self.assertLess(p_main, 0.45)
        self.assertNotAlmostEqual(p_main, 0.5, places=3)


class TestZVSRandom(unittest.TestCase):
    def test_equal_to_expected_is_not_significant(self):
        # 主区 100 格、p=0.5，恰好命中 50；副区为空
        result = z_vs_random(100, 50, 0, 0, 0.5, None)
        rate, z, p, p0 = result
        self.assertAlmostEqual(rate, 0.5, places=12)
        self.assertAlmostEqual(p0, 0.5, places=12)
        self.assertAlmostEqual(z, 0.0, places=12)
        self.assertAlmostEqual(p, 0.5, places=12)

    def test_positional_sub_zone_uses_low_baseline(self):
        # QXC 场景：被杀格主要在后区(15 格, p≈6.7%)，不能按 28% 基线判显著
        result = z_vs_random(77, 10, 347, 44, 1 - 0.9 ** 6, 1 / 15)
        self.assertIsNotNone(result)
        _, z, p, p0 = result
        self.assertLess(p0, 0.2)
        self.assertGreater(p, 0.05)  # 该组合不应显著

    def test_empty_sample_returns_none(self):
        self.assertIsNone(z_vs_random(0, 0, 0, 0, 0.5, None))


if __name__ == "__main__":
    unittest.main()
