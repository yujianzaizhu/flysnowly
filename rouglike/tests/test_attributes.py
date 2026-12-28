# -*- coding: utf-8 -*-
"""属性系统、伤害类型/抗性、远程普攻 (~ 键) 与装备回血回蓝下调测试。"""

import random
import unittest

from game import Game
from game.config import FLOOR, exp_for_level
from game.core.entities import Monster
from game.data import attributes
from game.data.equipment import AFFIX_POOL, ATTR_MOD_KEYS, REGEN_SCALE
from game.data.skills import FLOAT_MODS, PCT_MODS, SKILLS
from game.systems import equipment as equip_sys
from game.systems import progression


def _open_arena(game, cx=10, cy=10, half=3):
    for yy in range(cy - half, cy + half + 1):
        for xx in range(cx - half, cx + half + 1):
            game.grid[yy][xx] = FLOOR
    game.player.x, game.player.y = cx, cy
    game.monsters = []
    game.items = []
    game.update_fov()


def _promote(game, pick, close=True):
    """升到 5 级并选择第 pick 个基础职业 (1 战士 / 2 法师 / 3 游侠)。"""
    p = game.player
    p.lvl = 4
    p.exp_next = exp_for_level(4)
    p.exp = p.exp_next - 1
    game._gain_exp(1)
    game.step(str(pick))
    if close:
        game.step('q')


class AttributeSystemTest(unittest.TestCase):
    def test_starting_attributes_and_derived_stats(self):
        g = Game(seed=1)
        p = g.player
        self.assertEqual((p.strength, p.dexterity, p.intellect), (4, 4, 4))
        # 未转职使用 generic 系数: 生命 = 力量*8 + 敏捷 + 智力
        self.assertEqual(p.max_hp, 8 * 4 + 4 + 4)
        self.assertEqual(p.max_mp, 4 + 4 + 6 * 4)
        self.assertEqual(p.atk, int((1.2 * 4 + 1.0 * 4 + 0.2 * 4)))
        self.assertGreater(p.max_mp, 0)
        self.assertGreaterEqual(p.df, 1)

    def test_class_coefficients_differ(self):
        base = {}
        for pick, lineage in ((1, 'warrior'), (2, 'mage'), (3, 'ranger')):
            g = Game(seed=1)
            p = g.player
            _promote(g, pick)
            p.strength = p.dexterity = p.intellect = 20
            base[lineage] = (p.atk, p.magic, p.max_hp, p.max_mp, p.df)
        war, mag, ran = base['warrior'], base['mage'], base['ranger']
        # 战士攻击与力量强相关 → 力量 20 时攻击最高
        self.assertGreater(war[0], ran[0])
        self.assertGreater(war[0], mag[0])
        # 游侠攻击与敏捷强相关 (同样 20 点属性, 略低于战士的力量收益)
        self.assertGreater(ran[0], mag[0])
        # 法伤与智力强相关 → 法师法伤最高
        self.assertGreater(mag[1], war[1])
        self.assertGreater(mag[1], ran[1])
        # 法力: 法师智力系数最高
        self.assertGreater(mag[3], ran[3])
        self.assertGreater(mag[3], war[3])
        # 生命: 战士力量系数最高
        self.assertGreater(war[2], mag[2])

    def test_attribute_gain_from_level_up_and_elixir(self):
        g = Game(seed=3)
        p = g.player
        before = (p.strength, p.dexterity, p.intellect)
        p.exp = p.exp_next - 1
        g._gain_exp(1)
        self.assertEqual(sum((p.strength, p.dexterity, p.intellect)) - sum(before) >= 2, True)
        str0 = p.strength
        progression.apply_attribute_gain(p, 'strength', 3)
        self.assertEqual(p.strength, str0 + 3)
        hp0 = p.max_hp
        progression.apply_attribute_gain(p, 'hp', 50)
        self.assertEqual(p.max_hp, hp0 + 50)

    def test_equipment_attribute_mods_apply(self):
        g = Game(seed=4)
        p = g.player
        item = {'kind': 'equipment', 'name': '力量之戒', 'slot': 'accessory', 'tier': 'gold',
                'quality': 'fine', 'level': 0, 'max_level': 0,
                'base_mods': {'strength': 4}, 'mods': {}}
        equip_sys.recalc(item)
        atk0, hp0 = p.atk, p.max_hp
        equip_sys.equip_item(p, item)
        self.assertEqual(p.attr('strength'), 4 + 4)
        self.assertGreater(p.atk, atk0)
        self.assertGreater(p.max_hp, hp0)


class EquipmentScalingTest(unittest.TestCase):
    def test_regen_affixes_scaled_to_about_twenty_percent(self):
        self.assertAlmostEqual(REGEN_SCALE, 0.2)
        self.assertAlmostEqual(AFFIX_POOL['hp_regen'], 0.2)
        self.assertAlmostEqual(AFFIX_POOL['mp_regen'], 0.2)
        self.assertAlmostEqual(AFFIX_POOL['lifesteal_hit'], 0.4)
        self.assertAlmostEqual(AFFIX_POOL['lifesteal_kill'], 0.6)

    def test_top_tier_item_numbers_are_bounded(self):
        rng = random.Random(7)
        worst = {}
        for _ in range(200):
            item = equip_sys.generate_equipment(rng, 30, tier='god', slot='armor')
            for k, v in item['mods'].items():
                worst[k] = max(worst.get(k, 0), v)
        # 百分比类词缀不再被神器/品质/铸造放大到几百 %
        for key in ('hp_pct', 'atk_pct', 'dodge', 'crit', 'dmg_reduce', 'spell_pct'):
            self.assertLessEqual(worst.get(key, 0), 40, key)
        # 回血/回蓝类词缀保持在小数级别
        for key in ('hp_regen', 'mp_regen', 'lifesteal_hit', 'lifesteal_kill'):
            self.assertLessEqual(worst.get(key, 0), 3, key)
        self.assertGreater(worst.get('strength', 0), 0)     # 属性词缀也会出现

    def test_attr_affixes_in_pool(self):
        for key in ATTR_MOD_KEYS:
            self.assertIn(key, AFFIX_POOL)
        self.assertTrue(set(FLOAT_MODS) & set(PCT_MODS))


class DamageTypeTest(unittest.TestCase):
    def _arena_with(self, game, df=0, **kw):
        _open_arena(game)
        m = Monster(11, 10, '木桩', 'o', 'yellow', 10 ** 6, 10 ** 6, 1, df, 1, **kw)
        game.monsters = [m]
        return m

    def test_true_damage_ignores_defense_and_resist(self):
        g = Game(seed=5)
        m = self._arena_with(g, df=50, phys_res=60)
        p = g.player
        g.rng = random.Random(0)
        phys = sum(g._strike_monster(m, mult=1.0, dmg_type='physical')[0] for _ in range(40))
        true = sum(g._strike_monster(m, mult=1.0, dmg_type='true')[0] for _ in range(40))
        self.assertGreater(true, phys * 3)

    def test_physical_and_magic_resistance(self):
        g = Game(seed=5)
        p = g.player
        g.rng = random.Random(1)
        m = self._arena_with(g, phys_res=60, magic_res=0)
        phys = sum(g._strike_monster(m, mult=1.0, dmg_type='physical')[0] for _ in range(30))
        m2 = self._arena_with(g, phys_res=0, magic_res=60)
        magic = sum(g._strike_monster(m2, mult=1.0, dmg_type='magic')[0] for _ in range(30))
        m3 = self._arena_with(g)
        base_phys = sum(g._strike_monster(m3, mult=1.0, dmg_type='physical')[0] for _ in range(30))
        m4 = self._arena_with(g)
        base_magic = sum(g._strike_monster(m4, mult=1.0, dmg_type='magic')[0] for _ in range(30))
        self.assertLess(phys, base_phys)
        self.assertLess(magic, base_magic)

    def test_magic_refraction_and_reflection(self):
        g = Game(seed=6)
        p = g.player
        g.rng = random.Random(2)
        # 魔法折射: 距离越远伤害越低
        near = self._arena_with(g, magic_refract=20)
        near.x, near.y = p.x + 1, p.y
        dmg_near = sum(g._strike_monster(near, mult=1.0, dmg_type='magic')[0] for _ in range(30))
        far = self._arena_with(g, magic_refract=20)
        far.x, far.y = p.x + 4, p.y
        dmg_far = sum(g._strike_monster(far, mult=1.0, dmg_type='magic')[0] for _ in range(30))
        self.assertLess(dmg_far, dmg_near)

        # 魔法反射: 概率把部分法术伤害反弹给施法者
        reflect = self._arena_with(g, magic_reflect=100)
        p.hp = p.max_hp
        hp0 = p.hp
        g._strike_monster(reflect, mult=1.0, dmg_type='magic')
        self.assertLess(p.hp, hp0)

    def test_crit_resistance_reduces_crit_damage(self):
        g = Game(seed=7)
        p = g.player
        p.mods['crit'] = 200                 # 提高暴击率 (属性暴击只作用于普通攻击)
        p.mods['crit_mult'] = 200
        g.rng = random.Random(3)
        normal = self._arena_with(g, crit_res=0)
        warded = self._arena_with(g, crit_res=80)
        d1 = sum(g._strike_monster(normal, mult=1.0)[0] for _ in range(30))
        d2 = sum(g._strike_monster(warded, mult=1.0)[0] for _ in range(30))
        self.assertLess(d2, d1)

    def test_heal_res_reduces_lifesteal(self):
        g = Game(seed=8)
        p = g.player
        p.mods['lifesteal_hit'] = 50
        p.hp = 1
        g.rng = random.Random(4)
        m = self._arena_with(g, heal_res=0)
        healed_plain = g._strike_monster(m, mult=1.0)[2]
        p.hp = 1
        m2 = self._arena_with(g, heal_res=80)
        healed_warded = g._strike_monster(m2, mult=1.0)[2]
        self.assertGreater(healed_plain, 0)
        self.assertLess(healed_warded, healed_plain)


class RangedAttackTest(unittest.TestCase):
    def test_ranger_ranged_attack(self):
        g = Game(seed=9)
        _promote(g, 3)                      # 游侠
        p = g.player
        self.assertEqual(p.attack_range, 4)
        self.assertEqual(p.basic_dmg_type, 'physical')
        _open_arena(g, cx=10, cy=10, half=6)
        target = Monster(14, 10, '木桩', 'o', 'yellow', 500, 500, 1, 0, 1)   # 距离 4
        g.monsters = [target]
        g.visible = {(target.x, target.y), (p.x, p.y)}
        g.rng = random.Random(0)
        g.step('~')
        self.assertLess(target.hp, 500)
        self.assertEqual((p.x, p.y), (10, 10))       # 原地攻击, 不移动

    def test_mage_ranged_attack_is_magic(self):
        g = Game(seed=10)
        _promote(g, 2)                      # 法师
        p = g.player
        self.assertEqual(p.attack_range, 3)
        self.assertEqual(p.basic_dmg_type, 'magic')
        _open_arena(g, cx=10, cy=10, half=6)
        resistant = Monster(13, 10, '魔免木桩', 'o', 'yellow', 5000, 5000, 1, 0, 1, magic_res=80)
        g.monsters = [resistant]
        g.visible = {(resistant.x, resistant.y), (p.x, p.y)}
        g.rng = random.Random(0)
        g.step('~')
        loss = 5000 - resistant.hp
        self.assertGreater(loss, 0)
        self.assertLess(loss, p.magic)        # 被魔法抗性削减

    def test_warrior_can_only_melee(self):
        g = Game(seed=11)
        _promote(g, 1)                      # 战士
        p = g.player
        self.assertEqual(p.attack_range, 1)
        _open_arena(g, cx=10, cy=10, half=4)
        target = Monster(12, 10, '木桩', 'o', 'yellow', 500, 500, 1, 0, 1)
        g.monsters = [target]
        g.visible = {(target.x, target.y), (p.x, p.y)}
        g.step('~')
        self.assertEqual(target.hp, 500)      # 战士不能用 ~ 远程攻击
        self.assertTrue(any('只能近身攻击' in txt for txt, _c in g.messages))

    def test_ranged_dodge_against_arrow(self):
        g = Game(seed=12)
        _promote(g, 3)
        p = g.player
        _open_arena(g, cx=10, cy=10, half=6)
        g.rng = random.Random(5)
        dodges = 0
        for _ in range(60):
            m = Monster(13, 10, '灵巧木桩', 'o', 'yellow', 10 ** 6, 10 ** 6, 1, 0, 1, ranged_dodge=100)
            g.monsters = [m]
            _, _, _, dodged = g._strike_monster(m, mult=1.0, ranged=True)
            if dodged:
                dodges += 1
        self.assertGreater(dodges, 40)        # 远程攻击被远程闪避

    def test_skill_damage_types_declared(self):
        # 新增技能种类: 真实伤害 / 元素法术 / 技能暴击
        self.assertEqual(SKILLS['true_cleave']['dmg_type'], 'true')
        self.assertEqual(SKILLS['pierce_arrow']['dmg_type'], 'true')
        self.assertEqual(SKILLS['void_pierce']['dmg_type'], 'true')
        self.assertEqual(SKILLS['fireball']['dmg_type'], 'magic')
        self.assertEqual(SKILLS['fireball']['element'], 'fire')
        self.assertEqual(SKILLS['heavy_strike']['dmg_type'], 'physical')
        self.assertIn('skill_crit', SKILLS['g_skill_crit']['mods'])
        self.assertIn('skill_crit', SKILLS['spell_insight']['mods'])
        for sid, sk in SKILLS.items():
            if sk['type'] == 'active':
                self.assertIn(sk.get('dmg_type'), ('physical', 'magic', 'true'), sid)


class BestiaryResistTest(unittest.TestCase):
    def test_bestiary_records_resist_traits(self):
        g = Game(seed=13)
        m = Monster(5, 5, '抗性怪', 't', 'white', 500, 500, 10, 0, 10, base_name='抗性怪',
                    phys_res=20, magic_res=30, elem_res=15, crit_res=25, heal_res=40,
                    ranged_dodge=35, phys_refract=10, magic_refract=12, magic_reflect=20, regen=5)
        g._record_bestiary(m)
        names = {sk['name'] for sk in g.player.bestiary['抗性怪']['skills']}
        for expected in ('物理抗性', '魔法抗性', '元素抗性', '暴击减免', '重伤', '远程闪避',
                         '物理折射', '魔法折射', '魔法反射', '再生'):
            self.assertIn(expected, names)


class AttributeDisplayTest(unittest.TestCase):
    def test_character_panel_shows_attributes_and_damage_types(self):
        from game.ui import render, terminal
        from game.ui.text import strip_ansi
        terminal._COLOR = False
        g = Game(seed=14)
        p = g.player
        p.strength, p.dexterity, p.intellect = 7, 9, 11
        g._learn_skill('fireball')
        g.step('c')
        frame = strip_ansi(render.render_screen(g))
        self.assertIn('力量 7', frame)
        self.assertIn('敏捷 9', frame)
        self.assertIn('智力 11', frame)
        self.assertIn('法伤', frame)
        self.assertIn('法术·火', frame)


if __name__ == '__main__':
    unittest.main()
