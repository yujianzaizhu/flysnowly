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
        p.mods['df'] = -100          # 防御压到最低 1
        p.strength = 100
        p.hp = p.max_hp
        m = _skill_monster('crush', 11, 10, atk=20)
        g.monsters = [m]
        hp0 = p.hp
        g._monster_act(m)
        loss = hp0 - p.hp
        self.assertGreaterEqual(loss, 37)   # 20 * 1.9 - 玩家防御 (最低 1)
        self.assertLessEqual(loss, 40)
        self.assertEqual(m.cooldowns['crush'], MONSTER_SKILLS['crush']['cooldown'])
        hp1 = p.hp
        g._monster_act(m)                   # 冷却中 → 普通攻击
        loss2 = hp1 - p.hp
        self.assertLessEqual(loss2, 21)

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
        p.mods['df'] = -100
        p.mods['hp'] = 10000
        p.hp = p.max_hp
        m = _skill_monster('goblin_fury', 11, 10, atk=20)
        g.monsters = [m]
        g._monster_act(m)
        self.assertEqual(m.atk_buff_pct, 25)
        g._tick_monster(m)
        self.assertEqual(m.atk_buff_turns, 3)
        hp0 = p.hp
        g._monster_act(m)                   # 20 * 1.25 = 25 (减去最低 1 点防御)
        loss = hp0 - p.hp
        self.assertGreaterEqual(loss, 24)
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
        p.mods['df'] = -100
        p.strength = 100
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
        self.assertGreaterEqual(len(entry['skills']), 2)
        for sk in entry['skills']:
            self.assertIn(sk['type'], ('主动', '被动', '特性'))
            self.assertTrue(sk['desc'])
        self.assertTrue(entry['drop'])
        # 更高等阶的快照会覆盖
        rng = random.Random(1)
        head = make_monster(rng, TEMPLATE_BY_NAME[m.base_name], 3, 0, 0, 'head')
        g._record_bestiary(head)
        self.assertEqual(g.player.bestiary[m.base_name]['hp'], head.max_hp)
        self.assertEqual(g.player.bestiary[m.base_name]['grade'], '头领')

    def test_bestiary_shows_skill_descriptions_in_panel(self):
        from game.ui import render, terminal
        from game.ui.text import strip_ansi
        terminal._COLOR = False
        g = Game(seed=2)
        tpl = TEMPLATE_BY_NAME['巨型蜘蛛']
        g._record_bestiary(make_monster(random.Random(1), tpl, 3, 0, 0))
        g.step('b')
        frame = strip_ansi(render.render_screen(g))
        entry = g.player.bestiary['巨型蜘蛛']
        self.assertIn('怪物图鉴', frame)
        for sk in entry['skills']:
            self.assertIn(sk['name'], frame)
            self.assertIn(sk['desc'][:10], frame)

    def test_head_drops_are_announced(self):
        rng = random.Random(0)
        tpl = TEMPLATE_BY_NAME['哥布林']
        g = Game(seed=11)
        got_equip = got_potion = False
        for _ in range(200):
            m = make_monster(rng, tpl, 3, 15, 10, 'head')
            g.items = []
            g.messages.clear()
            g._roll_drops(m)
            for text, _color in g.messages:
                self.assertTrue(text.startswith('【掉落】'), text)
                if '掉落了' in text and '[' in text:
                    got_equip = True
                if '掉落了' in text and ('治疗药水' in text or '法力药水' in text):
                    got_potion = True
        self.assertTrue(got_equip)
        self.assertTrue(got_potion)


class MonsterVarietyTest(unittest.TestCase):
    """怪物多样性: 射程/视野随层数提升, 深层技能, 减益/吸取, 多条命, 亡语, 酸液地形。"""

    def test_attack_range_grows_with_depth(self):
        from game.data.monsters import RANGE_DEPTH_STEP, species_range
        self.assertEqual(species_range('巨型蜘蛛', 1), 2)
        self.assertGreater(species_range('哥布林', RANGE_DEPTH_STEP),
                           species_range('哥布林', 1))
        rng = random.Random(1)
        tpl = TEMPLATE_BY_NAME['哥布林']
        m1 = make_monster(rng, tpl, 1, 0, 0)
        m2 = make_monster(rng, tpl, RANGE_DEPTH_STEP, 0, 0)
        self.assertGreater(m2.attack_range, m1.attack_range)

    def test_ranged_monster_attacks_without_moving(self):
        g = Game(seed=1)
        _open_arena(g)
        p = g.player
        hp0 = p.hp
        m = Monster(p.x + 2, p.y, '投矛手', 'a', 'white', 100, 100, 5, 0, 10, aggro=True,
                    attack_range=2)
        g.monsters = [m]
        g.messages.clear()
        g.monster_turn()
        self.assertEqual((m.x, m.y), (p.x + 2, p.y))   # 没有移动
        self.assertLess(p.hp, hp0)                    # 却造成了伤害
        self.assertTrue(any('远处' in txt for txt, _c in g.messages))

        # 近战怪物 (射程 1) 在 2 格外只会靠近, 不会攻击
        melee = Monster(p.x + 2, p.y, '近战怪', 'x', 'white', 100, 100, 5, 0, 10, aggro=True)
        g.monsters = [melee]
        hp1 = p.hp
        g.monster_turn()
        self.assertEqual(p.hp, hp1)
        self.assertEqual(max(abs(melee.x - p.x), abs(melee.y - p.y)), 1)

    def test_deep_abilities_only_from_depth_4(self):
        from unittest import mock
        from game.core import dungeon as dg
        rng = random.Random(3)
        tpl = TEMPLATE_BY_NAME['哥布林']
        with mock.patch.object(dg, 'DEEP_ABILITY_CHANCE', 1.0):
            deep = make_monster(rng, tpl, 5, 0, 0)
            shallow = make_monster(rng, tpl, 2, 0, 0)
        self.assertTrue(any(a['id'] in dg.DEEP_ABILITIES for a in deep.abilities))
        self.assertFalse(any(a['id'] in dg.DEEP_ABILITIES for a in shallow.abilities))
        for sid in dg.DEEP_ABILITIES:
            self.assertIn(sid, MONSTER_SKILLS)
            self.assertTrue(MONSTER_SKILLS[sid]['desc'])

    def test_aggro_range_grows_with_depth(self):
        from game.data.monsters import AGGRO_BASE, AGGRO_DEPTH_STEP

        def noticed(depth, dist):
            g = Game(seed=1)
            _open_arena(g, cx=14, cy=10, half=8)
            p = g.player
            g.depth = depth
            m = Monster(p.x + dist, p.y, '巡逻怪', 'g', 'green', 50, 50, 1, 0, 10, aggro=False)
            g.monsters = [m]
            g.monster_turn()
            return m.aggro

        self.assertFalse(noticed(1, AGGRO_BASE + 2))                     # 1 层视野 6 格
        self.assertTrue(noticed(AGGRO_DEPTH_STEP, AGGRO_BASE + 1))       # 深层视野 +1

    def test_revive_once(self):
        g = Game(seed=2)
        _open_arena(g)
        p = g.player
        m = Monster(p.x + 1, p.y, '石像鬼', 'G', 'cyan', 50, 50, 1, 0, 10, gold=5, revives=1)
        g.monsters = [m]
        xp0 = p.exp
        m.hp = 0
        g._on_monster_killed(m)
        self.assertIn(m, g.monsters)          # 复活了
        self.assertEqual(m.revives, 0)
        self.assertEqual(m.hp, 20)            # 40% 生命
        self.assertEqual(p.exp, xp0)          # 未结算经验
        m.hp = 0
        g._on_monster_killed(m)
        self.assertNotIn(m, g.monsters)
        self.assertEqual(p.kills, 1)

    def test_deathrattle_weaken(self):
        g = Game(seed=2)
        _open_arena(g)
        p = g.player
        atk0 = p.atk
        m = Monster(p.x + 1, p.y, '诅咒怪', 'w', 'white', 10, 10, 1, 0, 10, deathrattle='weaken')
        g.monsters = [m]
        m.hp = 0
        g._on_monster_killed(m)
        self.assertLess(p.atk, atk0)
        self.assertEqual(p.mod('atk_pct'), -20)
        self.assertEqual(p.debuffs[0]['turns'], 4)
        # 减益到期后恢复
        g.monsters = []
        for _ in range(4):
            g._end_player_turn()
        self.assertEqual(p.debuffs, [])
        self.assertEqual(p.atk, atk0)

    def test_deathrattle_acid_creates_hazard_tiles(self):
        from game.config import HAZARD
        g = Game(seed=2)
        _open_arena(g)
        m = Monster(g.player.x + 1, g.player.y, '酸液蜘蛛', 'x', 'white', 10, 10, 1, 0, 10,
                    deathrattle='acid')
        g.monsters = [m]
        m.hp = 0
        g._on_monster_killed(m)
        hazards = sum(1 for row in g.grid for tile in row if tile == HAZARD)
        self.assertGreater(hazards, 0)

    def test_deathrattle_bone_burst_damages_nearby_player(self):
        g = Game(seed=2)
        _open_arena(g)
        p = g.player
        p.mods['hp'] = 500
        p.hp = p.max_hp
        hp0 = p.hp
        m = Monster(p.x + 1, p.y, '骷髅', 's', 'white', 10, 10, 20, 0, 10,
                    deathrattle='bone_burst')
        g.monsters = [m]
        m.hp = 0
        g._on_monster_killed(m)
        self.assertLess(p.hp, hp0)

    def test_drain_permanently_lowers_stats(self):
        from game.config import FLOOR
        g = Game(seed=2)
        _open_arena(g)
        p = g.player
        p.strength = 100
        p.hp = p.max_hp
        m = _skill_monster('drain_hp', p.x + 1, p.y, atk=5)
        g.monsters = [m]
        g._monster_act(m)
        self.assertEqual(p.strength, 96)        # 力量 -4% (生命与攻击随之下降)
        self.assertLessEqual(p.hp, p.max_hp)
        self.assertEqual(g.grid[p.y][p.x], FLOOR)

    def test_weaken_and_mana_burn(self):
        g = Game(seed=2)
        _open_arena(g)
        p = g.player
        p.intellect = 100
        p.hp = p.max_hp
        atk0 = p.atk
        m = _skill_monster('hex', p.x + 1, p.y, atk=5)
        g.monsters = [m]
        g._monster_act(m)
        self.assertLess(p.atk, atk0)
        self.assertEqual(p.mod('atk_pct'), -25)

        g2 = Game(seed=2)
        _open_arena(g2)
        p2 = g2.player
        p2.intellect = 200
        p2.mp = 50
        m2 = _skill_monster('mana_burn', p2.x + 1, p2.y, atk=5)
        g2.monsters = [m2]
        g2._monster_act(m2)
        self.assertEqual(p2.mp, 35)             # 50 - 30%

    def test_hazard_tile_damages_player_and_is_consumed(self):
        from game.config import FLOOR, HAZARD
        g = Game(seed=2)
        _open_arena(g)
        p = g.player
        g.grid[p.y][p.x + 1] = HAZARD
        hp0 = p.hp
        g.step('d')
        self.assertLess(p.hp, hp0)
        self.assertEqual(g.grid[p.y][p.x], FLOOR)

    def test_monsters_get_traits_at_depth(self):
        from game.data.monsters import RANGE_DEPTH_STEP
        rng = random.Random(5)
        tpl = TEMPLATE_BY_NAME['石像鬼']
        m = make_monster(rng, tpl, 8, 0, 0)
        self.assertEqual(m.revives, 1)          # 石像鬼深层多条命
        deep = make_monster(rng, tpl, RANGE_DEPTH_STEP, 0, 0)
        self.assertGreaterEqual(deep.attack_range, 3)

    def test_bestiary_records_traits(self):
        g = Game(seed=2)
        m = Monster(5, 5, '测试怪', 't', 'white', 50, 50, 5, 0, 10, base_name='测试怪',
                    attack_range=3, revives=1, deathrattle='acid')
        g._record_bestiary(m)
        types = [sk['type'] for sk in g.player.bestiary['测试怪']['skills']]
        self.assertEqual(types.count('特性'), 3)


if __name__ == '__main__':
    unittest.main()
