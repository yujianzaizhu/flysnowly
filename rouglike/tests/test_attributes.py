# -*- coding: utf-8 -*-
"""属性系统、伤害类型/抗性、远程普攻 (~ 键) 与装备回血回蓝下调测试。"""

import random
import unittest

from game import Game
from game.config import FLOOR, exp_for_level
from game.core.entities import Monster
from game.data import attributes
from game.data.equipment import AFFIX_POOL, ATTR_MOD_KEYS, REGEN_SCALE, TIERS
from game.data.skills import FLOAT_MODS, PCT_MODS, SKILLS
from game.systems import equipment as equip_sys
from game.systems import progression, shop as shop_sys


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

    def test_equipment_never_rolls_mana_shield(self):
        # 魔力护盾只来自法师技能 (mana_shield / arcane_body), 装备词缀不再提供
        self.assertNotIn('mana_shield', AFFIX_POOL)
        rng = random.Random(11)
        for _ in range(200):
            item = equip_sys.generate_equipment(rng, 30)
            self.assertNotIn('mana_shield', item['mods'])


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

    def test_ranged_key_aliases_from_chinese_ime(self):
        # 中文输入法下按 ~ 键会输入间隔号「·」; 全角模式下是「～」/「｀」
        for key in ('`', '·', '～', '｀'):
            g = Game(seed=9)
            _promote(g, 3)                      # 游侠
            p = g.player
            _open_arena(g, cx=10, cy=10, half=6)
            target = Monster(13, 10, '木桩', 'o', 'yellow', 500, 500, 1, 0, 1)   # 距离 3
            g.monsters = [target]
            g.visible = {(target.x, target.y), (p.x, p.y)}
            g.rng = random.Random(0)
            g.step(key)
            self.assertLess(target.hp, 500, key)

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
        self.assertIn('命中', frame)
        self.assertIn('穿透', frame)


class HitAndResistCounterTest(unittest.TestCase):
    """主属性命中对抗闪避, 以及各类对抗怪物抗性的技能与效果。"""

    def test_hit_chance_from_primary_attribute(self):
        g = Game(seed=1)
        p = g.player
        base = p.hit_chance
        for pick, attr in ((1, 'strength'), (2, 'intellect'), (3, 'dexterity')):
            g = Game(seed=1)
            _promote(g, pick)
            p = g.player
            before = p.hit_chance
            setattr(p, attr, getattr(p, attr) + 20)
            self.assertGreater(p.hit_chance, before, attr)

    def test_player_hit_counteracts_monster_dodge(self):
        g = Game(seed=5)
        p = g.player
        _open_arena(g)
        g.rng = random.Random(0)

        def dodges(hit_bonus):
            p.mods['hit'] = hit_bonus
            count = 0
            for _ in range(120):
                m = Monster(11, 10, '灵巧木桩', 'o', 'yellow', 10 ** 6, 10 ** 6, 1, 0, 1, dodge=40)
                g.monsters = [m]
                if g._strike_monster(m, mult=1.0)[3]:
                    count += 1
            return count

        low = dodges(0)
        high = dodges(30)
        self.assertGreater(low, high + 10)
        self.assertEqual(dodges(90), 0)        # 命中足够高时完全不会闪避

    def test_monster_hit_reduces_player_dodge(self):
        g = Game(seed=6)
        p = g.player
        _open_arena(g)
        p.mods['dodge'] = 60
        p.mods['df'] = -100
        p.mods['hp'] = 10000
        g.rng = random.Random(1)

        def dodged(monster_hit):
            count = 0
            for _ in range(150):
                p.hp = p.max_hp
                m = Monster(11, 10, '木桩', 'o', 'yellow', 999, 999, 10, 0, 1, hit=monster_hit)
                g.monsters = [m]
                g._monster_attack(m)
                if p.hp == p.max_hp:
                    count += 1
            return count

        self.assertGreater(dodged(0), dodged(40))

    def test_penetration_reduces_monster_resistance(self):
        g = Game(seed=7)
        p = g.player
        p.strength = p.dexterity = p.intellect = 60     # 让伤害足够大, 便于比较抗性削减
        _open_arena(g)
        g.rng = random.Random(2)

        def total(dmg_type, pen_mod, pen_value):
            p.mods['phys_pen'] = p.mods['magic_pen'] = p.mods['elem_pen'] = 0
            p.mods[pen_mod] = pen_value
            g.rng = random.Random(2)
            out = 0
            for _ in range(40):
                m = Monster(11, 10, '抗性木桩', 'o', 'yellow', 10 ** 6, 10 ** 6, 1, 0, 1,
                            phys_res=50, magic_res=50, elem_res=50)
                g.monsters = [m]
                out += g._strike_monster(m, mult=1.0, dmg_type=dmg_type, elemental=True)[0]
            return out

        for dmg_type, pen_mod in (('physical', 'phys_pen'), ('magic', 'magic_pen')):
            base = total(dmg_type, pen_mod, 0)
            with_pen = total(dmg_type, pen_mod, 30)
            self.assertGreater(with_pen, base, dmg_type)

    def test_refract_and_reflect_resist(self):
        g = Game(seed=8)
        p = g.player
        _open_arena(g, cx=10, cy=10, half=6)
        g.rng = random.Random(3)
        far = Monster(14, 10, '折射木桩', 'o', 'yellow', 10 ** 6, 10 ** 6, 1, 0, 1, magic_refract=20)
        g.monsters = [far]
        p.mods['refract_resist'] = 0
        base = sum(g._strike_monster(far, mult=1.0, dmg_type='magic')[0] for _ in range(30))
        p.mods['refract_resist'] = 100
        resisted = sum(g._strike_monster(far, mult=1.0, dmg_type='magic')[0] for _ in range(30))
        self.assertGreater(resisted, base)

        # 反射抵抗削弱魔法反射概率
        p.hp = p.max_hp
        p.mods['reflect_resist'] = 0
        hp0 = p.hp
        for _ in range(20):
            m = Monster(11, 10, '反射木桩', 'o', 'yellow', 10 ** 6, 10 ** 6, 1, 0, 1, magic_reflect=100)
            g.monsters = [m]
            g._strike_monster(m, mult=1.0, dmg_type='magic')
        self.assertLess(p.hp, hp0)
        p.hp = p.max_hp
        p.mods['reflect_resist'] = 100
        hp1 = p.hp
        for _ in range(20):
            m = Monster(11, 10, '反射木桩', 'o', 'yellow', 10 ** 6, 10 ** 6, 1, 0, 1, magic_reflect=100)
            g.monsters = [m]
            g._strike_monster(m, mult=1.0, dmg_type='magic')
        self.assertEqual(p.hp, hp1)

    def test_counter_skills_exist_with_moderate_values(self):
        # 对抗抗性的技能: 穿甲/破法/碎甲/命中/折射抵抗/反射抵抗, 数值保持温和 (<=8)
        counter_mods = {'hit', 'phys_pen', 'magic_pen', 'elem_pen', 'refract_resist', 'reflect_resist'}
        found = {}
        for sid, sk in SKILLS.items():
            if sk['type'] == 'passive':
                for key in counter_mods & set(sk.get('mods', {})):
                    found[key] = max(found.get(key, 0), sk['mods'][key])
                    self.assertLessEqual(sk['mods'][key], 15, (sid, key))
                    if key in ('hit', 'phys_pen', 'magic_pen', 'elem_pen'):
                        self.assertLessEqual(sk['mods'][key], 8, (sid, key))
            if sk.get('debuff'):
                key, value, turns = sk['debuff']
                self.assertIn(key, ('phys_res', 'magic_res', 'elem_res', 'dodge'))
                self.assertLessEqual(value, 15, sid)
                self.assertGreaterEqual(turns, 2)
        for key in counter_mods:
            self.assertIn(key, found, key)
        for sid in ('armor_crush', 'spell_break', 'shatter_shot', 'shadow_pierce', 'death_mark'):
            self.assertIn('debuff', SKILLS[sid], sid)

    def test_skill_debuff_lowers_resist_and_expires(self):
        from game.config import STATUS_TURN_BONUS
        g = Game(seed=9)
        p = g.player
        _open_arena(g)
        p.mp = 50
        g._learn_skill('armor_crush')
        m = Monster(11, 10, '重甲木桩', 'o', 'yellow', 10 ** 6, 10 ** 6, 1, 0, 1, phys_res=30)
        g.monsters = [m]
        g.visible = {(m.x, m.y), (p.x, p.y)}
        g._cast_skill('armor_crush')
        self.assertEqual(m.eff('phys_res'), 30 - 12)
        # 状态类效果持续时间被延长 (基础 3 回合 + STATUS_TURN_BONUS)
        self.assertEqual(m.debuffs[0]['turns'], 3 + STATUS_TURN_BONUS)
        for _ in range(3 + STATUS_TURN_BONUS):
            g._tick_monster(m)
        self.assertEqual(m.debuffs, [])
        self.assertEqual(m.eff('phys_res'), 30)


class EquipmentRequirementTest(unittest.TestCase):
    """装备属性需求: 等阶/品质/强化越高要求越高, 不同武器要求不同属性; 不满足无法装备。"""

    def _item(self, tier='gold', quality='fine', slot='weapon', name='铁剑', level=0):
        return {'kind': 'equipment', 'name': name, 'slot': slot, 'tier': tier, 'quality': quality,
                'level': level, 'max_level': TIERS[tier]['max_level'],
                'base_mods': {'atk': 5}, 'mods': {}}

    def _make(self, **kw):
        item = self._item(**kw)
        equip_sys.recalc(item)
        return item

    def test_requirement_grows_with_tier_quality_and_forge(self):
        from game.systems.equipment import req_value
        self.assertLess(req_value('silver', 'common'), req_value('gold', 'common'))
        self.assertLess(req_value('gold', 'common'), req_value('epic', 'common'))
        self.assertLess(req_value('epic', 'common'), req_value('legendary', 'common'))
        self.assertLess(req_value('legendary', 'common'), req_value('god', 'common'))
        self.assertLess(req_value('gold', 'common'), req_value('gold', 'transcendent'))
        self.assertLess(req_value('epic', 'fine', 0), req_value('epic', 'fine', 1))
        # 装备的属性需求随强化等级同步提高
        item = self._make(tier='epic', quality='fine', level=0)
        req0 = item['req']['strength']
        item['level'] = 1
        equip_sys.recalc(item)
        self.assertEqual(item['req']['strength'], req0 + 1)

    def test_weapon_requirement_depends_on_weapon_kind(self):
        sword = self._make(name='精钢剑')
        dagger = self._make(name='匕首')
        staff = self._make(name='符文法杖')
        self.assertEqual(list(sword['req']), ['strength'])
        self.assertEqual(list(dagger['req']), ['dexterity'])
        self.assertEqual(list(staff['req']), ['intellect'])
        # 非武器按部位要求: 衣服/头盔偏力量, 裤子/鞋子偏敏捷, 饰品偏智力
        self.assertEqual(list(self._make(slot='armor', name='皮甲')['req']), ['strength'])
        self.assertEqual(list(self._make(slot='shoes', name='皮靴')['req']), ['dexterity'])
        self.assertEqual(list(self._make(slot='accessory', name='银戒')['req']), ['intellect'])

    def test_cannot_equip_when_attribute_too_low(self):
        g = Game(seed=1)
        p = g.player
        p.strength = p.dexterity = p.intellect = 4
        sword = self._make(tier='legendary', quality='fine', name='龙牙剑')
        fail = equip_sys.requirement_failure(p, sword)
        self.assertIsNotNone(fail)
        self.assertIn('力量不足', fail)
        # 对比面板: 按 1/3 换上都会被拒绝
        g.overlay = {'type': 'compare', 'item': sword, 'old': None, 'source': 'pickup',
                     'stock': None, 'bag_index': None, 'return_overlay': None, 'note': ''}
        g.step('1')
        self.assertIn('无法装备', g.overlay['note'])
        self.assertEqual(p.equipment, {})
        g.step('2')                            # 可以放入背包
        self.assertEqual([it['name'] for it in p.bag_items], ['龙牙剑'])
        # 属性足够后可以从背包换上
        p.strength = 60
        g.overlay = {'type': 'compare', 'item': sword, 'old': None, 'source': 'bag',
                     'stock': None, 'bag_index': 0, 'return_overlay': None, 'note': ''}
        g.step('1')
        self.assertEqual(p.equipment['weapon']['name'], '龙牙剑')

    def test_forge_blocked_when_requirement_not_met(self):
        g = Game(seed=2)
        p = g.player
        p.gold = 9999
        p.strength = 5
        epic = self._make(tier='epic', quality='fine', name='雷霆战锤')   # 力量系武器, 需求 11
        epic['level'] = 0
        equip_sys.recalc(epic)
        equip_sys.equip_item(p, epic)          # 直接装备 (绕过检查) 以测试强化限制
        ok, msg = shop_sys.forge(p, epic, g.depth)
        self.assertFalse(ok)
        self.assertIn('力量不足', msg)
        p.strength = 50
        ok, msg = shop_sys.forge(p, epic, g.depth)
        self.assertTrue(ok, msg)

    def test_drain_below_requirement_auto_unequips(self):
        g = Game(seed=3)
        p = g.player
        p.strength = 12
        sword = self._make(tier='gold', quality='fine', name='精钢剑')   # 需求 7
        equip_sys.equip_item(p, sword)
        p.hp = p.max_hp
        g._drain_stat('strength', 60)          # 12 → 4, 低于需求
        self.assertNotIn('weapon', p.equipment)
        self.assertIn('精钢剑', [it['name'] for it in p.bag_items])
        self.assertTrue(any('自动卸下' in txt for txt, _c in g.messages))

    def test_character_panel_allows_bag_swap_with_digit(self):
        from game.ui import render, terminal
        from game.ui.text import strip_ansi
        terminal._COLOR = False
        g = Game(seed=4)
        p = g.player
        p.strength = p.dexterity = p.intellect = 60
        old = self._make(tier='gold', quality='fine', name='铁剑', level=0)
        new = self._make(tier='epic', quality='fine', name='暗影之刃', level=0)
        equip_sys.equip_item(p, old)
        p.bag_items = [new]
        g.step('c')
        # 翻到装备页
        for _ in range(5):
            frame = strip_ansi(render.render_screen(g))
            if '背包装备' in frame or '背包中的装备' in frame:
                break
            g.step('d')
        frame = strip_ansi(render.render_screen(g))
        self.assertIn('1. ', frame)
        self.assertIn('暗影之刃', frame)
        g.step('1')                              # 数字键选择背包中的装备 → 打开对比
        self.assertEqual(g.overlay['type'], 'compare')
        self.assertEqual(g.overlay['source'], 'bag')
        g.step('1')                              # 换上 (旧的放回背包)
        self.assertEqual(p.equipment['weapon']['name'], '暗影之刃')
        self.assertEqual([it['name'] for it in p.bag_items], ['铁剑'])
        self.assertEqual(g.overlay['type'], 'character')   # 回到人物属性面板
        g.step('q')
        self.assertIsNone(g.overlay)


class CritTuningTest(unittest.TestCase):
    """暴击调整: 技能暴击加成为普通攻击的一半; 暴击率有上限。"""

    def _strike(self, game, skill, seed=5):
        from game.core.entities import Monster as _M
        p = game.player
        p.mods['crit_mult'] = 100
        p.mods['crit'] = 100
        p.mods['skill_crit'] = 100
        dummy = _M(p.x + 1, p.y, '木桩', 'o', 'yellow', 10 ** 7, 10 ** 7, 0, 0, 1)
        game.monsters = [dummy]
        game.rng = random.Random(seed)
        return game._strike_monster(dummy, mult=1.0, skill=skill)

    def test_skill_crit_bonus_is_half_of_basic_attack(self):
        from game.config import SKILL_CRIT_DAMAGE_FACTOR, CRIT_CHANCE_CAP
        self.assertAlmostEqual(SKILL_CRIT_DAMAGE_FACTOR, 0.5)
        self.assertLessEqual(CRIT_CHANCE_CAP, 60)
        g = Game(seed=3)
        _open_arena(g)
        for seed in range(10):          # 暴击率有上限: 选一个这次随机判定暴击的种子
            basic, crit_b, _, _ = self._strike(g, skill=False, seed=seed)
            if not crit_b:
                continue
            skill, crit_s, _, _ = self._strike(g, skill=True, seed=seed)
            self.assertTrue(crit_s)
            # 普通攻击暴击加成 50%+100% = x2.5; 技能只有一半加成 50%+50% = x2.0
            self.assertAlmostEqual(skill / basic, 2.0 / 2.5, delta=0.03)
            break
        else:
            self.fail('10 个随机种子内未出现暴击')

    def test_crit_chance_has_cap(self):
        from game.systems import combat
        rng = random.Random(1)
        crits = sum(1 for _ in range(3000) if combat.roll_hit(10, 0, rng, crit=500)[1])
        self.assertLessEqual(crits / 3000, 0.66)


if __name__ == '__main__':
    unittest.main()
