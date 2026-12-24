# -*- coding: utf-8 -*-
"""商店系统测试: 商品数量/技能规则/技能升级/铸造/刷新/持久化。"""

import random
import unittest

from game import Game
from game.config import FLOOR, HIDDEN_SKILL_LEVEL, MAX_SKILLS, SHOP_REFRESH_BASE, exp_for_level
from game.data.skills import SKILLS
from game.systems import equipment as equip_sys, progression, shop as shop_sys


def _equip_item(tier='epic', slot='weapon', quality='fine', name='测试装备', level=0, base=None):
    item = {
        'kind': 'equipment', 'name': name, 'slot': slot, 'tier': tier, 'quality': quality,
        'level': level, 'max_level': {'epic': 1, 'legendary': 3, 'god': 5}.get(tier, 0),
        'base_mods': dict(base or {'atk': 10}), 'mods': {},
    }
    equip_sys.recalc(item)
    return item


class ShopStockTest(unittest.TestCase):
    def test_stock_size_by_depth(self):
        self.assertEqual(shop_sys.stock_size(1), 4)
        self.assertEqual(shop_sys.stock_size(3), 4)
        self.assertEqual(shop_sys.stock_size(4), 5)
        self.assertEqual(shop_sys.stock_size(7), 6)
        self.assertEqual(shop_sys.stock_size(10), 7)
        for depth in range(1, 11):
            g = Game(seed=depth)
            g.depth = depth
            g.player.gold = 99999
            g._open_shop()
            self.assertEqual(len(g.overlay['stock']), shop_sys.stock_size(depth), depth)

    def test_depth_1_shop_guarantees_generic_skill(self):
        g = Game(seed=1)
        g.player.gold = 99999
        g._open_shop()
        stock = g.overlay['stock']
        skills = [it for it in stock if it['kind'] == 'skill']
        self.assertEqual(len(skills), 1)
        self.assertEqual(SKILLS[skills[0]['sid']]['cat'], 'generic')
        # 至少有装备
        self.assertTrue(any(it['kind'] == 'equipment' for it in stock))

    def test_other_depths_skill_is_rare(self):
        rng = random.Random(0)
        p = Game(seed=1).player
        p.lvl = 3
        skill_count = 0
        total = 0
        for _ in range(300):
            stock = shop_sys.generate_stock(p, 4, rng)
            total += 1
            if any(it['kind'] == 'skill' for it in stock):
                skill_count += 1
        self.assertGreater(skill_count, 0)
        self.assertLess(skill_count / total, 0.45)

    def test_hidden_skill_only_after_level_10_and_class_match(self):
        rng = random.Random(2)
        p = Game(seed=1).player
        p.lvl = 9
        p.cls = 'archmage'
        for _ in range(150):
            stock = shop_sys.generate_stock(p, 8, rng)
            for it in stock:
                if it['kind'] == 'skill':
                    self.assertNotEqual(SKILLS[it['sid']]['cat'], 'hidden')
        p.lvl = HIDDEN_SKILL_LEVEL
        found = False
        for _ in range(800):
            stock = shop_sys.generate_stock(p, 8, rng)
            for it in stock:
                if it['kind'] == 'skill' and SKILLS[it['sid']]['cat'] == 'hidden':
                    found = True
                    self.assertEqual(SKILLS[it['sid']]['cls'], 'archmage')
        self.assertTrue(found)

    def test_skill_upgrade_item_after_level_10(self):
        g = Game(seed=1)
        p = g.player
        p.lvl = 10
        g._learn_skill('heavy_strike')
        g.player.gold = 99999
        g._open_shop()
        ups = [it for it in g.overlay['stock'] if it['kind'] == 'skill_upgrade']
        self.assertEqual(len(ups), 1)
        self.assertEqual(ups[0]['sid'], 'heavy_strike')

        g2 = Game(seed=1)
        g2.player.lvl = 9
        g2._learn_skill('heavy_strike')
        g2.player.gold = 99999
        g2._open_shop()
        self.assertFalse(any(it['kind'] == 'skill_upgrade' for it in g2.overlay['stock']))

    def test_buy_equipment_swap_and_uniqueness(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 99999
        g._open_shop()
        ov = g.overlay
        sword = _equip_item(name='铁剑', base={'atk': 10})
        dagger = _equip_item(name='匕首', base={'atk': 4})
        ov['stock'] = [
            {'kind': 'equipment', 'item': sword, 'name': equip_sys.full_name(sword),
             'desc': equip_sys.mods_text(sword), 'price': 10},
            {'kind': 'equipment', 'item': dagger, 'name': equip_sys.full_name(dagger),
             'desc': equip_sys.mods_text(dagger), 'price': 10},
        ]
        atk0 = p.atk
        g.step('1')
        self.assertEqual(p.atk, atk0 + 10)
        self.assertEqual(p.equipment['weapon']['name'], '铁剑')
        g.step('2')
        self.assertEqual(p.equipment['weapon']['name'], '匕首')
        self.assertEqual(p.atk, atk0 + 4)

        # 已拥有同名装备 → 不能重复购买
        ov['stock'].append({'kind': 'equipment', 'item': _equip_item(name='匕首', base={'atk': 4}),
                            'name': '匕首', 'desc': '', 'price': 10})
        g.step('3')
        self.assertFalse(ov['stock'][2].get('sold'))
        self.assertIn('已经拥有', ov['note'])
        g.step('q')

    def test_buy_generic_skill_and_skill_cap(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 99999
        g._open_shop()
        ov = g.overlay
        ov['stock'] = [{'kind': 'skill', 'sid': 'g_sharp', 'name': '技能·武器精通', 'desc': '', 'price': 10}]
        g.step('1')
        self.assertIn('g_sharp', p.skills)
        self.assertEqual(progression.skill_level(p, 'g_sharp'), 1)
        self.assertEqual(p.mods['atk'], 3)
        g.step('q')

        p.skills = ['heavy_strike', 'whirlwind', 'battle_cry', 'toughness', 'bloodthirst', 'agility']
        g._open_shop()
        ov = g.overlay
        ov['stock'] = [{'kind': 'skill', 'sid': 'g_tough', 'name': '技能·强身健体', 'desc': '', 'price': 10}]
        g.step('1')
        self.assertNotIn('g_tough', p.skills)
        self.assertIn('技能栏已满', ov['note'])
        g.step('q')

    def test_buy_skill_upgrade(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 99999
        g._learn_skill('toughness')  # passive: hp_pct 25, df 2
        self.assertEqual(p.mods['df'], 2)
        g._open_shop()
        ov = g.overlay
        ov['stock'] = [{'kind': 'skill_upgrade', 'sid': 'toughness', 'name': '升级·坚韧', 'desc': '', 'price': 10}]
        g.step('1')
        self.assertEqual(progression.skill_level(p, 'toughness'), 2)
        self.assertGreater(p.mods['hp_pct'], 25)  # 升级后被动加成提高
        self.assertTrue(ov['stock'][0].get('sold'))
        g.step('q')

    def test_forge_option_in_shop(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 99999
        epic = _equip_item(tier='epic', name='暗影之刃', base={'atk': 10})
        equip_sys.equip_item(p, epic)
        g._open_shop()
        ov = g.overlay
        g.step('u')
        self.assertEqual(g.overlay['type'], 'forge')
        self.assertEqual(len(g.overlay['options']), 1)
        gold0 = p.gold
        cost = shop_sys.forge_cost(epic, g.depth)
        g.step('1')
        self.assertEqual(epic['level'], 1)
        self.assertEqual(p.gold, gold0 - cost)
        self.assertEqual(g.overlay['options'], [])  # 史诗已满级
        g.step('q')
        self.assertIs(g.overlay, g.shop)

    def test_forge_blocked_without_gold(self):
        g = Game(seed=5)
        p = g.player
        epic = _equip_item(tier='god', name='永恒之剑', base={'atk': 10})
        equip_sys.equip_item(p, epic)
        gold0 = p.gold
        ok, msg = shop_sys.forge(p, epic, g.depth)
        self.assertFalse(ok)
        self.assertEqual(p.gold, gold0)
        self.assertEqual(epic['level'], 0)

    def test_refresh_and_persistence(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 1000
        g._open_shop()
        snapshot = [(it['name'], it['price']) for it in g.overlay['stock']]
        idx = next(i for i, it in enumerate(g.overlay['stock'], 1) if it['kind'] == 'potion')
        g.step(str(idx))
        g.step('q')
        self.assertIsNone(g.overlay)
        g._open_shop()
        self.assertEqual([(it['name'], it['price']) for it in g.overlay['stock']], snapshot)
        self.assertTrue(g.overlay['stock'][idx - 1]['sold'])
        cost = SHOP_REFRESH_BASE + g.depth * 2
        gold0 = p.gold
        g.step('r')
        self.assertEqual(p.gold, gold0 - cost)
        self.assertEqual(g.overlay['refreshes'], 1)
        self.assertEqual(len(g.overlay['stock']), 4)
        g.step('q')
        g.new_level(g.depth + 1)
        self.assertIsNone(g.shop)

    def test_insufficient_gold(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 0
        g._open_shop()
        ov = g.overlay
        g.step('1')
        self.assertIn('金币不足', ov['note'])
        self.assertFalse(ov['stock'][0].get('sold'))

    def test_close_shop_and_open_by_bumping_merchant(self):
        g = Game(seed=6)
        p = g.player
        mx, my = g.merchant
        g.monsters.clear()
        found = None
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            px, py = mx + dx, my + dy
            if (0 <= px < len(g.grid[0]) and 0 <= py < len(g.grid)
                    and g.grid[py][px] == FLOOR and (px, py) != (p.x, p.y)):
                found = (px, py)
                break
        self.assertIsNotNone(found)
        p.x, p.y = found
        key = {(1, 0): 'd', (-1, 0): 'a', (0, 1): 's', (0, -1): 'w'}[(mx - found[0], my - found[1])]
        g.step(key)
        self.assertEqual(g.overlay['type'], 'shop')
        self.assertEqual((p.x, p.y), found)
        g.step('q')
        self.assertIsNone(g.overlay)


if __name__ == '__main__':
    unittest.main()
