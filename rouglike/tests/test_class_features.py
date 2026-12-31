# -*- coding: utf-8 -*-
"""二/三阶职业特色技能、技能质变、三转满层职业技能 (复活/融合/猎杀) 与属性偏向测试。"""

import os
import random
import tempfile
import unittest

from game import Game, persistence as save
from game.config import (CAPSTONE_PROF_PER_LEVEL, CAPSTONE_SKILL_SLOT, FLOOR, FUSED_BASE_CAP,
                         HAZARD, MAX_SKILLS, SKILL_CAT_LABELS, SKILL_EVOLVE_COST_UP,
                         SKILL_EVOLVE_LEVELS, exp_for_level)
from game.core.entities import Monster
from game.data.attributes import ATTR_IDS, PRIMARY_ATTR
from game.data.skills import SKILLS
from game.systems import capstone, progression, shop as shop_sys
from game.systems import skills as skill_sys


def _open_arena(game, cx=10, cy=10, half=2):
    """在 (cx, cy) 周围挖出一片空地, 便于不受地形影响地测试技能。"""
    for yy in range(cy - half, cy + half + 1):
        for xx in range(cx - half, cx + half + 1):
            game.grid[yy][xx] = FLOOR
    game.player.x, game.player.y = cx, cy
    game.monsters = []
    game.items = []
    game.update_fov()


def _dummy(x, y, hp=100000, atk=1):
    """不会闪避的厚血木桩。"""
    m = Monster(x, y, '木桩', 'o', 'yellow', hp, hp, atk, 0, 1)
    m.dodge = 0
    return m


def _promote(game, pick):
    """升到 5 级并转职为第 pick 个基础职业, 关闭技能选择。"""
    p = game.player
    p.lvl = 4
    p.exp_next = exp_for_level(4)
    p.exp = p.exp_next - 1
    game._gain_exp(1)
    game.step(str(pick))
    game.step('q')


class SkillEvolutionTest(unittest.TestCase):
    def test_milestone_raises_cost_and_effect(self):
        base = skill_sys.skill_cost('heavy_strike', 1)
        self.assertEqual(skill_sys.skill_cost('heavy_strike', 2), base)
        self.assertEqual(skill_sys.skill_cost('heavy_strike', 3), base + SKILL_EVOLVE_COST_UP)
        self.assertEqual(skill_sys.skill_cost('heavy_strike', 9),
                         base + SKILL_EVOLVE_COST_UP * len(SKILL_EVOLVE_LEVELS))
        # Lv.3 质变: 射程 +1
        eff = skill_sys.effective_skill('heavy_strike', 3)
        self.assertEqual(eff['range'], SKILLS['heavy_strike']['range'] + 1)
        notes = skill_sys.evolutions('heavy_strike', 9)
        self.assertEqual([m for m, _ in notes], list(SKILL_EVOLVE_LEVELS))
        self.assertGreater(eff['mult'], skill_sys.effective_skill('heavy_strike', 1)['mult'])

    def test_passive_evolution_adds_new_mods_and_text(self):
        self.assertEqual(skill_sys.passive_mods('toughness', 2).get('hit', 0), 0)
        self.assertGreater(skill_sys.passive_mods('toughness', 3).get('hit', 0), 0)
        self.assertGreaterEqual(skill_sys.passive_mods('toughness', 9).get('phys_pen', 0), 3)
        self.assertIn('命中', skill_sys.describe_skill('toughness', 3))

    def test_describe_shows_only_current_level_evolution(self):
        self.assertNotIn('标记本层全部怪物', skill_sys.describe_skill('light', 1))
        self.assertIn('照亮整层地牢', skill_sys.describe_skill('light', 1))
        self.assertIn('标记本层全部怪物', skill_sys.describe_skill('light', 3))


class ClassFeatureSkillTest(unittest.TestCase):
    def test_blood_bath_costs_hp_and_scales_damage_with_hp_paid(self):
        g = Game(seed=3)
        _open_arena(g)
        p = g.player
        p.mp = 200
        g.monsters = [_dummy(12, 10)]
        m = g.monsters[0]
        g._learn_skill('blood_tide')                          # 血潮: 12% 最大生命, 无吸血
        hp0 = p.hp
        mhp0 = m.hp
        hp_paid = max(1, int(p.max_hp * 12 / 100))
        g.step('1')
        self.assertEqual(p.hp, hp0 - hp_paid)                 # 12% 最大生命作为祭品
        self.assertGreaterEqual(mhp0 - m.hp, int(hp_paid * 2))  # 附加 消耗生命×200% 伤害

    def test_blood_skill_blocked_when_hp_too_low(self):
        g = Game(seed=3)
        _open_arena(g)
        p = g.player
        p.mp = 200
        g.monsters = [_dummy(12, 10)]
        m = g.monsters[0]
        g._learn_skill('blood_bath')
        p.hp = 2
        mp0 = p.mp
        g.step('1')
        self.assertEqual(m.hp, m.max_hp)
        self.assertEqual(p.mp, mp0)

    def test_paladin_skills_scale_with_defense(self):
        g = Game(seed=3)
        _open_arena(g)
        p = g.player
        p.mp = 200
        g.monsters = [_dummy(12, 10)]
        m = g.monsters[0]
        g._learn_skill('shield_charge')
        self.assertGreater(p.df, 0)
        g.step('1')
        self.assertGreaterEqual(m.max_hp - m.hp, int(p.df * 3.5))
        g._learn_skill('bulwark')
        self.assertGreater(p.mod('thorns'), 0)
        self.assertGreater(p.mod('df_pct'), 0)

    def test_arcane_expansion_raises_skill_cap(self):
        g = Game(seed=3)
        p = g.player
        g._learn_skill('arcane_expansion')
        self.assertEqual(progression.skill_cap(p), MAX_SKILLS + 1)

    def test_light_reveals_map_and_marks_monsters_at_lv3(self):
        g = Game(seed=4)
        p = g.player
        p.mp = 200
        g._learn_skill('light')
        g.explored.clear()
        g.step('1')
        self.assertGreater(len(g.explored), 100)              # 整层地图被照亮
        if g.merchant:
            self.assertTrue(g.merchant_seen)
        # 技能到 3 级后还能标出本层全部怪物
        p.skill_levels['light'] = 3
        g.monsters = [Monster(1, 1, '远处怪', 'r', 'red', 10, 10, 1, 0, 1)]
        g.monsters[0].x, g.monsters[0].y = 1, 1
        g.visible.clear()
        p.mp = 200
        p.skill_cooldowns.clear()          # 主动技能有冷却: 清除后再次施放
        g.step('1')
        self.assertIn('远处怪', g.player.bestiary)

    def test_purify_clears_debuffs_enemy_buffs_and_hazards(self):
        g = Game(seed=3)
        _open_arena(g)
        p = g.player
        p.mp = 200
        g._learn_skill('purify')
        p.debuffs = [{'key': 'atk', 'value': -20, 'turns': 3}]
        p.dot_turns, p.dot_dmg = 3, 5
        m = _dummy(15, 10)
        m.atk_buff_pct, m.atk_buff_turns = 30, 3
        g.monsters = [m]
        g.grid[12][12] = HAZARD
        g.hazards = {(12, 12): 3}
        g.step('1')
        self.assertEqual(p.debuffs, [])
        self.assertEqual(p.dot_turns, 0)
        self.assertEqual(m.atk_buff_pct, 0)
        self.assertEqual(g.hazards, {})
        self.assertEqual(g.grid[12][12], FLOOR)

    def test_summon_elemental_attacks_and_expires(self):
        g = Game(seed=3)
        _open_arena(g)
        p = g.player
        p.mp = 200
        m = _dummy(12, 10)
        g.monsters = [m]
        g._learn_skill('summon_elemental')
        g.step('1')
        self.assertEqual(len(p.elementals), 1)
        self.assertLess(m.hp, m.max_hp)                       # 元素体在回合结束时自动攻击
        g.monsters = []                                       # 清场, 只观察持续时间
        guard = 0
        while p.elementals and guard < 20:
            g.step('w' if guard % 2 == 0 else 's')
            guard += 1
        self.assertEqual(p.elementals, [])

    def test_elementalize_blocks_physical_damage(self):
        g = Game(seed=3)
        _open_arena(g)
        p = g.player
        p.mp = 200
        p.dexterity = 0                                       # 排除闪避干扰
        g.monsters = [_dummy(13, 10, atk=500)]
        m = g.monsters[0]
        g._learn_skill('elementalize')
        g.step('1')
        self.assertGreater(p.mod('phys_immune'), 0)
        m.x, m.y = p.x + 1, p.y
        hp0 = p.hp
        g._monster_attack(m)                                  # 物免: 物理攻击无效
        self.assertEqual(p.hp, hp0)
        p.buffs = []
        g._monster_attack(m)                                  # 失去物免后正常受伤
        self.assertLess(p.hp, hp0)

    def test_gale_gives_chance_to_dodge_ranged_attacks(self):
        g = Game(seed=3)
        _open_arena(g)
        p = g.player
        p.dexterity = 0                                       # 排除普通闪避
        g._learn_skill('gale')
        self.assertEqual(p.mod('skill_dodge'), 25)
        g.rng = random.Random(11)
        m = _dummy(13, 10, atk=1)
        dodged = 0
        for _ in range(40):
            p.hp = p.max_hp
            g._monster_attack(m)                              # 距离 > 1: 远程攻击可被疾风闪避
            if p.hp == p.max_hp:
                dodged += 1
        self.assertGreater(dodged, 0)
        self.assertLess(dodged, 40)


class StealthTest(unittest.TestCase):
    def test_stealth_hides_from_monsters_and_breaks_on_attack(self):
        g = Game(seed=3)
        _open_arena(g)
        p = g.player
        p.mp = 200
        m = _dummy(11, 10, atk=1)
        m.aggro = True
        g.monsters = [m]
        g._learn_skill('stealth')
        hp0 = p.hp
        g.step('1')
        self.assertGreater(p.mod('stealth'), 0)
        self.assertEqual(p.hp, hp0)                            # 潜行期间怪物不会攻击你
        m.x, m.y = p.x + 1, p.y                                # 怪物可能游荡离开, 拉回相邻位置
        hp1 = m.hp
        g.step('d')                                            # 攻击 → 暴露
        self.assertLess(m.hp, hp1)
        self.assertEqual(p.mod('stealth'), 0)

    def test_stealth_attack_deals_bonus_damage(self):
        def strike(stealth):
            g = Game(seed=7)
            _open_arena(g)
            p = g.player
            p.mp = 200
            m = _dummy(11, 10, hp=1000000)
            g.monsters = [m]
            if stealth:
                g._apply_buff('stealth', 1, 5)
            before = m.hp
            g.step('d')
            return before - m.hp
        normal = strike(False)
        hidden = strike(True)
        self.assertGreater(normal, 0)
        self.assertGreater(hidden, normal)                     # 潜行首次攻击 +100% 伤害

    def test_shadow_ambush_has_stealth_multiplier(self):
        self.assertEqual(skill_sys.effective_skill('shadow_ambush', 1)['stealth_mult'], 1.8)
        self.assertGreater(skill_sys.skill_cost('stealth', 3), skill_sys.skill_cost('stealth', 1))


class CapstoneReviveTest(unittest.TestCase):
    def _setup(self):
        g = Game(seed=3)
        _open_arena(g)
        p = g.player
        p.mp = 200
        p.dexterity = 0                                       # 排除闪避干扰
        g._learn_skill('wargod_revive')
        return g, p

    def test_kill_charge_grants_random_attribute_when_full(self):
        g, p = self._setup()
        st = capstone.state(p, 'wargod_revive')
        cmax = capstone.revive_charge_max('wargod_revive', 1)
        total0 = sum(getattr(p, a) for a in ATTR_IDS)
        for _ in range(cmax):
            capstone.on_kill(g)
        self.assertGreater(sum(getattr(p, a) for a in ATTR_IDS), total0)
        self.assertEqual(st['proficiency'], cmax)
        self.assertLess(st['charge'], cmax)                   # 充能满后被消耗

    def test_revive_triggers_once_then_enters_long_cooldown(self):
        g, p = self._setup()
        cd_lv1 = capstone.revive_cooldown('wargod_revive', 1)
        cd_lv5 = capstone.revive_cooldown('wargod_revive', 5)
        self.assertGreaterEqual(cd_lv1, 60)                    # 复活冷却很长
        self.assertEqual(cd_lv5, cd_lv1 - 40)                  # 每级降低 10 回合
        m = _dummy(11, 10, atk=99999)
        g.monsters = [m]
        p.hp = 1
        g._monster_attack(m)
        self.assertEqual(g.status, 'running')                  # 满层职业技能「复活」: 活下来
        self.assertEqual(p.hp, max(1, int(p.max_hp * capstone.REVIVE_HP_PCT / 100)))
        self.assertEqual(capstone.state(p, 'wargod_revive')['cd'], cd_lv1)
        p.hp = 1
        g._monster_attack(m)                                   # 冷却期间再次致命: 真正死亡
        self.assertEqual(g.status, 'dead')

    def test_revive_cooldown_ticks_down_each_turn(self):
        g, p = self._setup()
        st = capstone.state(p, 'wargod_revive')
        st['cd'] = 5
        g.monsters = []
        g.step('w')
        self.assertEqual(st['cd'], 4)
        st['cd'] = 0
        g.step('s')
        self.assertEqual(st['cd'], 0)                          # 不会变成负数


class SkillFusionTest(unittest.TestCase):
    def _setup(self):
        g = Game(seed=3)
        p = g.player
        p.mp = 200
        g._learn_skill('skill_fusion')
        g._learn_skill('heavy_strike')      # 职业技能
        g._learn_skill('g_tough')           # 通用技能 (非职业)
        return g, p

    def test_fuse_consumes_parents_and_limits_fusion(self):
        g, p = self._setup()
        self.assertEqual(capstone.fusion_capacity(p), 1)
        self.assertEqual(capstone.fusion_remaining(p), 1)
        class_opts, other_opts = capstone.fusion_candidates(p)
        self.assertIn('heavy_strike', class_opts)
        self.assertIn('g_tough', other_opts)
        self.assertNotIn('skill_fusion', class_opts)           # 技能融合本身不能参与融合
        new_sid, msg = capstone.fuse(p, 'heavy_strike', 'g_tough')
        self.assertIsNotNone(new_sid)
        self.assertTrue(new_sid.startswith('fused_'))
        self.assertIn(new_sid, p.skills)
        self.assertNotIn('heavy_strike', p.skills)
        self.assertNotIn('g_tough', p.skills)
        self.assertIn('heavy_strike', p.fused_parents)
        self.assertIn('g_tough', p.fused_parents)
        self.assertEqual(capstone.fusion_remaining(p), 0)
        self.assertEqual(progression.max_skill_level(new_sid, p), FUSED_BASE_CAP + 1)
        # 没有剩余次数: 不能继续融合, 融合技能也不能再次融合
        g._learn_skill('whirlwind')
        g._learn_skill('g_agile')
        self.assertEqual(capstone.fusion_candidates(p), ([], []))
        self.assertIsNone(capstone.fuse(p, new_sid, 'g_agile')[0])

    def test_fused_passive_combines_mods(self):
        g = Game(seed=3)
        p = g.player
        g._learn_skill('skill_fusion')
        g._learn_skill('toughness')
        g._learn_skill('g_tough')
        before = {k: p.mods[k] for k in ('hp_pct', 'df')}
        new_sid, msg = capstone.fuse(p, 'toughness', 'g_tough')
        self.assertEqual(SKILLS[new_sid]['type'], 'passive')
        fused = skill_sys.passive_mods(new_sid, 1)
        removed = skill_sys.passive_mods('toughness', 1).get('hp_pct', 0) + \
            skill_sys.passive_mods('g_tough', 1).get('hp_pct', 0)
        self.assertEqual(p.mods['hp_pct'], before['hp_pct'] - removed + fused.get('hp_pct', 0))
        self.assertGreater(p.mods['hp_pct'], 0)

    def test_fusion_overlay_flow_with_k_key(self):
        g, p = self._setup()
        g.step('k')
        self.assertEqual(g.overlay['type'], 'fusion')
        ci = g.overlay['class_options'].index('heavy_strike')
        g.step(str(ci + 1))
        self.assertEqual(g.overlay['stage'], 'other')
        oi = g.overlay['other_options'].index('g_tough')
        g.step(str(oi + 1))
        self.assertIsNone(g.overlay)
        self.assertTrue(any(sid.startswith('fused_') for sid in p.skills))

    def test_fused_level_follows_class_skill_level(self):
        g, p = self._setup()
        p.skill_levels['heavy_strike'] = 6
        p.skill_levels['g_tough'] = 2
        new_sid, _ = capstone.fuse(p, 'heavy_strike', 'g_tough')
        self.assertEqual(progression.skill_level(p, new_sid), 6)
        # 职业技能等级超过融合上限时按上限截断
        g2, p2 = self._setup()
        p2.skill_levels['heavy_strike'] = 99
        new2, _ = capstone.fuse(p2, 'heavy_strike', 'g_tough')
        self.assertEqual(progression.skill_level(p2, new2),
                         progression.max_skill_level(new2, p2))

    def test_skill_cast_counts_fusion_proficiency(self):
        g, p = self._setup()
        g._open_fusion()
        g.step('q')
        st = capstone.state(p, 'skill_fusion')
        self.assertEqual(st['proficiency'], 0)
        g._learn_skill('battle_cry')
        g.step(str(p.active_skills().index('battle_cry') + 1))
        self.assertEqual(st['proficiency'], 1)


class HuntCapstoneTest(unittest.TestCase):
    def _setup(self):
        g = Game(seed=3)
        _open_arena(g)
        p = g.player
        p.mp = 200
        g._learn_skill('hunt')
        return g, p

    def test_crit_and_kill_charge_grant_divinity_mods(self):
        g, p = self._setup()
        st = capstone.state(p, 'hunt')
        cmax = capstone.hunt_charge_max('hunt', 1)
        hit0 = p.mods['hit']
        dodge0 = p.mods['dodge']
        for _ in range(cmax):
            capstone.on_crit(g)
        self.assertEqual(st['divinity'], 1)
        self.assertGreater(p.mods['hit'], hit0)                # 神力 +1 → 命中提升
        # 神力点数按比例换算成各项加成 (12 点神力: 命中 0.25*12=3, 闪避 0.2*12=2.4→2)
        st['divinity'] = 12
        capstone.refresh_hunt_mods(p)
        self.assertEqual(p.mods['hit'], hit0 + 3)
        self.assertEqual(p.mods['dodge'], dodge0 + 2)

    def test_divinity_cap_scales_with_level_up_to_100(self):
        self.assertEqual([capstone.hunt_divinity_cap('hunt', lv) for lv in range(1, 6)],
                         [20, 40, 60, 80, 100])
        self.assertEqual(capstone.hunt_divinity_cap('hunt', 9), 100)

    def test_hunt_bonus_text_shows_current_bonuses(self):
        g, p = self._setup()
        self.assertIn('狂猎神力 0/20', capstone.hunt_bonus_text(p))
        st = capstone.state(p, 'hunt')
        st['divinity'] = 12
        capstone.refresh_hunt_mods(p)
        text = capstone.hunt_bonus_text(p)
        self.assertIn('狂猎神力 12/20', text)
        for label in ('命中', '闪避', '暴伤', '护甲穿透', '真伤'):
            self.assertIn(label, text)

    def test_active_empower_consumes_divinity_for_next_hit(self):
        g, p = self._setup()
        st = capstone.state(p, 'hunt')
        st['divinity'] = 2
        capstone.refresh_hunt_mods(p)
        g.step(str(CAPSTONE_SKILL_SLOT + 1))                   # 5 号键主动使用「猎杀」
        self.assertEqual(st['divinity'], 1)
        self.assertTrue(st['empowered'])
        bonus = capstone.hunt_empower_bonus(p)
        self.assertEqual(bonus, 60)                            # 下一击 +60%
        self.assertEqual(capstone.hunt_empower_bonus(p), 0)    # 增幅只生效一次

    def test_empowered_attack_hits_harder(self):
        def strike(empower):
            g = Game(seed=7)
            _open_arena(g)
            p = g.player
            p.mp = 200
            g._learn_skill('hunt')
            g.monsters = [_dummy(11, 10, hp=1000000)]
            st = capstone.state(p, 'hunt')
            st['divinity'] = 1
            if empower:
                g.step(str(CAPSTONE_SKILL_SLOT + 1))
            m = g.monsters[0]
            before = m.hp
            g.step('d')
            return before - m.hp
        self.assertGreater(strike(True), strike(False))

    def test_hunt_upgrade_increases_divinity_power(self):
        g, p = self._setup()
        st = capstone.state(p, 'hunt')
        st['divinity'] = 20
        capstone.refresh_hunt_mods(p)
        hit_lv1 = p.mods['hit']
        st['proficiency'] = capstone.upgrade_proficiency_need(p, 'hunt')
        p.gold = capstone.upgrade_cost(p, 'hunt', g.depth) + 10
        ok, msg = capstone.upgrade(p, 'hunt', g.depth)
        self.assertTrue(ok, msg)
        self.assertEqual(progression.skill_level(p, 'hunt'), 2)
        self.assertGreater(p.mods['hit'], hit_lv1)


class CapstoneShopTest(unittest.TestCase):
    def _setup(self, sid='wargod_revive'):
        g = Game(seed=5)
        p = g.player
        g._learn_skill(sid)
        return g, p

    def test_shop_offers_capstone_upgrade_only_with_capstone(self):
        g = Game(seed=5)
        stock = shop_sys.generate_stock(g.player, 3, g.rng)
        self.assertFalse(any(it['kind'] == 'capstone_upgrade' for it in stock))
        g, p = self._setup()
        items = [it for it in shop_sys.generate_stock(p, 3, g.rng) if it['kind'] == 'capstone_upgrade']
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['sid'], 'wargod_revive')
        self.assertEqual(items[0]['prof_need'], CAPSTONE_PROF_PER_LEVEL)
        self.assertIn('熟练度', items[0]['desc'])

    def test_capstone_upgrade_needs_proficiency_and_gold(self):
        g, p = self._setup()
        depth = 5
        cost = capstone.upgrade_cost(p, 'wargod_revive', depth)
        p.gold = cost
        reason = capstone.upgrade_block_reason(p, 'wargod_revive', depth)
        self.assertIn('熟练度不足', reason)
        item = {'kind': 'capstone_upgrade', 'sid': 'wargod_revive', 'name': '满层职业技能',
                'price': cost, 'prof_need': CAPSTONE_PROF_PER_LEVEL, 'depth': depth}
        self.assertIn('熟练度不足', shop_sys.purchase_block_reason(p, item))
        capstone.state(p, 'wargod_revive')['proficiency'] = CAPSTONE_PROF_PER_LEVEL
        self.assertIsNone(shop_sys.purchase_block_reason(p, item))
        msg = shop_sys.buy(p, item)
        self.assertIn('Lv.2', msg)
        self.assertEqual(p.gold, 0)
        self.assertTrue(item.get('sold'))
        self.assertEqual(capstone.state(p, 'wargod_revive')['proficiency'], 0)
        # 达到等级上限后商店不再出售该满层职业技能升级
        p.skill_levels['wargod_revive'] = progression.max_skill_level('wargod_revive', p)
        stock = shop_sys.generate_stock(p, 3, g.rng)
        self.assertFalse(any(it['kind'] == 'capstone_upgrade' for it in stock))


class CapstoneGrantTest(unittest.TestCase):
    """满层职业技能 (复活/技能融合/猎杀) 是三转自动获得的职业技能, 不属于可学习技能池。"""

    GRANTS = {'wargod': 'wargod_revive', 'judicator': 'judicator_revive', 'sage': 'skill_fusion',
              'element_lord': 'skill_fusion', 'arrow_god': 'hunt', 'shadow_dancer': 'hunt'}

    def test_capstones_are_not_in_any_class_skill_pool(self):
        from game.data.classes import CLASSES
        for cid, cls in CLASSES.items():
            for sid in cls['skills']:
                self.assertNotEqual(SKILLS[sid].get('cat'), 'capstone', f'{cid} 的技能池不应含 {sid}')
        for cid, cls in CLASSES.items():
            if cid in self.GRANTS:
                self.assertEqual(progression.capstone_skill_for_class(cid), self.GRANTS[cid])
            else:
                self.assertIsNone(cls.get('grant'))
                self.assertIsNone(progression.capstone_skill_for_class(cid))

    def _ladder_to_tier3(self, g, pick1, pick2):
        p = g.player
        p.lvl = 4
        p.exp_next = exp_for_level(4)
        p.exp = p.exp_next - 1
        g._gain_exp(1)
        g.step(str(pick1))                       # 5 级: 基础职业
        g.step('q')                              # 跳过技能选择
        p.lvl = 11
        p.exp_next = exp_for_level(11)
        p.exp = p.exp_next - 1
        g._gain_exp(1)
        g.step(str(pick2))                       # 12 级: 二阶职业
        g.step('q')
        p.lvl = 19
        p.exp_next = exp_for_level(19)
        p.exp = p.exp_next - 1
        g._gain_exp(1)                           # 20 级: 三转 (自动晋升)
        return p

    def test_tier3_promotion_auto_grants_capstone(self):
        for (pick1, pick2), cid in (((1, 1), 'wargod'), ((1, 2), 'judicator'), ((2, 1), 'sage'),
                                    ((2, 2), 'element_lord'), ((3, 1), 'arrow_god'),
                                    ((3, 2), 'shadow_dancer')):
            g = Game(seed=2)
            p = self._ladder_to_tier3(g, pick1, pick2)
            sid = self.GRANTS[cid]
            self.assertEqual(p.cls, cid)
            self.assertIn(sid, p.skills)                       # 三转自动获得
            self.assertEqual(SKILLS[sid]['cat'], 'capstone')
            self.assertEqual(SKILL_CAT_LABELS['capstone'], '满层')
            self.assertEqual(g.overlay['type'], 'skill')       # 三转仍可选学 2 个职业技能
            self.assertNotIn(sid, g.overlay['options'])
            self.assertIn(sid, capstone.owned_capstones(p))
            self.assertEqual(progression.skill_slots_used(p), 0)   # 不占技能栏
            self.assertFalse(progression.forget_skill(p, sid))     # 不可遗忘
            self.assertNotIn(sid, progression.replaceable_skills(p))
            self.assertTrue(any('满层职业技能' in text for text, _ in g.messages))

    def test_capstone_works_after_auto_grant(self):
        g = Game(seed=2)
        p = self._ladder_to_tier3(g, 1, 1)                # 战神自动获得「战神不灭」
        g.step('q')
        st = capstone.state(p, 'wargod_revive')
        capstone.on_kill(g)
        self.assertGreater(st['proficiency'], 0)          # 击杀充能会计入熟练度
        g2 = Game(seed=2)
        p2 = self._ladder_to_tier3(g2, 2, 1)              # 大贤者自动获得「技能融合」
        self.assertEqual(capstone.fusion_capacity(p2), 1)
        g3 = Game(seed=2)
        p3 = self._ladder_to_tier3(g3, 3, 1)              # 箭神自动获得「猎杀」
        g3.step('q')
        st3 = capstone.state(p3, 'hunt')
        for _ in range(capstone.hunt_charge_max('hunt', 1)):
            capstone.on_crit(g3)
        self.assertEqual(st3['divinity'], 1)
        # 「猎杀」是主动技能: 固定放在 5 号键 (下标 4), 防止放在 1 号键误触
        self.assertEqual(p3.active_skills()[CAPSTONE_SKILL_SLOT], 'hunt')

    def test_auto_granted_active_capstone_is_bound_to_key_5(self):
        g = Game(seed=2)
        p = self._ladder_to_tier3(g, 3, 1)                # 箭神 (猎杀)
        g.step('q')
        for sid in ('snipe', 'volley', 'piercing_shot', 'aimed_shot', 'poison_cloud',
                    'shadow_strike', 'shadow_pierce', 'annihilate', 'judgment', 'meteor'):
            g._learn_skill(sid)                           # 学满 10 个主动技能
        actives = p.active_skills()
        self.assertEqual(actives[CAPSTONE_SKILL_SLOT], 'hunt')   # 5 号键
        self.assertNotEqual(actives[0], 'hunt')                  # 1 号键不是满层技能
        self.assertEqual(actives[0], 'snipe')                    # 其它主动技能仍按学习顺序占用 1 号键
        p.mp = 0
        st = capstone.state(p, 'hunt')
        st['divinity'] = 1
        g.step('1')
        self.assertFalse(st['empowered'])                         # 1 号键: 不是「猎杀」
        g.step(str(CAPSTONE_SKILL_SLOT + 1))                      # 5 号键才施放「猎杀」
        self.assertTrue(st['empowered'])

    def test_capstone_slot_padded_when_few_other_actives(self):
        g = Game(seed=2)
        p = self._ladder_to_tier3(g, 3, 1)                # 箭神 (猎杀) 尚未学习任何技能
        g.step('q')
        actives = p.active_skills()
        self.assertEqual(len(actives), 5)
        self.assertEqual(actives[CAPSTONE_SKILL_SLOT], 'hunt')
        self.assertTrue(all(sid is None for sid in actives[:CAPSTONE_SKILL_SLOT]))
        g._learn_skill('snipe')
        actives = p.active_skills()
        self.assertEqual(actives[0], 'snipe')
        self.assertEqual(actives[CAPSTONE_SKILL_SLOT], 'hunt')


class PromotionSkillOptionsTest(unittest.TestCase):
    """转职技能选项: 优先给出该职业的特色技能, 不拿通用技能顶掉专属技能。"""

    def test_class_special_skills_are_in_the_class_pool(self):
        from game.data.classes import CLASSES
        for cid, cls in CLASSES.items():
            for sid in cls.get('special', ()):
                self.assertIn(sid, cls['skills'], f'{cid} 的特色技能 {sid} 必须在职业技能池内')
                self.assertEqual(SKILLS[sid].get('cat'), 'class')

    def test_promotion_options_start_with_class_special_skills(self):
        from game.data.classes import CLASSES
        g = Game(seed=7)
        p = g.player
        p.lvl = 4
        p.exp_next = exp_for_level(4)
        p.exp = p.exp_next - 1
        g._gain_exp(1)
        g.step('1')                                   # 5 级: 战士
        g.step('q')
        p.lvl = 11
        p.exp_next = exp_for_level(11)
        p.exp = p.exp_next - 1
        g._gain_exp(1)
        g.step('1')                                   # 12 级: 狂战士
        options = g.overlay['options']
        special = CLASSES['berserker']['special']
        self.assertEqual(options[:len(special)], special)   # 特色技能排在最前
        for sid in options:
            self.assertIn(sid, CLASSES['berserker']['skills'])   # 全部是职业技能

    def test_no_generic_skill_while_class_skills_remain(self):
        g = Game(seed=7)
        p = g.player
        p.cls = 'sage'
        rng = random.Random(3)
        # 大贤者只有 5 个职业技能: 学走 2 个后还剩 3 个, 仍然只给职业技能 (数量不足 5 个就只给这些)
        for sid in ('apocalypse', 'void_bolt'):
            progression.learn_skill(p, sid)
        for _ in range(20):
            options = progression.roll_skill_options(p, 'sage', rng)
            self.assertTrue(options)
            for sid in options:
                self.assertEqual(SKILLS[sid].get('cat'), 'class', f'不应混入通用技能: {sid}')
        # 职业技能全部学完后才用通用技能补位
        for sid in ('omniscience', 'arcane_body', 'truth_pierce'):
            progression.learn_skill(p, sid)
        options = progression.roll_skill_options(p, 'sage', rng)
        self.assertTrue(options)
        self.assertTrue(all(SKILLS[sid].get('cat') == 'generic' for sid in options))

    def test_reroll_keeps_special_skill_when_not_learned(self):
        g = Game(seed=7)
        p = g.player
        p.gold = 500
        p.cls = 'berserker'
        p.skills = ['heart_warrior']
        p.skill_levels = {'heart_warrior': 1}
        g.overlay = {'type': 'skill', 'cls': 'berserker',
                     'options': progression.roll_skill_options(p, 'berserker', g.rng),
                     'rerolls': 0, 'picks': 2, 'note': ''}
        for _ in range(3):
            g.step('r')
            self.assertIn('blood_bath', g.overlay['options'])
            self.assertIn('blood_pact', g.overlay['options'])


class WeightedLevelUpTest(unittest.TestCase):
    def test_post_promotion_level_up_favors_primary_attribute(self):
        g = Game(seed=3)
        _promote(g, 1)                                          # 战士 → 主属性 力量
        p = g.player
        self.assertEqual(PRIMARY_ATTR[p.lineage()], 'strength')
        rng = random.Random(2024)
        gains = {a: 0 for a in ATTR_IDS}
        for _ in range(200):
            before = {a: getattr(p, a) for a in ATTR_IDS}
            progression.apply_normal_level_up(p, rng)
            for a in ATTR_IDS:
                gains[a] += getattr(p, a) - before[a]
        self.assertGreater(gains['strength'], gains['dexterity'])
        self.assertGreater(gains['strength'], gains['intellect'])

    def test_no_promotion_is_uniform(self):
        g = Game(seed=3)
        p = g.player
        rng = random.Random(99)
        gains = {a: 0 for a in ATTR_IDS}
        for _ in range(200):
            before = {a: getattr(p, a) for a in ATTR_IDS}
            progression.apply_normal_level_up(p, rng)
            for a in ATTR_IDS:
                gains[a] += getattr(p, a) - before[a]
        self.assertLess(abs(gains['strength'] - gains['intellect']), 80)


class NewFeatureRenderTest(unittest.TestCase):
    """新面板渲染烟雾测试: 职业特色 / 技能融合 / 满层职业技能状态 / 5 个技能选项。"""

    def setUp(self):
        from game.ui import terminal
        terminal._COLOR = False

    def tearDown(self):
        from game.ui import terminal
        terminal._COLOR = False

    def test_fusion_overlay_and_capstone_panel_render(self):
        from game.ui import render
        g = Game(seed=3)
        p = g.player
        p.mp = 200
        g._learn_skill('skill_fusion')
        g._learn_skill('heavy_strike')
        g._learn_skill('g_tough')
        g.step('k')
        out = render.render_screen(g)
        self.assertIn('技能融合', out)
        self.assertIn('重击', out)
        g.step('q')
        g._learn_skill('hunt')
        g.overlay = {'type': 'character', 'page': 1}
        out = render.render_screen(g)
        self.assertIn('狂猎神力', out)
        self.assertIn('熟练度', out)

    def test_class_overlay_shows_feature_and_five_skill_options(self):
        from game.data.classes import CLASSES
        from game.ui import render
        g = Game(seed=2)
        p = g.player
        p.lvl = 4
        p.exp_next = exp_for_level(4)
        p.exp = p.exp_next - 1
        g._gain_exp(1)
        out = render.render_screen(g)
        self.assertIn('特色', out)
        g.step('1')
        self.assertEqual(len(g.overlay['options']), 5)
        out = render.render_screen(g)
        self.assertIn('5. ', out)                             # 5 个技能选项全部显示
        self.assertTrue(CLASSES['warrior'].get('feature'))

    def test_character_panel_groups_class_skills_before_generic(self):
        from game.ui import render
        g = Game(seed=3)
        p = g.player
        p.cls = 'wargod'
        p.mp = 200
        g._learn_skill('g_tough')          # 通用技能
        g._learn_skill('heavy_strike')     # 职业专属技能
        g._learn_skill('blood_tide')       # 职业特色技能
        g._learn_skill('wargod_revive')    # 三转满层职业技能
        self.assertEqual(progression.ordered_skills(p),
                         ['blood_tide', 'heavy_strike', 'wargod_revive', 'g_tough'])
        text = '\n'.join(render._character_skill_lines(g))
        pos = [text.index(n) for n in ('血潮', '重击', '战神不灭', '强身健体')]
        self.assertEqual(pos, sorted(pos))                    # 职业特色 → 专属+满层 → 通用

    def test_character_attributes_show_hunt_divinity_bonus(self):
        from game.ui import render
        g = Game(seed=3)
        p = g.player
        g._learn_skill('hunt')
        st = capstone.state(p, 'hunt')
        st['divinity'] = 12
        capstone.refresh_hunt_mods(p)
        text = '\n'.join(render._character_attributes_lines(g))
        self.assertIn('狂猎神力 12/20', text)
        self.assertIn('护甲穿透+2%', text)
        self.assertIn('真伤+2%', text)


class SaveFusedSkillTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.path = os.path.join(self.tmpdir, 'save.json')

    def tearDown(self):
        for name in os.listdir(self.tmpdir):
            os.remove(os.path.join(self.tmpdir, name))
        os.rmdir(self.tmpdir)

    def test_save_and_load_keeps_fused_skill_and_capstone_state(self):
        g = Game(seed=3)
        p = g.player
        g._learn_skill('skill_fusion')
        g._learn_skill('heavy_strike')
        g._learn_skill('g_tough')
        new_sid, _ = capstone.fuse(p, 'heavy_strike', 'g_tough')
        capstone.state(p, 'skill_fusion')['proficiency'] = 7
        p.fused_parents = list(p.fused_parents)
        self.assertTrue(save.save_game(g, self.path))
        loaded = save.load_game(self.path)
        self.assertIsNotNone(loaded)
        lp = loaded.player
        self.assertIn(new_sid, lp.skills)
        self.assertIn(new_sid, SKILLS)
        self.assertEqual(lp.fused_parents, p.fused_parents)
        self.assertEqual(capstone.state(lp, 'skill_fusion')['proficiency'], 7)
        self.assertEqual(capstone.fusion_remaining(lp), 0)


if __name__ == '__main__':
    unittest.main()
