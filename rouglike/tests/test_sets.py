# -*- coding: utf-8 -*-
"""套装属性 (2/4/5 件) 与 5 件特殊效果测试。"""

import random
import unittest
from unittest import mock

from game import Game
from game.core.entities import Monster
from game.data.equipment import SETS, SET_BY_NAME
from game.systems import equipment as equip_sys


def _piece(set_id, slot, quality='fine'):
    name = SETS[set_id]['pieces'][slot]
    item = {'kind': 'equipment', 'name': name, 'slot': slot, 'tier': 'gold', 'quality': quality,
            'level': 0, 'max_level': 0, 'base_mods': {'atk': 2} if slot == 'weapon' else {'df': 1},
            'mods': {}, 'set': set_id}
    equip_sys.recalc(item)
    return item


def _equip_set(player, set_id, pieces):
    for slot in pieces:
        equip_sys.equip_item(player, _piece(set_id, slot))


SET_ORDER = ['weapon', 'helmet', 'armor', 'pants', 'shoes']


class SetBonusTest(unittest.TestCase):
    def test_set_piece_generation(self):
        rng = random.Random(1)
        with mock.patch('game.systems.equipment.SET_PIECE_CHANCE', 1.0):
            item = equip_sys.generate_equipment(rng, 3)
        self.assertIn(item['set'], SETS)
        self.assertIn(item['name'], SET_BY_NAME)
        self.assertEqual(SET_BY_NAME[item['name']], item['set'])
        self.assertEqual(equip_sys.set_of(item), item['set'])

    def test_bonuses_trigger_at_2_4_5_pieces(self):
        g = Game(seed=1)
        p = g.player
        flame = SETS['flame']
        _equip_set(p, 'flame', SET_ORDER[:1])
        self.assertEqual(p.set_counts.get('flame'), 1)
        self.assertEqual(p.mod('atk_pct'), 0)             # 1 件不触发

        _equip_set(p, 'flame', SET_ORDER[1:2])
        self.assertEqual(p.set_counts.get('flame'), 2)
        self.assertEqual(p.mod('atk_pct'), flame['bonus2']['atk_pct'])
        self.assertEqual(p.mod('crit'), 0)

        _equip_set(p, 'flame', SET_ORDER[2:4])
        self.assertEqual(p.set_counts.get('flame'), 4)
        self.assertEqual(p.mod('crit_mult'), flame['bonus4']['crit_mult'])
        self.assertEqual(p.mod('crit'), flame['bonus4']['crit'])
        self.assertEqual(p.mod('burn_chance'), 0)

        _equip_set(p, 'flame', SET_ORDER[4:5])
        self.assertEqual(p.set_counts.get('flame'), 5)
        self.assertEqual(p.mod('burn_chance'), flame['bonus5']['burn_chance'])

    def test_bonus_removed_when_replacing_piece(self):
        g = Game(seed=1)
        p = g.player
        _equip_set(p, 'rock', SET_ORDER[:2])
        self.assertEqual(p.mod('hp_pct'), SETS['rock']['bonus2']['hp_pct'])
        atk_before = p.atk
        normal = {'kind': 'equipment', 'name': '普通铁剑', 'slot': 'weapon', 'tier': 'gold',
                  'quality': 'fine', 'level': 0, 'max_level': 0, 'base_mods': {'atk': 4}, 'mods': {}}
        equip_sys.recalc(normal)
        equip_sys.equip_item(p, normal)
        self.assertEqual(p.set_counts.get('rock'), 1)
        self.assertEqual(p.mod('hp_pct'), 0)
        self.assertGreater(p.atk, 0)
        self.assertNotEqual(p.atk, atk_before)

    def test_summary_lines(self):
        g = Game(seed=1)
        p = g.player
        _equip_set(p, 'gale', SET_ORDER[:2])
        lines = equip_sys.set_summary_lines(p)
        self.assertEqual(len(lines), 1)
        self.assertIn('疾风套 2/5', lines[0][0])
        self.assertIn('闪避率 +8%', lines[0][0])

    def test_compare_text_shows_diff(self):
        new = {'kind': 'equipment', 'name': 'A', 'slot': 'weapon', 'tier': 'gold', 'quality': 'fine',
               'level': 0, 'max_level': 0, 'base_mods': {'atk': 10}, 'mods': {}}
        old = {'kind': 'equipment', 'name': 'B', 'slot': 'weapon', 'tier': 'silver',
               'quality': 'common', 'level': 0, 'max_level': 0, 'base_mods': {'atk': 4, 'crit': 3},
               'mods': {}}
        equip_sys.recalc(new)
        equip_sys.recalc(old)
        text = equip_sys.compare_text(new, old)
        self.assertIn('攻击 +6', text)
        self.assertIn('暴击率 -3%', text)


class SetEffectTest(unittest.TestCase):
    def _dummy(self, hp=10 ** 5):
        return Monster(11, 10, '木桩', 'o', 'yellow', hp, hp, 1, 0, 1)

    def test_five_piece_flame_burns_monster(self):
        g = Game(seed=2)
        p = g.player
        _equip_set(p, 'flame', SET_ORDER)
        dummy = self._dummy()
        g.monsters = [dummy]
        burned = False
        for _ in range(200):
            g._strike_monster(dummy)
            if dummy.dot_turns > 0:
                burned = True
                break
        self.assertTrue(burned)
        self.assertGreater(dummy.dot_dmg, 0)

    def test_five_piece_rock_regenerates(self):
        g = Game(seed=2)
        p = g.player
        _equip_set(p, 'rock', SET_ORDER)
        rate = SETS['rock']['bonus5']['hp_regen_pct']
        self.assertAlmostEqual(rate, 0.8)    # 每秒回血已下调到原来的 0.2 倍 (4% → 0.8%)
        p.hp = 1
        g.monsters = []
        for _ in range(5):
            g._end_player_turn()
        self.assertGreater(p.hp, 1)          # 小数累积后回复生命
        self.assertLessEqual(p.hp, 1 + int(p.max_hp * rate / 100 * 5))

    def test_five_piece_gale_combo(self):
        g = Game(seed=2)
        p = g.player
        _equip_set(p, 'gale', SET_ORDER)
        self.assertEqual(p.mod('combo_chance'), SETS['gale']['bonus5']['combo_chance'])
        dummy = self._dummy()
        g.monsters = [dummy]
        g.messages.clear()
        combo = False
        for _ in range(200):
            g._strike_monster(dummy)
            if any('疾风连击' in txt for txt, _c in g.messages):
                combo = True
                break
        self.assertTrue(combo)

    def test_five_piece_arcane_restores_mana_on_kill(self):
        g = Game(seed=2)
        p = g.player
        _equip_set(p, 'arcane', SET_ORDER)
        p.mods['max_mp'] = 100
        p.mp = 0
        target = Monster(11, 10, '木桩', 'o', 'yellow', 1, 1, 1, 0, 1, gold=1)
        g.monsters = [target]
        g._on_monster_killed(target)
        self.assertGreaterEqual(p.mp, int(p.max_mp * SETS['arcane']['bonus5']['mp_on_kill_pct'] / 100))

    def test_five_piece_night_revives_once_per_level(self):
        g = Game(seed=2)
        p = g.player
        _equip_set(p, 'night', SET_ORDER)
        self.assertEqual(p.mod('revive_once'), SETS['night']['bonus5']['revive_once'])
        p.hp = 0
        self.assertFalse(g._handle_player_death('测试'))       # 首次复活
        self.assertEqual(g.status, 'running')
        self.assertEqual(p.revive_used, 1)
        self.assertEqual(p.hp, max(1, int(p.max_hp * 0.3)))
        p.hp = 0
        self.assertTrue(g._handle_player_death('测试'))        # 再次致命 → 死亡
        self.assertEqual(g.status, 'dead')


if __name__ == '__main__':
    unittest.main()
