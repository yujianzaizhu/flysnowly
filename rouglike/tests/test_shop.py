# -*- coding: utf-8 -*-
"""装备系统测试: 等阶/品质规则、部位替换、唯一性、铸造升级与价格。"""

import random
import unittest

from game.core.entities import Player
from game.data.equipment import FORGE_BASE_COST, QUALITY_INDEX, TIERS
from game.systems import equipment as equip_sys


def _item(tier='epic', slot='weapon', quality='fine', name='测试装备', level=0, base=None):
    item = {
        'kind': 'equipment', 'name': name, 'slot': slot, 'tier': tier, 'quality': quality,
        'level': level, 'max_level': TIERS[tier]['max_level'],
        'base_mods': dict(base or {'atk': 10}), 'mods': {},
    }
    equip_sys.recalc(item)
    return item


class EquipmentRulesTest(unittest.TestCase):
    def test_tier_quality_ranges_and_affix_count(self):
        rng = random.Random(0)
        for tier, info in TIERS.items():
            for _ in range(40):
                item = equip_sys.generate_equipment(rng, 5, tier=tier)
                qi = QUALITY_INDEX[item['quality']]
                self.assertGreaterEqual(qi, info['qmin'], tier)
                self.assertLessEqual(qi, info['qmax'], tier)
                self.assertIn(item['slot'], ('weapon', 'helmet', 'armor', 'pants', 'shoes', 'accessory'))
                # 主属性 1 条 + 附加词缀 affixes 条 (神器额外固定 全抗性 + 神力增幅 2 条)
                extra = 2 if info.get('artifact') else 0
                self.assertEqual(len(item['mods']), 1 + info['affixes'] + extra, tier)
                self.assertEqual(item['max_level'], info['max_level'])

    def test_quality_multiplier_increases_values(self):
        rng = random.Random(1)
        sums = {}
        for _ in range(300):
            item = equip_sys.generate_equipment(rng, 5, tier='legendary')
            sums.setdefault(item['quality'], []).append(sum(item['mods'].values()))
        avg_fine = sum(sums['fine']) / len(sums['fine'])
        avg_perfect = sum(sums['perfect']) / len(sums['perfect'])
        self.assertGreater(avg_perfect, avg_fine)

    def test_recalc_upgrade_level(self):
        item = _item(tier='legendary', base={'atk': 10})
        self.assertEqual(item['mods']['atk'], 10)
        item['level'] = 1
        equip_sys.recalc(item)
        self.assertEqual(item['mods']['atk'], 12.5)   # 10 × 1.25, 取 0.5 的整倍数
        item['level'] = 2
        equip_sys.recalc(item)
        self.assertEqual(item['mods']['atk'], 15)

    def test_equip_replaces_same_slot_and_removes_old_mods(self):
        p = Player()
        sword = _item(slot='weapon', name='铁剑', base={'atk': 10})
        dagger = _item(slot='weapon', name='匕首', base={'atk': 4})
        helmet = _item(slot='helmet', name='皮帽', base={'df': 5})
        old = equip_sys.equip_item(p, sword)
        self.assertIsNone(old)
        self.assertEqual(p.mods['atk'], 10)
        old = equip_sys.equip_item(p, dagger)
        self.assertIs(old, sword)
        self.assertEqual(p.mods['atk'], 4)  # 旧武器属性已移除
        equip_sys.equip_item(p, helmet)
        self.assertEqual(p.mods['df'], 5)
        self.assertEqual(len(p.equipment), 2)
        self.assertEqual(equip_sys.owned_names(p), {'匕首', '皮帽'})

    def test_uniqueness_names(self):
        rng = random.Random(3)
        item = equip_sys.generate_equipment(rng, 1, tier='silver')
        again = equip_sys.generate_equipment(rng, 1, tier='silver', exclude_names={item['name']})
        self.assertIsNotNone(again)
        self.assertNotEqual(again['name'], item['name'])

    def test_forge_levels_and_limits(self):
        p = Player()
        epic = _item(tier='epic', name='史诗剑', base={'atk': 10})
        equip_sys.equip_item(p, epic)
        self.assertTrue(equip_sys.can_forge(epic))
        self.assertTrue(equip_sys.apply_forge(p, epic))
        self.assertEqual(epic['level'], 1)
        self.assertFalse(equip_sys.can_forge(epic))   # 秘银最多 +1
        self.assertFalse(equip_sys.apply_forge(p, epic))
        self.assertEqual(epic['mods']['atk'], 12.5)   # 10 × 1.25 (0.5 的整倍数)
        self.assertEqual(p.mods['atk'], 12.5)

        god = _item(tier='god', name='神器剑', base={'atk': 10})
        equip_sys.equip_item(p, god)
        for _ in range(5):
            self.assertTrue(equip_sys.apply_forge(p, god))
        self.assertEqual(god['level'], 5)
        self.assertFalse(equip_sys.can_forge(god))    # 神器最多 +5

        silver = _item(tier='silver', name='铁剑', base={'atk': 4})
        self.assertFalse(equip_sys.can_forge(silver))
        gold = _item(tier='gold', name='金剑', base={'atk': 6})
        self.assertFalse(equip_sys.can_forge(gold))

    def test_price_grows_with_depth_and_tier(self):
        rng = random.Random(4)
        silver = equip_sys.generate_equipment(rng, 1, tier='silver')
        god = equip_sys.generate_equipment(rng, 10, tier='god')
        self.assertLess(equip_sys.price_of(silver, 1), equip_sys.price_of(silver, 10))
        self.assertLess(equip_sys.price_of(silver, 1), equip_sys.price_of(god, 10))
        self.assertIn('silver', TIERS)
        self.assertIn('epic', FORGE_BASE_COST)

    def test_depth_tier_weights(self):
        rng = random.Random(5)
        d1 = {equip_sys.generate_equipment(rng, 1, slot='weapon')['tier'] for _ in range(30)}
        self.assertEqual(d1, {'silver'})
        d10 = {equip_sys.generate_equipment(rng, 10, slot='weapon')['tier'] for _ in range(60)}
        self.assertNotIn('silver', d10)
        self.assertTrue(d10 & {'legendary', 'god', 'epic'})


if __name__ == '__main__':
    unittest.main()
