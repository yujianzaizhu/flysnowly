# -*- coding: utf-8 -*-
"""主动技能效果测试。"""

import unittest

from game import Game
from game.config import FLOOR, WALL
from game.core.entities import Monster


def _open_arena(game, cx=10, cy=10, half=2):
    """在 (cx, cy) 周围挖出空地, 便于不受地形影响地测试技能。"""
    for yy in range(cy - half, cy + half + 1):
        for xx in range(cx - half, cx + half + 1):
            game.grid[yy][xx] = FLOOR
    game.player.x, game.player.y = cx, cy
    game.monsters = []
    game.items = []
    game.update_fov()


def _dummy(x, y, hp=500, atk=1):
    return Monster(x, y, '木桩', 'o', 'yellow', hp, hp, atk, 0, 1)


class SkillTest(unittest.TestCase):
    def test_fireball_hits_nearest_and_fails_without_target(self):
        g = Game(seed=3)
        _open_arena(g)
        g.monsters = [_dummy(12, 10, hp=100)]
        g._learn_skill('fireball')
        mp0, hp0 = g.player.mp, g.monsters[0].hp
        g.step('1')
        self.assertEqual(g.player.mp, mp0 - 8)     # ??? 8 ??
        self.assertLess(g.monsters[0].hp, hp0)

        g.monsters = []
        mp1 = g.player.mp
        g.step('1')
        self.assertEqual(g.player.mp, mp1)  # 没有目标时不消耗法力

    def test_buff_lasts_three_actions(self):
        from game.config import STATUS_TURN_BONUS
        g = Game(seed=3)
        _open_arena(g)
        p = g.player
        base_atk = p.atk
        g._learn_skill('battle_cry')
        g.step('1')
        self.assertGreater(p.atk, base_atk)
        # 基础 3 回合 + STATUS_TURN_BONUS (状态类技能效果延长)
        turns = 3 + STATUS_TURN_BONUS
        self.assertEqual(p.buffs[0]['turns'], turns)
        for _ in range(turns):
            key = 'w' if g.grid[p.y - 1][p.x] != WALL else 's'
            g.step(key)
        self.assertEqual(p.buffs, [])
        self.assertEqual(p.atk, base_atk)

    def test_heal_skill(self):
        g = Game(seed=3)
        _open_arena(g)
        p = g.player
        p.hp = 10
        p.mp = 20
        g._learn_skill('holy_light')
        g.step('1')
        self.assertEqual(p.hp, 10 + int(p.max_hp * 30 / 100))

    def test_poison_blade_applies_dot(self):
        g = Game(seed=3)
        _open_arena(g)
        g.monsters = [_dummy(11, 10)]
        g._learn_skill('poison_blade')
        g.step('1')
        m = g.monsters[0]
        self.assertEqual(m.dot_dmg, 8)
        self.assertGreater(m.dot_turns, 0)
        hp_after_cast = m.hp
        g.step('w')
        g.step('s')
        self.assertLessEqual(m.hp, hp_after_cast - 16)   # 2 回合 × 8 伤害

    def test_frost_nova_stuns_for_one_enemy_turn(self):
        g = Game(seed=3)
        _open_arena(g)
        g.monsters = [_dummy(11, 10, atk=50)]
        g._learn_skill('frost_nova')
        p = g.player
        p.mp = 14
        hp0 = p.hp
        g.step('1')  # 释放回合怪物被冻结, 不能攻击
        self.assertEqual(p.hp, hp0)
        self.assertEqual(g.monsters[0].stun, 0)
        g.step('w')  # 冻结结束后怪物恢复攻击
        self.assertLess(p.hp, hp0)

    def test_nova_skill_requires_targets(self):
        g = Game(seed=3)
        _open_arena(g)
        g._learn_skill('whirlwind')
        p = g.player
        mp0 = p.mp
        g.step('1')
        self.assertEqual(p.mp, mp0)


if __name__ == '__main__':
    unittest.main()
