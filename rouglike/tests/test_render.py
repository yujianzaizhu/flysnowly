# -*- coding: utf-8 -*-
"""渲染、拾取与药水测试。"""

import random
import unittest

from game import Game
from game.config import FLOOR, MAP_W, exp_for_level
from game.core.entities import Item
from game.ui import render, terminal
from game.ui.text import display_width, strip_ansi

MAP_LINE_COUNT = 2 + 17 + 3 + 2  # 状态栏 + 地图边框(17) + 日志 + 技能/提示


def _open_arena(game, cx=10, cy=10, half=2):
    for yy in range(cy - half, cy + half + 1):
        for xx in range(cx - half, cx + half + 1):
            game.grid[yy][xx] = FLOOR
    game.player.x, game.player.y = cx, cy
    game.monsters = []
    game.items = []
    game.update_fov()


class RenderTest(unittest.TestCase):
    def tearDown(self):
        terminal._COLOR = False

    def test_screen_layout_and_color_toggle(self):
        g = Game(seed=1)
        terminal._COLOR = False
        plain = render.render_screen(g)
        self.assertNotIn('\x1b', plain)
        self.assertIn('@', plain)
        self.assertEqual(len(plain.splitlines()), MAP_LINE_COUNT)

        terminal._COLOR = True
        colored = render.render_screen(g)
        self.assertIn('\x1b[', colored)
        self.assertIn('深度', colored)

    def test_overlay_panels_fit_border(self):
        g = Game(seed=42)
        p = g.player
        p.lvl = 4
        p.exp_next = exp_for_level(4)
        p.exp = p.exp_next - 1
        g._gain_exp(1)  # 触发 5 级转职
        frames = [render.render_screen(g)]
        g.step('1')
        frames.append(render.render_screen(g))
        p.gold = 200
        g.step('1')
        g._open_shop()
        frames.append(render.render_screen(g))
        for frame in frames:
            for line in frame.splitlines():
                if line.startswith('|') or line.startswith('+'):
                    self.assertEqual(display_width(strip_ansi(line)), MAP_W + 2)

    def test_title_screen(self):
        title = render.render_title()
        self.assertIn('肉鸽地牢', title)


class PickupTest(unittest.TestCase):
    def test_pickup_all_item_kinds(self):
        g = Game(seed=7)
        _open_arena(g)
        p = g.player
        g.items = [Item(11, 10, 'gold', 9), Item(11, 10, 'sword', 2),
                   Item(11, 10, 'armor', 1), Item(11, 10, 'potion', 0), Item(11, 10, 'mana', 0)]
        atk0, df0, gold0, pot0, mana0 = p.atk, p.df, p.gold, p.potions, p.mana_potions
        g.step('d')
        self.assertEqual(p.gold, gold0 + 9)
        self.assertEqual(p.atk, atk0 + 2)
        self.assertEqual(p.df, df0 + 1)
        self.assertEqual(p.potions, pot0 + 1)
        self.assertEqual(p.mana_potions, mana0 + 1)

    def test_heal_and_mana_potions(self):
        g = Game(seed=7)
        _open_arena(g)
        p = g.player
        p.hp = 10
        pot0 = p.potions
        g.step('p')
        self.assertEqual(p.hp, 10 + int(p.max_hp * 0.5))
        self.assertEqual(p.potions, pot0 - 1)
        p.mp = 1
        p.mana_potions = 1
        g.step('m')
        self.assertEqual(p.mp, 1 + max(8, int(p.max_mp * 0.6)))

    def test_potion_at_full_hp_does_not_consume_turn(self):
        g = Game(seed=7)
        _open_arena(g)
        p = g.player
        self.assertEqual(p.hp, p.max_hp)
        pot0 = p.potions
        g.step('p')
        self.assertEqual(p.potions, pot0)


if __name__ == '__main__':
    unittest.main()
