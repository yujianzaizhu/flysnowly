# -*- coding: utf-8 -*-
"""探索资源限制: 商店刷新上限、每层行动上限与超时流失、怪物清完提示、日志上限。"""

import unittest

from game import Game
from game.config import (FLOOR, FLOOR_MOVE_BASE, LOG_LINES, MAX_SHOP_REFRESHES, OVERSTAY_HP_PCT,
                         OVERSTAY_MP_PCT, floor_move_limit)
from game.core.entities import Monster
from game.systems import shop as shop_sys


def _open_arena(game, cx=10, cy=10, half=3):
    for yy in range(cy - half, cy + half + 1):
        for xx in range(cx - half, cx + half + 1):
            game.grid[yy][xx] = FLOOR
    game.player.x, game.player.y = cx, cy
    game.monsters = []
    game.items = []
    game.update_fov()


class ShopRefreshLimitTest(unittest.TestCase):
    def test_refresh_limit_equals_depth(self):
        from game.config import shop_refresh_limit
        self.assertEqual([shop_refresh_limit(d) for d in (1, 5, 15, 30)], [1, 5, 15, 30])
        self.assertEqual(MAX_SHOP_REFRESHES, 30)
        for depth in (1, 5):
            self.assertTrue(shop_sys.can_refresh(0, depth))
            self.assertEqual(shop_sys.refresh_remaining(0, depth), depth)
            self.assertFalse(shop_sys.can_refresh(depth, depth))
            self.assertEqual(shop_sys.refresh_remaining(depth, depth), 0)

    def test_refresh_capped_by_depth_per_shop(self):
        depth = 5
        g = Game(seed=1)
        g.new_level(depth)
        p = g.player
        p.gold = 10 ** 7
        g._open_shop()
        ov = g.overlay
        limit = shop_sys.refresh_remaining(0, depth)
        self.assertEqual(limit, depth)
        for i in range(limit):
            self.assertTrue(shop_sys.can_refresh(ov['refreshes'], g.depth), i)
            g.step('r')
            self.assertEqual(ov['refreshes'], i + 1)
        self.assertFalse(shop_sys.can_refresh(ov['refreshes'], g.depth))
        self.assertEqual(shop_sys.refresh_remaining(ov['refreshes'], g.depth), 0)
        gold0 = p.gold
        stock0 = [it['name'] for it in ov['stock']]
        g.step('r')                          # 第 6 次: 被拒绝, 不扣钱, 不刷新
        self.assertEqual(ov['refreshes'], limit)
        self.assertEqual(p.gold, gold0)
        self.assertEqual([it['name'] for it in ov['stock']], stock0)
        self.assertIn('最多刷新', ov['note'])
        # 新的一层商店重置刷新次数
        g.new_level(g.depth + 1)
        g._open_shop()
        self.assertEqual(g.overlay['refreshes'], 0)

    def test_shop_shows_refresh_remaining(self):
        from game.ui import render, terminal
        from game.ui.text import strip_ansi
        terminal._COLOR = False
        g = Game(seed=1)
        g.new_level(7)
        g.player.gold = 9999
        g._open_shop()
        frame = strip_ansi(render.render_screen(g))
        self.assertIn('余7次', frame)


class FloorMoveLimitTest(unittest.TestCase):
    def test_floor_limit_grows_with_depth(self):
        limits = [floor_move_limit(d) for d in range(1, 31)]
        self.assertEqual(limits, sorted(limits))
        self.assertGreater(limits[0], FLOOR_MOVE_BASE)    # 上限不能太少
        self.assertGreater(limits[-1], limits[0] * 2)

    def test_new_level_resets_counter(self):
        g = Game(seed=2)
        self.assertEqual(g.floor_turns, 0)
        self.assertEqual(g.floor_limit, floor_move_limit(1))
        g.floor_turns = 50
        g.new_level(3)
        self.assertEqual(g.floor_turns, 0)
        self.assertEqual(g.floor_limit, floor_move_limit(3))
        self.assertTrue(any('行动上限' in txt for txt, _c in g.messages))

    def test_overstay_drains_hp_and_mp(self):
        g = Game(seed=2)
        _open_arena(g)
        p = g.player
        p.strength = 40
        p.intellect = 40
        p.hp = p.max_hp
        p.mp = p.max_mp
        g.floor_limit = 3
        g.floor_turns = 3                     # 已经用完上限
        hp0, mp0 = p.hp, p.mp
        g._end_player_turn()                  # 第 4 回合 → 超时流失
        self.assertEqual(g.floor_turns, 4)
        self.assertLess(p.hp, hp0)
        self.assertLess(p.mp, mp0)
        self.assertEqual(hp0 - p.hp, max(1, int(p.max_hp * OVERSTAY_HP_PCT / 100)))
        self.assertEqual(mp0 - p.mp, max(1, int(p.max_mp * OVERSTAY_MP_PCT / 100)))
        self.assertTrue(any('侵蚀' in txt for txt, _c in g.messages))
        # 没超过上限时不扣
        g2 = Game(seed=2)
        _open_arena(g2)
        p2 = g2.player
        p2.strength = 40
        p2.hp = p2.max_hp
        hp1 = p2.hp
        g2._end_player_turn()
        self.assertEqual(p2.hp, hp1)

    def test_overstay_can_kill_player(self):
        g = Game(seed=2)
        _open_arena(g)
        p = g.player
        p.hp = 1
        g.floor_limit = 0
        g._end_player_turn()
        self.assertEqual(g.status, 'dead')


class FloorClearedTest(unittest.TestCase):
    def test_message_when_all_monsters_cleared(self):
        g = Game(seed=3)
        _open_arena(g)
        p = g.player
        m1 = Monster(p.x + 1, p.y, '木桩', 'o', 'yellow', 1, 1, 1, 0, 1, gold=1)
        m2 = Monster(p.x - 1, p.y, '木桩', 'o', 'yellow', 1, 1, 1, 0, 1, gold=1)
        g.monsters = [m1, m2]
        g.messages.clear()
        m1.hp = 0
        g._on_monster_killed(m1)
        self.assertFalse(any('已全部清除' in txt for txt, _c in g.messages))
        self.assertEqual(g.monsters, [m2])
        m2.hp = 0
        g._on_monster_killed(m2)
        self.assertTrue(any('已全部清除' in txt for txt, _c in g.messages))
        # 只提示一次
        g.messages.clear()
        g._check_floor_cleared()
        self.assertFalse(any('已全部清除' in txt for txt, _c in g.messages))

    def test_new_level_resets_cleared_announcement(self):
        g = Game(seed=3)
        g.cleared_announced = True
        g.new_level(2)
        self.assertFalse(g.cleared_announced)


class LogCapacityTest(unittest.TestCase):
    def test_log_lines_increased(self):
        self.assertGreaterEqual(LOG_LINES, 20)
        g = Game(seed=4)
        for i in range(40):
            g.add_msg(f'消息{i}', 'white')
        self.assertEqual(len(g.messages), LOG_LINES)
        self.assertEqual(g.messages[-1][0], '消息39')
        self.assertEqual(g.messages[0][0], f'消息{40 - LOG_LINES}')

    def test_sidebar_shows_more_logs(self):
        from unittest import mock
        from game.ui import render, terminal
        from game.ui.text import strip_ansi
        terminal._COLOR = False
        g = Game(seed=4)
        g.messages.clear()
        for i in range(14):
            g.add_msg(f'日志{i}', 'white')
        with mock.patch.object(render, 'terminal_width', lambda: 140):
            frame = strip_ansi(render.render_screen(g))
        shown = [i for i in range(14) if f'日志{i}' in frame]
        self.assertGreaterEqual(len(shown), 12)   # 侧栏可显示至少 12 条日志 (旧版约 3~8 条)
        self.assertIn(13, shown)
        self.assertIn(1, shown)                   # 较早的消息仍可见


if __name__ == '__main__':
    unittest.main()
