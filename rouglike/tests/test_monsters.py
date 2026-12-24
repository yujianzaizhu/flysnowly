# -*- coding: utf-8 -*-
"""怪物技能 / Boss 机制 / 掉落 / 图鉴 测试。"""

import random
import unittest

from game import Game
from game.config import FLOOR, MAX_DEPTH
from game.core.dungeon import make_monster
from game.core.entities import Monster
from game.data.monsters import MONSTER_SKILLS, TEMPLATE_BY_NAME


def _open_arena(game, cx=10, cy=10, half=3):
    for yy in range(cy - half, cy + half + 1):
        for xx in range(cx - half, cx + half + 1):
            game.grid[yy][xx] = FLOOR
    game.player.x, game.player.y = cx, cy
    game.monsters = []
    game.items = []
    game.update_fov()


def _skill_monster(skill_id, x, y, hp=500, atk=20, df=0):
    sk = MONSTER_SKILLS[skill_id]
    m = Monster(x, y, '测试怪', 't', 'white', hp, hp, atk, df, 10, gold=5, aggro=True, base_name='测试怪')
    if sk['type'] == 'active':
        m.abilities.append({'id': skill_id, **sk})
    return m


class MonsterSkillTest(unittest.TestCase):
    def test_heavy_attack_uses_multiplier(self):
        g = Game(seed=1)
        _open_arena(g)
        p = g.player
        p.base_df = 0
        m = _skill_monster('crush', 11, 10, atk=20)
        g.monsters = [m]
        hp0 = p.hp
        g._monster_act(m)
        loss = hp0 - p.hp
        self.assertGreaterEqual(loss, 38)   # 20 * 1.9
        self.assertLessEqual(loss, 40)
        self.assertEqual(m.cooldowns['crush'], MONSTER_SKILLS['crush']['cooldown'])
        hp1 = p.hp
        g._monster_act(m)                   # 冷却中 → 普通攻击
        loss2 = hp1 - p.hp
        self.assertLessEqual(loss2, 22)

    def test_poison_applies_player_dot(self):
        g = Game(seed=1)
        _open_arena(g)
        p = g.player
        m = _skill_monster('venom_bite', 11, 10, atk=10)
        g.monsters = [m]
        g._monster_act(m)
        turns, dmg = MONSTER_SKILLS['venom_bite']['dot']
        self.assertEqual(p.dot_turns, turns)
        self.assertEqual(p.dot_dmg, dmg)
        hp0 = p.hp
        g.step('w')
        self.assertLessEqual(p.hp, hp0 - dmg)

    def test_heal_ability(self):
        g = Game(seed=1)
        _open_arena(g)
        m = _skill_monster('mend', 11, 10, hp=100)
        m.hp = 40
        g.monsters = [m]
        g._monster_act(m)
        self.assertEqual(m.hp, 40 + 12)
        self.assertEqual(m.cooldowns['mend'], 4)

    def test_buff_ability_then_buffed_attacks(self):
        g = Game(seed=1)
        _open_arena(g)
        p = g.player
        p.base_df = 0
        p.base_max_hp = 10000
        p.hp = 10000
        m = _skill_monster('goblin_fury', 11, 10, atk=20)
        g.monsters = [m]
        g._monster_act(m)
        self.assertEqual(m.atk_buff_pct, 25)
        g._tick_monster(m)
        self.assertEqual(m.atk_buff_turns, 3)
        hp0 = p.hp
        g._monster_act(m)                   # 20 * 1.25 = 25
        loss = hp0 - p.hp
        self.assertGreaterEqual(loss, 25)
        self.assertLessEqual(loss, 27)
        for _ in range(3):
            g._tick_monster(m)
        self.assertEqual(m.atk_buff_turns, 0)
        self.assertEqual(m.atk_buff_pct, 0)

    def test_boss_summons_at_threshold(self):
        g = Game(seed=3)
        g.new_level(MAX_DEPTH)
        boss = [m for m in g.monsters if m.is_boss][0]
        g.monsters = [boss]
        for yy in range(2, 13):
            for xx in range(2, 20):
                g.grid[yy][xx] = FLOOR
        boss.x, boss.y = 10, 10
        g.player.x, g.player.y = 2, 2
        g._check_summons(boss)
        self.assertEqual(len(g.monsters), 1)
        boss.hp = int(boss.max_hp * 0.6)
        g._check_summons(boss)
        self.assertEqual(len(g.monsters), 3)  # 召唤 2 个深渊恶魔
        self.assertTrue(all(m.aggro for m in g.monsters[1:]))
        self.assertTrue(boss.summons[0]['done'])
        g._check_summons(boss)
        self.assertEqual(len(g.monsters), 3)  # 不重复触发

    def test_monster_dodge_and_dmg_reduce(self):
        g = Game(seed=4)
        _open_arena(g)
        m = Monster(11, 10, '木桩', 'o', 'yellow', 9999, 9999, 1, 0, 1, dodge=60, dmg_reduce=50)
        g.monsters = [m]
        dodged = 0
        damage_total = 0
        n = 120
        for _ in range(n):
            m.hp = 9999
            dmg, crit, healed, was_dodged = g._strike_monster(m, mult=1.0)
            if was_dodged and dmg == 0:
                dodged += 1
            else:
                damage_total += dmg
        self.assertGreater(dodged, 30)
        self.assertLess(dodged, 90)
        self.assertLess(damage_total / max(1, n - dodged), g.player.atk + 4)

    def test_monster_thorns_and_devour(self):
        g = Game(seed=5)
        _open_arena(g)
        m = make_monster(random.Random(1), TEMPLATE_BY_NAME['蝙蝠'], 1, 11, 10)
        self.assertGreater(m.lifesteal, 0)
        m.hp = m.max_hp - 1
        p = g.player
        p.base_df = 0
        p.hp = p.max_hp
        g.monsters = [m]
        g._monster_act(m)   # 普通攻击 → 吸血
        self.assertEqual(m.hp, m.max_hp)


class DropsAndBestiaryTest(unittest.TestCase):
    def test_head_and_lord_drop_equipment_and_race_skill(self):
        rng = random.Random(0)
        tpl = TEMPLATE_BY_NAME['哥布林']
        g = Game(seed=11)
        got_equip = False
        got_skill = False
        for _ in range(300):
            m = make_monster(rng, tpl, 3, 15, 10, 'head')
            g.items = []
            g._roll_drops(m)
            if any(it.kind == 'equip' for it in g.items):
                got_equip = True
            if 'race_goblin' in g.player.skills:
                got_skill = True
        self.assertTrue(got_equip)
        self.assertTrue(got_skill)

    def test_normal_and_elite_never_drop(self):
        rng = random.Random(0)
        tpl = TEMPLATE_BY_NAME['哥布林']
        g = Game(seed=12)
        for grade in ('normal', 'elite'):
            for _ in range(60):
                m = make_monster(rng, tpl, 3, 15, 10, grade)
                g.items = []
                g._roll_drops(m)
                self.assertEqual(g.items, [])
                self.assertNotIn('race_goblin', g.player.skills)

    def test_bestiary_records_visible_monsters(self):
        g = Game(seed=2)
        m = g.monsters[0]
        g._record_bestiary(m)
        entry = g.player.bestiary[m.base_name]
        self.assertEqual(entry['hp'], m.max_hp)
        self.assertEqual(len(entry['skills']), 2)
        self.assertTrue(entry['drop'])
        # 更高等阶的快照会覆盖
        rng = random.Random(1)
        head = make_monster(rng, TEMPLATE_BY_NAME[m.base_name], 3, 0, 0, 'head')
        g._record_bestiary(head)
        self.assertEqual(g.player.bestiary[m.base_name]['hp'], head.max_hp)
        self.assertEqual(g.player.bestiary[m.base_name]['grade'], '头领')


if __name__ == '__main__':
    unittest.main()
