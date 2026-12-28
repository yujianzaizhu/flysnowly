# -*- coding: utf-8 -*-
"""商店系统测试: 商品数量/技能规则/技能升级/铸造/刷新/持久化。"""

import random
import unittest

from game import Game
from game.config import FLOOR, HIDDEN_SKILL_LEVEL, MAX_SKILLS, SHOP_REFRESH_BASE, exp_for_level
from game.data.skills import SKILLS
from game.systems import equipment as equip_sys, progression, shop as shop_sys
from game.ui import render
from game.ui.text import strip_ansi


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
        g.step('1')                       # 空部位 → 直接装备
        self.assertEqual(p.atk, atk0 + 10)
        self.assertEqual(p.equipment['weapon']['name'], '铁剑')
        g.step('2')                       # 已有武器 → 打开装备对比
        self.assertEqual(g.overlay['type'], 'compare')
        self.assertEqual(g.overlay['source'], 'shop')
        g.step('1')                       # 换上, 换下的放入背包
        self.assertEqual(p.equipment['weapon']['name'], '匕首')
        self.assertEqual(p.atk, atk0 + 4)
        self.assertEqual([it['name'] for it in p.bag_items], ['铁剑'])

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
        gold_after_first = p.gold

        # 技能栏已满时可购买新技能, 但需要选择要遗忘的旧技能 (替换面板)
        p.skills = ['heavy_strike', 'whirlwind', 'battle_cry', 'toughness', 'bloodthirst', 'agility']
        p.skill_levels = {sid: 1 for sid in p.skills}
        g._open_shop()
        ov = g.overlay
        ov['stock'] = [{'kind': 'skill', 'sid': 'g_tough', 'name': '技能·强身健体', 'desc': '', 'price': 10}]
        g.step('1')
        self.assertEqual(g.overlay['type'], 'replace')
        g.step('q')                        # 取消 → 不扣钱, 不学习
        self.assertNotIn('g_tough', p.skills)
        self.assertEqual(p.gold, gold_after_first)
        self.assertEqual(g.overlay['type'], 'shop')
        g.step('1')                        # 再买一次, 这次确认替换
        self.assertEqual(g.overlay['type'], 'replace')
        replaced = progression.replaceable_skills(p)[0]
        g.step('1')
        self.assertIn('g_tough', p.skills)
        self.assertNotIn(replaced, p.skills)
        self.assertEqual(p.gold, gold_after_first - 10)
        self.assertTrue(ov['stock'][0].get('sold'))
        g.step('q')

    def test_buy_skill_upgrade(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 99999
        g._learn_skill('toughness')  # passive: hp_pct 20, df 2
        self.assertEqual(p.mods['df'], 2)
        g._open_shop()
        ov = g.overlay
        ov['stock'] = [{'kind': 'skill_upgrade', 'sid': 'toughness', 'name': '升级·坚韧', 'desc': '', 'price': 10}]
        g.step('1')
        self.assertEqual(progression.skill_level(p, 'toughness'), 2)
        self.assertGreater(p.mods['hp_pct'], 16)  # 升级后被动加成提高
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


class BagAndSellTest(unittest.TestCase):
    """背包 (10 格, 同种药水一格最多 10 个) 与换下装备回收半价。"""

    def test_bag_slots_and_stack_limit(self):
        from game.config import BAG_CAPACITY, POTION_STACK
        g = Game(seed=5)
        p = g.player
        p.potions = 0
        p.mana_potions = 0
        self.assertEqual(p.bag_slots_used(), 0)
        self.assertEqual(p.bag_add('potion', 3), 3)
        self.assertEqual(p.bag_add('mana', 2), 2)
        self.assertEqual(p.bag_slots_used(), 2)
        self.assertEqual([s['label'] for s in p.bag_stacks()], ['治疗药水', '法力药水'])
        self.assertEqual(p.bag_add('potion', 20), POTION_STACK - 3)   # 一格最多堆 10 个
        self.assertEqual(p.potions, POTION_STACK)
        self.assertEqual(p.bag_add('potion', 1), 0)
        self.assertFalse(p.bag_can_add('potion'))
        self.assertLessEqual(p.bag_slots_used(), BAG_CAPACITY)

    def test_pickup_potion_respects_stack_limit(self):
        from game.config import POTION_STACK
        from game.core.entities import Item
        g = Game(seed=5)
        p = g.player
        p.potions = POTION_STACK - 1
        g.items = [Item(p.x, p.y, 'potion', 0)]
        g._pick_up()
        self.assertEqual(p.potions, POTION_STACK)
        self.assertEqual(g.items, [])

        g.items = [Item(p.x, p.y, 'potion', 0)]
        g._pick_up()
        self.assertEqual(p.potions, POTION_STACK)
        self.assertEqual(len(g.items), 1)     # 满格时留在地上
        self.assertIn('放不下', g.messages[-1][0])

    def test_shop_blocks_potion_purchase_at_stack_limit(self):
        from game.config import POTION_STACK
        g = Game(seed=5)
        p = g.player
        item = {'kind': 'potion', 'name': '治疗药水', 'desc': '', 'price': 1}
        p.potions = POTION_STACK - 1
        self.assertIsNone(shop_sys.purchase_block_reason(p, item))
        p.potions = POTION_STACK
        reason = shop_sys.purchase_block_reason(p, item)
        self.assertIn('上限', reason)

    def test_sell_value_is_half_of_price(self):
        item = _equip_item(tier='legendary', name='龙牙剑', base={'atk': 20})
        self.assertEqual(equip_sys.sell_value(item), max(1, equip_sys.price_of(item, 0) // 2))

    def test_buy_equipment_sell_old_option(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 1000
        old = _equip_item(tier='gold', name='铁剑', base={'atk': 10})
        new = _equip_item(tier='legendary', name='龙牙剑', base={'atk': 30})
        equip_sys.equip_item(p, old)
        g._open_shop()
        ov = g.overlay
        ov['stock'] = [{'kind': 'equipment', 'item': new, 'name': equip_sys.full_name(new),
                        'desc': equip_sys.mods_text(new), 'price': 50}]
        gold0 = p.gold
        g.step('1')                       # 打开对比
        self.assertEqual(g.overlay['type'], 'compare')
        self.assertIn('属性变化', strip_ansi(render.render_screen(g)))
        g.step('3')                       # 换上并卖出旧装备
        self.assertEqual(p.equipment['weapon']['name'], '龙牙剑')
        self.assertEqual(p.gold, gold0 - 50 + equip_sys.sell_value(old))
        self.assertEqual(p.bag_items, [])
        self.assertIs(g.overlay, g.shop)
        g.step('q')

    def test_buy_equipment_keep_new_in_bag(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 1000
        old = _equip_item(tier='legendary', name='龙牙剑', base={'atk': 30})
        new = _equip_item(tier='gold', name='铁剑', base={'atk': 10})
        equip_sys.equip_item(p, old)
        g._open_shop()
        ov = g.overlay
        ov['stock'] = [{'kind': 'equipment', 'item': new, 'name': equip_sys.full_name(new),
                        'desc': equip_sys.mods_text(new), 'price': 50}]
        gold0 = p.gold
        g.step('1')
        g.step('2')                       # 不换, 新装备放入背包
        self.assertEqual(p.equipment['weapon']['name'], '龙牙剑')
        self.assertEqual([it['name'] for it in p.bag_items], ['铁剑'])
        self.assertEqual(p.gold, gold0 - 50)
        g.step('q')

    def test_buy_equipment_cancel_purchase(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 1000
        old = _equip_item(tier='gold', name='铁剑', base={'atk': 10})
        new = _equip_item(tier='legendary', name='龙牙剑', base={'atk': 30})
        equip_sys.equip_item(p, old)
        g._open_shop()
        ov = g.overlay
        ov['stock'] = [{'kind': 'equipment', 'item': new, 'name': equip_sys.full_name(new),
                        'desc': equip_sys.mods_text(new), 'price': 50}]
        gold0 = p.gold
        g.step('1')
        g.step('q')                       # 取消购买
        self.assertEqual(p.gold, gold0)
        self.assertFalse(ov['stock'][0].get('sold'))
        self.assertEqual(p.equipment['weapon']['name'], '铁剑')
        self.assertEqual(p.bag_items, [])
        g.step('q')

    def test_pickup_equipment_opens_compare(self):
        from game.core.entities import Item
        g = Game(seed=5)
        p = g.player
        old = _equip_item(tier='gold', name='铁剑', base={'atk': 10})
        new = _equip_item(tier='epic', name='暗影之刃', base={'atk': 25})
        equip_sys.equip_item(p, old)
        g.items = [Item(p.x, p.y, 'equip', 0, payload=new)]
        g._pick_up()
        self.assertEqual(g.overlay['type'], 'compare')
        self.assertEqual(g.overlay['source'], 'pickup')
        self.assertEqual(p.equipment['weapon']['name'], '铁剑')   # 还没换
        g.step('1')                                              # 换上, 旧的进背包
        self.assertEqual(p.equipment['weapon']['name'], '暗影之刃')
        self.assertEqual([it['name'] for it in p.bag_items], ['铁剑'])
        self.assertIsNone(g.overlay)

    def test_pickup_equipment_discard(self):
        from game.core.entities import Item
        g = Game(seed=5)
        p = g.player
        old = _equip_item(tier='legendary', name='龙牙剑', base={'atk': 30})
        new = _equip_item(tier='gold', name='铁剑', base={'atk': 10})
        equip_sys.equip_item(p, old)
        g.items = [Item(p.x, p.y, 'equip', 0, payload=new)]
        g._pick_up()
        g.step('q')                       # 丢弃
        self.assertEqual(p.equipment['weapon']['name'], '龙牙剑')
        self.assertEqual(p.bag_items, [])
        self.assertIsNone(g.overlay)

    def test_bag_overlay_equip_discard_and_shop_sell(self):
        g = Game(seed=5)
        p = g.player
        p.gold = 0
        spare = _equip_item(tier='gold', name='铁剑', base={'atk': 10})
        spare2 = _equip_item(tier='gold', name='匕首', base={'atk': 4})
        p.bag_items = [spare, spare2]
        self.assertEqual(p.bag_slots_used(), 3)   # 2 件装备 + 1 格治疗药水

        g.step('i')                               # 打开背包
        self.assertEqual(g.overlay['type'], 'bag')
        g.step('1')                               # 选择第 1 件 → 对比
        self.assertEqual(g.overlay['type'], 'compare')
        self.assertEqual(g.overlay['source'], 'bag')
        g.step('x')                               # 丢弃
        self.assertEqual([it['name'] for it in p.bag_items], ['匕首'])
        self.assertEqual(g.overlay['type'], 'bag')
        g.step('q')

        # 商店里可以卖背包装备 (半价)
        g._open_shop()
        g.step('s')                               # 出售面板
        self.assertEqual(g.overlay['type'], 'sell')
        g.step('1')
        self.assertEqual(p.bag_items, [])
        self.assertEqual(p.gold, equip_sys.sell_value(spare2))
        g.step('q')
        self.assertEqual(g.overlay['type'], 'shop')
        g.step('q')

    def test_bag_capacity_blocks_new_equipment(self):
        from game.config import BAG_CAPACITY
        g = Game(seed=5)
        p = g.player
        p.potions = 0
        p.mana_potions = 0
        p.bag_items = [_equip_item(name='备用%d' % i) for i in range(BAG_CAPACITY)]
        self.assertFalse(p.bag_can_add_item())
        self.assertFalse(p.bag_add_item(_equip_item(name='多余')))
        self.assertEqual(p.bag_slots_used(), BAG_CAPACITY)


if __name__ == '__main__':
    unittest.main()
