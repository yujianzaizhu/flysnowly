# -*- coding: utf-8 -*-
"""渲染、拾取与药水测试。"""

import random
import unittest
from unittest import mock

from game import Game
from game.config import FLOOR, MAP_H, MAP_W, SIDEBAR_W, TOP_LOG_LINES, WALL, exp_for_level
from game.core.entities import Item
from game.ui import render, terminal
from game.ui.text import display_width, strip_ansi

MAP_LINE_COUNT = 2 + (MAP_H + 2) + TOP_LOG_LINES + 2  # 窄终端: 状态栏 + 地图边框 + 日志 + 技能/提示
SIDE_WIDTH = MAP_W + 2 + 1 + SIDEBAR_W                # 宽终端: 地图 + 右侧栏


def assert_panel_borders(test, frame):
    """面板边框行宽度必须等于地图宽 (窄布局) 或 地图 + 侧栏 (宽布局)。"""
    for line in frame.splitlines():
        if line.startswith('|') or line.startswith('+'):
            test.assertIn(display_width(strip_ansi(line)), (MAP_W + 2, SIDE_WIDTH), repr(line))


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
        with mock.patch.object(render, 'terminal_width', lambda: 80):
            plain = render.render_screen(g)
        self.assertNotIn('\x1b', plain)
        self.assertIn('@', plain)
        self.assertEqual(len(plain.splitlines()), MAP_LINE_COUNT)

        terminal._COLOR = True
        with mock.patch.object(render, 'terminal_width', lambda: 80):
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
            assert_panel_borders(self, frame)

    def test_title_screen(self):
        title = render.render_title()
        self.assertIn('肉鸽地牢', title)


class UiDetailTest(unittest.TestCase):
    """血蓝条 / 怪物难度配色 / 面板完整显示 (分页与折行)。"""

    def tearDown(self):
        terminal._COLOR = False

    def test_hp_mp_bars(self):
        g = Game(seed=1)
        p = g.player
        p.hp = p.max_hp // 2
        p.mp = 0
        terminal._COLOR = False
        frame = render.render_screen(g)
        self.assertIn('HP [', frame)
        self.assertIn('MP [', frame)
        self.assertIn('█', frame)
        self.assertIn('░', frame)
        self.assertEqual(render._bar(p.max_hp, p.max_hp, 10).count('█'), 10)
        self.assertEqual(render._bar(p.max_hp // 2, p.max_hp, 10).count('█'), 5)
        self.assertEqual(render._bar(0, p.max_hp, 10).count('░'), 10)
        # 属性面板同样显示血蓝条
        g.step('c')
        panel = render.render_screen(g)
        self.assertIn('HP [', panel)
        self.assertIn('MP [', panel)

    def test_monster_color_by_grade(self):
        from game.data.monsters import GRADE_COLORS, HIDDEN_BOSS_COLOR, display_color
        base = 'green'
        self.assertEqual(display_color('normal', None, base), base)
        self.assertEqual(display_color('elite', None, base), GRADE_COLORS['elite'])
        self.assertEqual(display_color('head', None, base), GRADE_COLORS['head'])
        self.assertEqual(display_color('lord', None, base), GRADE_COLORS['lord'])
        self.assertEqual(display_color('lord', 'hidden_boss', base), HIDDEN_BOSS_COLOR)
        self.assertEqual(display_color('lord', 'final_boss', base), 'bright_red')
        self.assertEqual(len({GRADE_COLORS['elite'], GRADE_COLORS['head'], GRADE_COLORS['lord']}), 3)

    def test_map_uses_grade_color(self):
        import random

        from game.core.dungeon import make_monster
        from game.data.monsters import GRADE_COLORS, MONSTER_TEMPLATES, display_color
        from game.ui.terminal import COLORS
        g = Game(seed=7)
        _open_arena(g, cx=10, cy=10)
        rng = random.Random(1)
        monster = make_monster(rng, MONSTER_TEMPLATES[2], 3, 11, 10, 'head')
        g.monsters = [monster]
        g.update_fov()
        terminal._COLOR = True
        frame = render.render_screen(g)
        code = COLORS[display_color(monster.grade, monster.kind, monster.color)]
        self.assertIn('\x1b[1;%sm%s' % (code, monster.sym), frame)
        self.assertEqual(display_color(monster.grade, monster.kind, monster.color), GRADE_COLORS['head'])

    def test_character_panel_pages_all_equipment(self):
        from game.data.equipment import SLOTS
        from game.systems import equipment as equip_sys
        g = Game(seed=3)
        p = g.player
        rng = random.Random(5)
        for slot, _label in SLOTS:
            equip_sys.equip_item(p, equip_sys.generate_equipment(rng, 10, tier='god', slot=slot))
        g.step('c')
        pages = []
        for _ in range(5):
            pages.append(strip_ansi(render.render_screen(g)))
            if g.overlay['page'] + 1 >= g.overlay['pages']:
                break
            g.step('d')
        joined = '\n'.join(pages)
        for slot, label in SLOTS:
            self.assertIn(label, joined)
            item = p.equipment[slot]
            self.assertIn(equip_sys.full_name(item), joined)
            for part in equip_sys.mods_text(item).split(', '):
                self.assertIn(part, joined)
        self.assertNotIn('…', joined)
        for frame in pages:
            assert_panel_borders(self, frame)

    def test_skill_bar_shows_every_skill(self):
        from game.data.skills import SKILLS
        from game.systems import progression
        g = Game(seed=4)
        p = g.player
        sids = ('heavy_strike', 'whirlwind', 'battle_cry', 'toughness', 'iron_wall', 'race_rat')
        for sid in sids:
            self.assertEqual(progression.learn_skill(p, sid)[0], 'learned')
        terminal._COLOR = False
        frame = render.render_screen(g)
        for sid in sids:
            self.assertIn(SKILLS[sid]['name'], frame)
        for line in render._skill_lines(g):
            self.assertLessEqual(display_width(strip_ansi(line)), MAP_W + 16)

    def test_shop_panel_shows_all_items(self):
        g = Game(seed=11)
        p = g.player
        p.lvl = 12
        p.gold = 5000
        g.depth = 10
        g._open_shop()
        frame = strip_ansi(render.render_screen(g))
        self.assertEqual(len(g.overlay['stock']), 7)
        for item in g.overlay['stock']:
            self.assertIn(item['name'], frame)
        assert_panel_borders(self, frame)

    def test_merchant_symbol_stays_lit_once_seen(self):
        g = Game(seed=6)
        mx, my = g.merchant
        terminal._COLOR = False
        g.explored.add((mx, my))
        g.visible = set()
        g.merchant_seen = False
        rows = [strip_ansi(r) for r in render._build_map_lines(g)]
        self.assertEqual(rows[my + 1][mx + 1], '.')

        # 走到商人旁边 → 商人进入视野并被记住
        spot = None
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = mx + dx, my + dy
            if g.grid[ny][nx] != WALL:
                spot = (nx, ny)
                break
        self.assertIsNotNone(spot)
        g.player.x, g.player.y = spot
        g.update_fov()
        self.assertTrue(g.merchant_seen)

        # 离开视野 (玩家挪远, 商人不在可见集合内) 后依然常亮显示
        g.player.x, g.player.y = g.monsters[0].x, g.monsters[0].y
        g.visible = set()
        rows = [strip_ansi(r) for r in render._build_map_lines(g)]
        self.assertEqual(rows[my + 1][mx + 1], '&')

    def test_stairs_stay_lit_after_explored(self):
        from game.config import STAIRS
        g = Game(seed=1)
        stairs = next((x, y) for y in range(MAP_H) for x in range(MAP_W) if g.grid[y][x] == STAIRS)
        g.explored.add(stairs)
        g.visible = set()
        terminal._COLOR = True
        rows = render._build_map_lines(g)
        row = rows[stairs[1] + 1]
        self.assertIn('\x1b[1;93m>', row)       # bright_yellow 常亮
        terminal._COLOR = False
        rows = render._build_map_lines(g)
        self.assertEqual(strip_ansi(rows[stairs[1] + 1])[stairs[0] + 1], '>')

    def test_character_panel_shows_bag_slots(self):
        g = Game(seed=6)
        p = g.player
        p.potions = 3
        p.mana_potions = 2
        terminal._COLOR = False
        g.step('c')
        frame = render.render_screen(g)
        self.assertIn('背包 2/10', frame)
        self.assertIn('治疗药水 3/10', frame)
        self.assertIn('法力药水 2/10', frame)


class PickupTest(unittest.TestCase):
    def test_pickup_all_item_kinds(self):
        g = Game(seed=7)
        _open_arena(g)
        p = g.player
        weapon = {
            'kind': 'equipment', 'name': '铁剑', 'slot': 'weapon', 'tier': 'silver', 'quality': 'common',
            'level': 0, 'max_level': 0, 'base_mods': {'atk': 4}, 'mods': {'atk': 4},
        }
        g.items = [Item(11, 10, 'gold', 9), Item(11, 10, 'equip', 0, payload=weapon),
                   Item(11, 10, 'potion', 0), Item(11, 10, 'mana', 0)]
        atk0, gold0, pot0, mana0 = p.atk, p.gold, p.potions, p.mana_potions
        g.step('d')
        self.assertEqual(p.gold, gold0 + 9)
        self.assertEqual(p.atk, atk0 + 4)
        self.assertEqual(p.equipment['weapon']['name'], '铁剑')
        self.assertEqual(p.potions, pot0 + 1)
        self.assertEqual(p.mana_potions, mana0 + 1)

    def test_pickup_duplicate_equipment_converts_to_gold(self):
        g = Game(seed=7)
        _open_arena(g)
        p = g.player
        weapon = {
            'kind': 'equipment', 'name': '铁剑', 'slot': 'weapon', 'tier': 'silver', 'quality': 'common',
            'level': 0, 'max_level': 0, 'base_mods': {'atk': 4}, 'mods': {'atk': 4},
        }
        from game.systems import equipment as equip_sys
        equip_sys.equip_item(p, dict(weapon))
        g.items = [Item(11, 10, 'equip', 0, payload=weapon)]
        gold0 = p.gold
        g.step('d')
        self.assertGreater(p.gold, gold0)
        self.assertEqual(p.equipment['weapon']['name'], '铁剑')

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


class PanelTest(unittest.TestCase):
    def tearDown(self):
        terminal._COLOR = False

    def _assert_border(self, frame):
        assert_panel_borders(self, frame)

    def test_character_overlay(self):
        from game.systems import equipment as equip_sys
        g = Game(seed=1)
        p = g.player
        item = {'kind': 'equipment', 'name': '铁剑', 'slot': 'weapon', 'tier': 'silver', 'quality': 'fine',
                'level': 0, 'max_level': 0, 'base_mods': {'atk': 4}, 'mods': {'atk': 5}}
        equip_sys.equip_item(p, item)
        g._learn_skill('toughness')
        g.step('c')
        self.assertEqual(g.overlay['type'], 'character')
        frame = render.render_screen(g)
        self.assertIn('人物属性', frame)
        self.assertIn('坚韧', frame)
        self.assertIn('最大生命 +16%', frame)      # 技能说明按当前等级显示
        self._assert_border(frame)
        # 装备从第 2 页开始显示
        self.assertNotIn('铁剑', frame)
        g.step('d')
        self.assertEqual(g.overlay['page'], 1)
        frame2 = render.render_screen(g)
        self.assertIn('铁剑', frame2)
        self.assertIn('武器', frame2)
        self._assert_border(frame2)
        g.step('c')
        self.assertIsNone(g.overlay)
        self.assertEqual(g.status, 'running')

    def test_bestiary_overlay_and_paging(self):
        g = Game(seed=2)
        g.step('b')
        self.assertEqual(g.overlay['type'], 'bestiary')
        frame = render.render_screen(g)
        self.assertIn('怪物图鉴', frame)
        self._assert_border(frame)
        g.step('q')
        self.assertIsNone(g.overlay)

        # 记录 BESTIARY_PAGE_SIZE + 1 个种族, 验证翻页
        from game.config import BESTIARY_PAGE_SIZE
        from game.core.dungeon import make_monster
        from game.data.monsters import MONSTER_TEMPLATES
        import random
        rng = random.Random(1)
        for tpl in MONSTER_TEMPLATES[:BESTIARY_PAGE_SIZE + 1]:
            g._record_bestiary(make_monster(rng, tpl, 1, 0, 0))
        g.step('b')
        frame1 = render.render_screen(g)
        first_name = MONSTER_TEMPLATES[0][0]
        self.assertIn(first_name, frame1)
        self.assertGreater(g.overlay['pages'], 1)
        seen = frame1
        pages = g.overlay['pages']
        for _ in range(pages - 1):
            g.step('d')
            frame = render.render_screen(g)
            self._assert_border(frame)
            seen += frame
        self.assertIn(MONSTER_TEMPLATES[BESTIARY_PAGE_SIZE][0], seen)
        self.assertEqual(g.overlay['page'], pages - 1)
        g.step('d')                       # 翻页循环回到第 1 页
        self.assertEqual(g.overlay['page'], 0)
        g.step('q')
        self.assertIsNone(g.overlay)


class SidebarLayoutTest(unittest.TestCase):
    """右侧栏布局: 状态 + 多行日志, 窄终端退回上下布局。"""

    def setUp(self):
        terminal._COLOR = False
        self._patch = mock.patch.object(render, 'terminal_width', lambda: 120)
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self.addCleanup(setattr, terminal, '_COLOR', False)

    def test_sidebar_shows_status_and_long_log(self):
        g = Game(seed=1)
        g.messages.clear()
        for i in range(8):
            g.add_msg(f'第{i}条日志', 'white')
        frame = render.render_screen(g)
        lines = frame.splitlines()
        self.assertIn('状态', lines[0])
        self.assertIn('日志', frame)
        self.assertIn('深度 1/', frame)
        self.assertIn('HP', frame)
        self.assertIn('攻', frame)
        self.assertIn('命', frame)
        # 侧栏让旧日志也能看到 (上下布局只有 3 行)
        for i in range(1, 8):
            self.assertIn(f'第{i}条日志', frame)
        for line in lines[:MAP_H + 2]:
            self.assertEqual(display_width(line), SIDE_WIDTH, repr(line))
        self.assertLessEqual(display_width(lines[MAP_H + 2]), SIDE_WIDTH)
        self.assertEqual(len(lines), MAP_H + 2 + 2)

    def test_sidebar_with_overlay_keeps_same_height(self):
        g = Game(seed=2)
        g.step('c')
        lines = render.render_screen(g).splitlines()
        self.assertEqual(len(lines), MAP_H + 2 + 2)
        for line in lines[:MAP_H + 2]:
            self.assertEqual(display_width(strip_ansi(line)), SIDE_WIDTH, repr(line))
        self.assertIn('日志', '\n'.join(lines))

    def test_sidebar_log_wraps_long_messages(self):
        g = Game(seed=3)
        g.messages.clear()
        g.add_msg('你击败了深渊恶魔, 获得了 120 经验与 35 金币, 还捡到一件装备', 'white')
        frame = render.render_screen(g)
        self.assertIn('深渊恶魔', frame)
        self.assertIn('金币', frame)
        for line in frame.splitlines():
            self.assertLessEqual(display_width(strip_ansi(line)), SIDE_WIDTH)

    def test_narrow_terminal_falls_back_to_top_layout(self):
        g = Game(seed=4)
        g.messages.clear()
        for i in range(6):
            g.add_msg(f'消息{i}', 'white')
        with mock.patch.object(render, 'terminal_width', lambda: 80):
            frame = render.render_screen(g)
        self.assertNotIn('日志', frame)
        self.assertIn('深度 1/', frame.splitlines()[0])
        self.assertEqual(len(frame.splitlines()), MAP_LINE_COUNT)
        # 上下布局只显示最新的 TOP_LOG_LINES 条
        self.assertIn('消息5', frame)
        self.assertNotIn('消息0', frame)
        for line in frame.splitlines():
            self.assertLessEqual(display_width(strip_ansi(line)), 78, strip_ansi(line))


if __name__ == '__main__':
    unittest.main()
