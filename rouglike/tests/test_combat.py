# -*- coding: utf-8 -*-
"""战斗数值与防御机制测试。"""

import random
import unittest

from game import Game
from game.config import MAX_DEPTH
from game.core.entities import Monster
from game.systems import combat


class CombatRulesTest(unittest.TestCase):
    def test_roll_hit_bounds_and_crit(self):
        rng = random.Random(0)
        for _ in range(100):
            dmg, crit = combat.roll_hit(10, 2, rng)
            self.assertGreaterEqual(dmg, 1)
            self.assertFalse(crit)
        crits = 0
        for _ in range(200):
            _, crit = combat.roll_hit(10, 2, rng, crit=100)
            crits += crit
        self.assertGreater(crits, 100)

    def test_damage_types_and_resistances(self):
        rng = random.Random(2)
        # 真实伤害无视防御与抗性
        true_dmg, _ = combat.roll_hit(20, 10, rng, dmg_type='true', resist=80)
        normal_dmg, _ = combat.roll_hit(20, 10, rng, dmg_type='physical', resist=80)
        self.assertGreater(true_dmg, normal_dmg)
        # 物理抗性降低伤害
        r1 = sum(combat.roll_hit(20, 0, rng, resist=0)[0] for _ in range(50))
        r2 = sum(combat.roll_hit(20, 0, rng, resist=50)[0] for _ in range(50))
        self.assertLess(r2, r1)
        # 元素抗性只作用于元素伤害
        e1 = sum(combat.roll_hit(20, 0, rng, dmg_type='magic', elem_res=50, elemental=True)[0]
                 for _ in range(50))
        e2 = sum(combat.roll_hit(20, 0, rng, dmg_type='magic', elem_res=50, elemental=False)[0]
                 for _ in range(50))
        self.assertLess(e1, e2)
        # 折射: 距离越远伤害越低
        far = sum(combat.roll_hit(20, 0, rng, dmg_type='magic', refract=15, distance=5)[0]
                  for _ in range(50))
        near = sum(combat.roll_hit(20, 0, rng, dmg_type='magic', refract=15, distance=1)[0]
                   for _ in range(50))
        self.assertLess(far, near)
        # 暴击伤害减免: 降低暴击的额外倍率
        c1 = sum(combat.roll_hit(20, 0, rng, crit=100, crit_mult=60, crit_res=0)[0]
                 for _ in range(40))
        c2 = sum(combat.roll_hit(20, 0, rng, crit=100, crit_mult=60, crit_res=60)[0]
                 for _ in range(40))
        self.assertGreater(c1, c2)

    def test_damage_reduce_cap(self):
        rng = random.Random(1)
        for _ in range(50):
            dmg, mp, absorbed = combat.monster_damage(20, 0, rng, dmg_reduce=90)
            self.assertLessEqual(dmg, 5)  # 上限 75% 减伤
            self.assertEqual(absorbed, 0)

    def test_mana_shield_absorbs_with_mana(self):
        g = Game(seed=5)
        p = g.player
        p.mods['df'] = -100           # 防御压到最低 1
        p.strength = 200
        p.intellect = 200
        p.hp = p.max_hp
        p.mp = 300
        m = Monster(0, 0, '木桩', 'o', 'yellow', 999, 999, 21, 0, 1)
        g.monsters = [m]
        p.mods['mana_shield'] = 40
        g._monster_attack(m)
        loss = p.max_hp - p.hp
        self.assertGreater(loss, 0)
        self.assertLess(loss, 22)     # 40% 伤害被护盾吸收
        self.assertLess(p.mp, 300)
        self.assertEqual(p.mp % 2, 0)

    def test_thorns_reflect(self):
        g = Game(seed=5)
        p = g.player
        p.mods['df'] = -100
        p.hp = p.max_hp
        p.mods['thorns'] = 50
        m = Monster(0, 0, '木桩', 'o', 'yellow', 999, 999, 10, 0, 1)
        g.monsters = [m]
        hp0 = m.hp
        g._monster_attack(m)
        self.assertEqual(m.hp, hp0 - combat.thorns_damage(p.atk, 50, m.df))

    def test_dodge_statistically(self):
        g = Game(seed=6)
        p = g.player
        p.mods['df'] = -100
        p.strength = 500
        p.mods['dodge'] = 60
        m = Monster(0, 0, '木桩', 'o', 'yellow', 999, 999, 10, 0, 1)
        g.monsters = [m]
        dodged = 0
        for _ in range(200):
            p.hp = p.max_hp
            before = p.hp
            g._monster_attack(m)
            if p.hp == before:
                dodged += 1
        self.assertGreater(dodged, 80)
        self.assertLess(dodged, 160)


class LifecycleTest(unittest.TestCase):
    def test_boss_enrages_at_half_hp(self):
        g = Game(seed=8)
        g.new_level(MAX_DEPTH)
        boss = [m for m in g.monsters if m.is_boss][0]
        g.monsters = [boss]
        g.player.strength = 2000
        g.player.hp = g.player.max_hp
        g.player.mods['df'] = 500
        boss.hp = boss.max_hp // 2
        atk_before = boss.atk
        g._monster_attack(boss)
        self.assertTrue(boss.enraged)
        # 魔王的【魔王之心】带 10 点神力增幅: 增益效果 +10% (狂暴 35% → 38.5%)
        enrage_pct = 35 * (100 + boss.divine_amp) / 100
        self.assertEqual(boss.atk, int(atk_before * (1 + enrage_pct / 100)))

    def test_win_by_killing_boss(self):
        g = Game(seed=8)
        g.new_level(MAX_DEPTH)
        boss = [m for m in g.monsters if m.is_boss][0]
        g.monsters = [boss]
        boss.hp = 1
        p = g.player
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = boss.x + dx, boss.y + dy
            if 0 <= nx < len(g.grid[0]) and 0 <= ny < len(g.grid) and g.grid[ny][nx] == '.' and (nx, ny) != g.merchant:
                p.x, p.y = nx, ny
                key = {(1, 0): 'a', (-1, 0): 'd', (0, 1): 'w', (0, -1): 's'}[(dx, dy)]
                break
        g.step(key)
        self.assertEqual(g.status, 'won')
        self.assertIn('赢得了胜利', g.build_screen(end='won'))

    def test_death(self):
        g = Game(seed=9)
        p = g.player
        p.hp = 1
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = p.x + dx, p.y + dy
            if g.grid[ny][nx] != '#' and (nx, ny) != g.merchant:
                g.monsters = [Monster(nx, ny, '兽人', 'o', 'yellow', 999, 999, 99, 0, 1, aggro=True)]
                key = {(1, 0): 'd', (-1, 0): 'a', (0, 1): 's', (0, -1): 'w'}[(dx, dy)]
                break
        g.step(key)
        self.assertEqual(g.status, 'dead')
        self.assertIn('你倒在了地牢', g.build_screen(end='dead'))

    def test_quit_key(self):
        from game.game import QUIT_KEY
        g = Game(seed=10)
        # 单独的 q 不再退出 (避免误触), 只提示; 退出需要 Ctrl+Q
        self.assertEqual(g.step('q'), 'running')
        self.assertIn('Ctrl+Q', g.messages[-1][0])
        self.assertEqual(g.step(QUIT_KEY), 'quit')
        # 在覆盖面板中 Ctrl+Q 同样可以退出
        g2 = Game(seed=10)
        g2.step('c')
        self.assertEqual(g2.overlay['type'], 'character')
        self.assertEqual(g2.step(QUIT_KEY), 'quit')


if __name__ == '__main__':
    unittest.main()
