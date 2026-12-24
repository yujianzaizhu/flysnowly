# -*- coding: utf-8 -*-
"""升级、转职与技能选择流程测试。"""

import unittest

from game import Game
from game.config import SKILL_REROLL_BASE, exp_for_level
from game.data.classes import CLASSES
from game.data.skills import SKILLS


def _level_player_to(game, lvl):
    """把玩家升到指定等级 (用于跳过前置等级)。"""
    p = game.player
    p.lvl = lvl - 1
    p.exp_next = exp_for_level(lvl - 1)
    p.exp = p.exp_next - 1
    game._gain_exp(1)


class ProgressionTest(unittest.TestCase):
    def test_normal_level_up_raises_two_random_stats(self):
        g = Game(seed=1)
        p = g.player
        before = (p.base_max_hp, p.base_atk, p.base_df, p.base_max_mp)
        p.exp = p.exp_next - 1
        g._gain_exp(1)
        after = (p.base_max_hp, p.base_atk, p.base_df, p.base_max_mp)
        changed = [i for i in range(4) if after[i] != before[i]]
        self.assertEqual(p.lvl, 2)
        self.assertEqual(len(changed), 2)
        self.assertEqual(p.exp_next, exp_for_level(2))

    def test_level_5_promotion_and_skill_reroll(self):
        g = Game(seed=2)
        p = g.player
        _level_player_to(g, 5)
        self.assertEqual(p.lvl, 5)
        self.assertEqual(p.hp, p.max_hp)
        self.assertIsNotNone(g.overlay)
        self.assertEqual(g.overlay['type'], 'class')
        self.assertEqual(len(g.overlay['options']), 3)

        g.step('1')
        self.assertEqual(p.cls, 'warrior')
        self.assertEqual(g.overlay['type'], 'skill')
        self.assertEqual(len(g.overlay['options']), 3)
        for sid in g.overlay['options']:
            self.assertIn(sid, CLASSES['warrior']['skills'])

        # 金币不足时无法重新随机
        p.gold = 0
        g.step('r')
        self.assertEqual(g.overlay['rerolls'], 0)
        self.assertEqual(p.gold, 0)

        # 重新随机逐次涨价
        p.gold = 100
        g.step('r')
        self.assertEqual(g.overlay['rerolls'], 1)
        self.assertEqual(p.gold, 100 - SKILL_REROLL_BASE)
        g.step('r')
        self.assertEqual(p.gold, 100 - SKILL_REROLL_BASE - (SKILL_REROLL_BASE + 10))

        g.step('1')
        self.assertIsNone(g.overlay)
        self.assertEqual(len(p.skills), 1)

    def test_passive_skill_mods_applied(self):
        g = Game(seed=2)
        g._learn_skill('toughness')
        p = g.player
        self.assertEqual(p.mods['hp_pct'], 25)
        self.assertEqual(p.mods['df'], 2)

    def test_promotion_ladder_5_10_15(self):
        g = Game(seed=2)
        p = g.player
        _level_player_to(g, 5)
        g.step('1')  # 战士
        g.step('1')  # 选技能

        _level_player_to(g, 10)
        self.assertEqual(p.lvl, 10)
        self.assertEqual(g.overlay['type'], 'class')
        self.assertEqual(g.overlay['options'], ['berserker', 'paladin'])
        g.step('1')
        self.assertEqual(p.cls, 'berserker')
        self.assertEqual(g.overlay['type'], 'skill')
        g.step('1')
        self.assertEqual(len(p.skills), 2)

        # 15 级: 单分支自动晋升, 直接进入技能选择
        _level_player_to(g, 15)
        self.assertEqual(p.lvl, 15)
        self.assertEqual(p.cls, 'wargod')
        self.assertEqual(g.overlay['type'], 'skill')
        g.step('1')
        self.assertEqual(len(p.skills), 3)
        self.assertIsNone(g.overlay)

    def test_key_level_stats(self):
        g = Game(seed=4)
        p = g.player
        before = (p.base_max_hp, p.base_atk, p.base_df, p.base_max_mp)
        _level_player_to(g, 5)
        self.assertEqual(p.base_max_hp, before[0] + 15)
        self.assertEqual(p.base_atk, before[1] + 3)
        self.assertEqual(p.base_df, before[2] + 1)
        self.assertEqual(p.base_max_mp, before[3] + 6)
        self.assertEqual(p.mp, p.max_mp)


if __name__ == '__main__':
    unittest.main()
