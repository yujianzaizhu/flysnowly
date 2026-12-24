# -*- coding: utf-8 -*-
"""商店商品、购买与刷新测试。"""

import unittest

from game import Game
from game.config import FLOOR, MAX_SKILLS, SHOP_REFRESH_BASE


class ShopTest(unittest.TestCase):
    def test_stock_has_basic_items(self):
        g = Game(seed=5)
        g.player.gold = 1000
        g._open_shop()
        ov = g.overlay
        self.assertEqual(ov['type'], 'shop')
        self.assertGreaterEqual(len(ov['stock']), 3)
        kinds = {it['kind'] for it in ov['stock']}
        self.assertIn('potion', kinds)
        self.assertIn('weapon', kinds)

    def test_buy_potion_and_cannot_rebuy(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 1000
        g._open_shop()
        ov = g.overlay
        idx = next(i for i, it in enumerate(ov['stock'], 1) if it['kind'] == 'potion')
        price = ov['stock'][idx - 1]['price']
        pot0 = p.potions
        g.step(str(idx))
        self.assertEqual(p.potions, pot0 + 1)
        self.assertEqual(p.gold, 1000 - price)
        self.assertTrue(ov['stock'][idx - 1]['sold'])
        g.step(str(idx))
        self.assertEqual(p.potions, pot0 + 1)

    def test_buy_weapon_applies_mods(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 1000
        g._open_shop()
        ov = g.overlay
        idx = next(i for i, it in enumerate(ov['stock'], 1) if it['kind'] == 'weapon')
        mods = dict(ov['stock'][idx - 1]['mods'])
        atk0, df0 = p.atk, p.df
        g.step(str(idx))
        self.assertEqual(p.atk, atk0 + mods.get('atk', 0))
        self.assertEqual(p.df, df0 + mods.get('df', 0))

    def test_refresh_costs_gold_and_regenerates(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 1000
        g._open_shop()
        ov = g.overlay
        cost = SHOP_REFRESH_BASE + g.depth * 2
        g.step('r')
        self.assertEqual(p.gold, 1000 - cost)
        self.assertEqual(ov['refreshes'], 1)
        self.assertGreaterEqual(len(ov['stock']), 3)

    def test_insufficient_gold(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 0
        g._open_shop()
        ov = g.overlay
        g.step('1')
        self.assertIn('金币不足', ov['note'])
        self.assertFalse(ov['stock'][0].get('sold'))

    def test_buy_elixir_skill_and_mana_potion(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 5000
        g._open_shop()
        ov = g.overlay
        ov['stock'] = [
            {'kind': 'elixir', 'name': '力量药剂', 'desc': '', 'price': 10, 'stat': 'base_atk', 'value': 2},
            {'kind': 'skill', 'sid': 'fireball', 'name': '技能·火球术', 'desc': '', 'price': 10},
            {'kind': 'mana', 'name': '法力药水', 'desc': '', 'price': 10},
        ]
        atk0 = p.base_atk
        g.step('1')
        self.assertEqual(p.base_atk, atk0 + 2)
        g.step('2')
        self.assertIn('fireball', p.skills)
        mp0 = p.mana_potions
        g.step('3')
        self.assertEqual(p.mana_potions, mp0 + 1)

    def test_skill_slot_limit_from_shop(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 5000
        g._open_shop()
        ov = g.overlay
        # 转职固定 3 个技能, 商店最多买 2 个
        p.bought_skills = MAX_SKILLS - 3
        ov['stock'] = [{'kind': 'skill', 'sid': 'fireball', 'name': '技能·火球术', 'desc': '', 'price': 10}]
        g.step('1')
        self.assertFalse(ov['stock'][0].get('sold'))
        self.assertIn('技能栏已满', ov['note'])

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

    def test_reentering_shop_keeps_same_stock(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 1000
        g._open_shop()
        ov = g.overlay
        snapshot = [(it['name'], it['price']) for it in ov['stock']]
        idx = next(i for i, it in enumerate(ov['stock'], 1) if it['kind'] == 'potion')
        g.step(str(idx))
        g.step('q')
        self.assertIsNone(g.overlay)
        g._open_shop()
        self.assertEqual([(it['name'], it['price']) for it in g.overlay['stock']], snapshot)
        self.assertTrue(g.overlay['stock'][idx - 1]['sold'])

    def test_refresh_count_persists_across_visits(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 1000
        g._open_shop()
        g.step('r')
        cost1 = SHOP_REFRESH_BASE + g.depth * 2
        self.assertEqual(p.gold, 1000 - cost1)
        g.step('q')
        g._open_shop()
        self.assertEqual(g.overlay['refreshes'], 1)
        g.step('r')
        self.assertEqual(p.gold, 1000 - cost1 - (cost1 + 8))

    def test_new_level_gets_fresh_shop(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 1000
        g._open_shop()
        g.step('r')
        g.step('q')
        g.new_level(g.depth + 1)
        self.assertIsNone(g.shop)
        g._open_shop()
        self.assertEqual(g.overlay['refreshes'], 0)
        self.assertGreaterEqual(len(g.overlay['stock']), 3)

    def test_cannot_buy_already_owned_skill(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 5000
        g._open_shop()
        ov = g.overlay
        g._learn_skill('fireball')
        ov['stock'] = [{'kind': 'skill', 'sid': 'fireball', 'name': '技能·火球术', 'desc': '', 'price': 10}]
        g.step('1')
        self.assertFalse(ov['stock'][0].get('sold'))
        self.assertIn('已经学会', ov['note'])


if __name__ == '__main__':
    unittest.main()
