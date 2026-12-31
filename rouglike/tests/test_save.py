# -*- coding: utf-8 -*-
"""存档系统 / 继续游戏 / 屏幕刷新 与 Ctrl+Q 退出测试。"""

import os
import tempfile
import unittest
from unittest import mock

from game import Game, persistence as save
from game.core.entities import Item
from game.game import QUIT_KEY
from game.ui import render, terminal


class _FakeOut:
    def __init__(self):
        self.data = ''

    def write(self, text):
        self.data += text

    def flush(self):
        pass


class SaveLoadTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.path = os.path.join(self.tmpdir, 'save.json')

    def tearDown(self):
        for name in os.listdir(self.tmpdir):
            os.remove(os.path.join(self.tmpdir, name))
        os.rmdir(self.tmpdir)
        terminal._COLOR = False

    def _play_some(self, seed=3):
        g = Game(seed=seed)
        g.player.gold = 123
        g.player.potions = 6
        g._learn_skill('heavy_strike')
        g._learn_skill('toughness')
        floor_item = Item(g.player.x, g.player.y, 'gold', 50)
        g.items.append(floor_item)
        g.step('d')
        g.step('a')
        return g

    def test_save_and_load_round_trip(self):
        g = self._play_some()
        g.player.hp = max(1, g.player.max_hp - 7)
        g.player.mp = max(0, g.player.max_mp - 3)
        self.assertTrue(save.save_game(g, self.path))
        self.assertTrue(save.has_save(self.path))

        loaded = save.load_game(self.path)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.status, 'running')
        self.assertEqual(loaded.depth, g.depth)
        self.assertEqual(loaded.grid, g.grid)
        self.assertEqual(loaded.explored, g.explored)
        self.assertEqual(loaded.merchant, g.merchant)
        self.assertEqual(loaded.merchant_seen, g.merchant_seen)
        self.assertEqual([(m.x, m.y, m.hp, m.max_hp, m.atk) for m in loaded.monsters],
                         [(m.x, m.y, m.hp, m.max_hp, m.atk) for m in g.monsters])
        self.assertEqual(loaded.rng.getstate(), g.rng.getstate())

        p, lp = g.player, loaded.player
        self.assertEqual((lp.x, lp.y, lp.hp, lp.mp), (p.x, p.y, p.hp, p.mp))
        self.assertEqual((lp.lvl, lp.exp, lp.exp_next, lp.gold, lp.potions),
                         (p.lvl, p.exp, p.exp_next, p.gold, p.potions))
        self.assertEqual(lp.skills, p.skills)
        self.assertEqual(lp.skill_levels, p.skill_levels)
        self.assertEqual(lp.mods, p.mods)
        self.assertEqual(lp.bag_items, p.bag_items)
        self.assertEqual(lp.bestiary, p.bestiary)
        # 视野在读取后重建
        self.assertIn((lp.x, lp.y), loaded.visible)

    def test_save_keeps_hazard_timers(self):
        from game.config import HAZARD
        g = self._play_some(seed=4)
        p = g.player
        g.grid[p.y][p.x + 1] = HAZARD
        g.hazards[(p.x + 1, p.y)] = 7
        self.assertTrue(save.save_game(g, self.path))
        loaded = save.load_game(self.path)
        self.assertEqual(loaded.hazards, {(p.x + 1, p.y): 7})

    def test_legacy_save_without_hazards_field_still_limits_acid(self):
        import json
        from game.config import HAZARD, HAZARD_TURNS
        g = self._play_some(seed=4)
        p = g.player
        g.grid[p.y][p.x + 1] = HAZARD
        self.assertTrue(save.save_game(g, self.path))
        with open(self.path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        data.pop('hazards')
        with open(self.path, 'w', encoding='utf-8') as f:
            json.dump(data, f)
        loaded = save.load_game(self.path)
        self.assertEqual(loaded.hazards, {(p.x + 1, p.y): HAZARD_TURNS})

    def test_loaded_game_continues_identically(self):
        g1 = self._play_some(seed=7)
        save.save_game(g1, self.path)
        g2 = save.load_game(self.path)
        for key in ('d', 's', 'w', 'a', 'd'):
            g1.step(key)
            g2.step(key)
        self.assertEqual((g1.player.x, g1.player.y), (g2.player.x, g2.player.y))
        self.assertEqual(g1.player.hp, g2.player.hp)
        self.assertEqual([(m.x, m.y, m.hp) for m in g1.monsters],
                         [(m.x, m.y, m.hp) for m in g2.monsters])

    def test_legacy_equipment_mana_shield_affix_is_stripped_on_load(self):
        from game.systems import equipment as equip_sys
        g = self._play_some(seed=5)
        p = g.player
        g._learn_skill('mana_shield')              # 技能提供的 50% 魔力护盾应保留
        item = equip_sys.generate_equipment(g.rng, 3, tier='epic', slot='armor')
        item['base_mods']['mana_shield'] = 4
        equip_sys.recalc(item)
        equip_sys.equip_item(p, item)
        bag_item = equip_sys.generate_equipment(g.rng, 3, tier='epic', slot='shoes')
        bag_item['base_mods']['mana_shield'] = 3
        equip_sys.recalc(bag_item)
        p.bag_items.append(bag_item)
        self.assertEqual(p.mods['mana_shield'], 54)
        self.assertTrue(save.save_game(g, self.path))

        lp = save.load_game(self.path).player
        for it in (lp.equipment['armor'], lp.bag_items[0]):
            self.assertNotIn('mana_shield', it['mods'])
            self.assertNotIn('mana_shield', it['base_mods'])
        self.assertEqual(lp.mods['mana_shield'], 50)     # 只扣掉已穿戴装备的 4%, 技能 50% 保留

    def test_save_keeps_shop_and_equipment_state(self):
        g = self._play_some(seed=5)
        p = g.player
        p.gold = 500
        g._open_shop()
        stock_before = [(it['name'], it['price']) for it in g.overlay['stock']]
        g.step('q')                      # 离开商店 (库存保留)
        self.assertTrue(save.save_game(g, self.path))
        loaded = save.load_game(self.path)
        self.assertIsNotNone(loaded.shop)
        self.assertEqual([(it['name'], it['price']) for it in loaded.shop['stock']], stock_before)

    def test_save_skips_when_overlay_open_or_game_over(self):
        g = Game(seed=1)
        g.step('c')
        self.assertFalse(save.save_game(g, self.path))
        g.step('c')
        g.status = 'dead'
        self.assertFalse(save.save_game(g, self.path))
        g.status = 'won'
        self.assertFalse(save.save_game(g, self.path))

    def test_quit_status_reloads_as_running(self):
        g = Game(seed=2)
        g.step(QUIT_KEY)
        self.assertEqual(g.status, 'quit')
        self.assertTrue(save.save_game(g, self.path))
        loaded = save.load_game(self.path)
        self.assertEqual(loaded.status, 'running')

    def test_missing_or_corrupt_save_returns_none(self):
        self.assertIsNone(save.load_game(self.path))
        with open(self.path, 'w', encoding='utf-8') as f:
            f.write('{not json')
        self.assertIsNone(save.load_game(self.path))
        with open(self.path, 'w', encoding='utf-8') as f:
            f.write('{"version": 999}')
        self.assertIsNone(save.load_game(self.path))

    def test_clear_save_and_env_path(self):
        env = {save.ENV_PATH: self.path}
        with mock.patch.dict(os.environ, env):
            g = Game(seed=2)
            self.assertTrue(save.save_game(g))
            self.assertTrue(save.has_save())
            self.assertIsNotNone(save.load_game())
            save.clear_save()
            self.assertFalse(save.has_save())
            self.assertIsNone(save.load_game())

    def test_play_game_autosaves_on_overlay_close_and_quit(self):
        from game import app
        g = Game(seed=1)
        keys = iter(['c', 'c', QUIT_KEY])
        with mock.patch.object(terminal, 'read_key', lambda: next(keys)), \
                mock.patch.object(terminal, 'draw', lambda screen: None):
            result = app.play_game(g, self.path)
        self.assertEqual(result, 'quit')
        self.assertTrue(os.path.exists(self.path))
        loaded = save.load_game(self.path)
        self.assertEqual(loaded.depth, g.depth)
        self.assertEqual((loaded.player.x, loaded.player.y), (g.player.x, g.player.y))

    def test_ask_continue_choices(self):
        from game import app
        g = Game(seed=1)
        for key, expected in (('\r', 'continue'), ('n', 'new'), (QUIT_KEY, 'quit')):
            with mock.patch.object(terminal, 'read_key', lambda k=key: k), \
                    mock.patch.object(terminal, 'draw', lambda screen: None):
                self.assertEqual(app.ask_continue(g), expected)
        frame = render.render_continue(g)
        self.assertIn('发现存档', frame)
        self.assertIn('Enter 继续游戏', frame)


class ScreenRefreshTest(unittest.TestCase):
    def test_draw_erases_old_line_tails(self):
        fake = _FakeOut()
        old_vt = terminal._VT
        terminal._VT = True
        try:
            with mock.patch.object(terminal.sys, 'stdout', fake):
                terminal.draw('第一行\n第二行')
        finally:
            terminal._VT = old_vt
        self.assertTrue(fake.data.startswith('\x1b[?25l\x1b[H'))
        self.assertIn('第一行\x1b[K', fake.data)
        self.assertIn('第二行\x1b[K', fake.data)
        self.assertIn('\r\n', fake.data)          # 每行回车换行, 防止旧行残留
        self.assertTrue(fake.data.endswith('\x1b[J'))

    def test_log_and_skill_lines_fit_terminal_width(self):
        from game.config import MAP_W, SIDEBAR_W
        from game.ui.text import display_width, strip_ansi
        g = Game(seed=1)
        g.messages.clear()
        g.add_msg('你升到了 3 级! 攻击 +2, 生命 +12  学会了一个非常非常长的技能名称不算短', 'white')
        with mock.patch.object(render, 'terminal_width', lambda: 80):
            narrow = render.render_screen(g).splitlines()
        for line in narrow:
            self.assertLessEqual(display_width(strip_ansi(line)), 78, strip_ansi(line))
        with mock.patch.object(render, 'terminal_width', lambda: 120):
            wide = render.render_screen(g).splitlines()
        limit = MAP_W + 2 + 1 + SIDEBAR_W
        for line in wide:
            self.assertLessEqual(display_width(strip_ansi(line)), limit, strip_ansi(line))


if __name__ == '__main__':
    unittest.main()
