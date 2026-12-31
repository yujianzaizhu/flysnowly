# -*- coding: utf-8 -*-
"""新版本特性测试: 商店规则 / 神器 / 魔王之心 / 副本 / 技能冷却。"""

import random
import unittest

from game import Game
from game.config import (FLOOR, MAX_SHOP_REFRESHES, SHOP_HIDDEN_CHANCE, STAIRS, shop_hidden_chance,
                         shop_refresh_limit)
from game.core.entities import Monster
from game.data.dungeons import (DUNGEON_FLOORS, DUNGEONS, FALLEN_FIELD, LEGEND_CLASS_ACTIVES,
                                TIER3_CLASSES, boss_artifact_chance, dungeon_boss_artifact_chance)
from game.data.equipment import (ARTIFACT_DIVINE_AMP, ARTIFACT_PRICE, ARTIFACT_TIER, TIERS)
from game.data.monsters import MONSTER_SKILLS
from game.data.skills import SKILLS
from game.systems import equipment as equip_sys
from game.systems import progression, shop as shop_sys
from game.systems import skills as skill_sys


def _open_arena(game, cx=10, cy=10, half=4):
    for yy in range(cy - half, cy + half + 1):
        for xx in range(cx - half, cx + half + 1):
            game.grid[yy][xx] = FLOOR
    game.player.x, game.player.y = cx, cy
    game.monsters = []
    game.items = []
    game.update_fov()


def _stairs_pos(game):
    for y in range(len(game.grid)):
        for x in range(len(game.grid[y])):
            if game.grid[y][x] == STAIRS:
                return x, y
    return None


def _enter_dungeon(game, depth):
    """在该层击败守门人并踩上传送门进入副本 (玩家等级足够高, 避免触发转职面板)。"""
    game.player.lvl = 26
    game.player.cls = 'wargod'
    game.new_level(depth)
    gk = next(m for m in game.monsters if m.kind == 'gatekeeper')
    gk.hp = 0
    game._on_monster_killed(gk)
    portal = next(it for it in game.items if it.kind == 'portal')
    game.player.x, game.player.y = portal.x, portal.y
    game._pick_up()
    assert game.overlay and game.overlay['type'] == 'portal'
    game.step('1')
    _dismiss_dungeon_info(game)
    return portal


def _dismiss_dungeon_info(game):
    """关闭进入副本时弹出的「敌人情报」面板。"""
    guard = 0
    while game.overlay is not None and game.overlay.get('type') == 'dungeon_info':
        game.step('q')
        guard += 1
        assert guard < 5


def _artifact(rng, **kw):
    return equip_sys.generate_equipment(rng, 20, tier=ARTIFACT_TIER, **kw)


class ShopRuleV2Test(unittest.TestCase):
    def test_refresh_limit_scales_with_depth(self):
        self.assertEqual(MAX_SHOP_REFRESHES, 30)
        self.assertEqual([shop_refresh_limit(d) for d in (1, 10, 30)], [1, 10, 30])

    def test_hidden_chance_scales_to_two_percent(self):
        self.assertEqual(SHOP_HIDDEN_CHANCE, 0.02)
        chances = [shop_hidden_chance(d) for d in range(1, 31)]
        self.assertEqual(chances, sorted(chances))
        self.assertAlmostEqual(chances[-1], 0.02)
        self.assertLess(chances[0], chances[-1])

    def test_artifact_price_is_fixed_5000(self):
        rng = random.Random(1)
        art = _artifact(rng)
        self.assertEqual(ARTIFACT_PRICE, 5000)
        self.assertEqual(equip_sys.price_of(art, 3), 5000)
        self.assertEqual(equip_sys.price_of(art, 30), 5000)
        self.assertEqual(equip_sys.sell_value(art), 2500)

    def test_all_equipment_values_are_half_multiples(self):
        rng = random.Random(2)
        for tier in TIERS:
            for _ in range(12):
                item = equip_sys.generate_equipment(rng, 12, tier=tier)
                for k, v in item['mods'].items():
                    self.assertAlmostEqual(v * 2, round(v * 2), msg=f'{tier} {k}={v}')


class TierAndArtifactTest(unittest.TestCase):
    def test_tier_names(self):
        self.assertEqual(TIERS['epic']['name'], '秘银')
        self.assertEqual(TIERS['legendary']['name'], '耀金')
        self.assertEqual(TIERS['god']['name'], '紫晶')
        self.assertEqual(TIERS['holy']['name'], '神器')

    def test_artifact_has_all_res_divine_amp_suffix(self):
        rng = random.Random(3)
        for _ in range(10):
            art = _artifact(rng, quality='perfect')
            self.assertTrue(art['artifact'])
            self.assertEqual(art['mods']['all_res'], ARTIFACT_DIVINE_AMP)
            self.assertEqual(art['mods']['divine_amp'], ARTIFACT_DIVINE_AMP)
            self.assertTrue(art['suffix'])
            self.assertIn('·' + art['suffix'], equip_sys.full_name(art))
            # 强化不改变神器的固定属性
            art['level'] = 3
            equip_sys.recalc(art)
            self.assertEqual(art['mods']['all_res'], 10)
            self.assertEqual(art['mods']['divine_amp'], 10)

    def test_artifact_class_restriction(self):
        from game.core.entities import Player
        rng = random.Random(4)
        art = _artifact(rng, artifact_cls='mage', quality='fine')
        self.assertIn('限定职业', equip_sys.req_text(art))
        warrior = Player()
        warrior.cls = 'berserker'                            # 战士系
        mage = Player()
        for pl in (warrior, mage):
            pl.strength = pl.dexterity = pl.intellect = 100  # 满足属性需求, 只考察职业限制
        mage.cls = 'archmage'                                # 法师系
        self.assertIn('限定职业', equip_sys.requirement_failure(warrior, art))
        self.assertIsNone(equip_sys.requirement_failure(mage, art))
        generic = _artifact(rng, artifact_cls='', quality='fine')
        self.assertNotIn('artifact_cls', generic)
        self.assertIsNone(equip_sys.requirement_failure(warrior, generic))

    def test_artifact_grants_all_res_and_divine_amp_to_player(self):
        g = Game(seed=3)
        p = g.player
        rng = random.Random(5)
        low = _artifact(rng, artifact_cls='', slot='weapon', quality='excellent')
        equip_sys.equip_item(p, low)
        self.assertEqual(p.all_res(), 5)                    # 低级神器: 5 点
        self.assertEqual(p.divine_amp(), 5)
        high = _artifact(rng, artifact_cls='', slot='helmet', quality='perfect')
        equip_sys.equip_item(p, high)
        self.assertEqual(p.all_res(), 15)                   # 高级神器: 10 点
        self.assertEqual(p.divine_amp(), 15)

    def test_artifact_grade_by_quality(self):
        rng = random.Random(9)
        for q in ('common', 'fine', 'excellent'):
            art = _artifact(rng, quality=q)
            self.assertEqual(equip_sys.artifact_grade(art), 'low')
            self.assertEqual(equip_sys.artifact_points(art), 5)
            self.assertEqual(art['mods']['all_res'], 5)
            self.assertEqual(art['mods']['divine_amp'], 5)
            self.assertIn('低级神器', equip_sys.full_name(art))
        for q in ('perfect', 'transcendent'):
            art = _artifact(rng, quality=q)
            self.assertEqual(equip_sys.artifact_grade(art), 'high')
            self.assertEqual(equip_sys.artifact_points(art), 10)
            self.assertEqual(art['mods']['all_res'], 10)
            self.assertEqual(art['mods']['divine_amp'], 10)
            self.assertIn('高级神器', equip_sys.full_name(art))
        for grade in ('low', 'high'):
            art = _artifact(rng, artifact_grade=grade)
            self.assertEqual(equip_sys.artifact_grade(art), grade)

    def test_all_res_reduces_incoming_damage_and_negative_chance(self):
        from game.systems import combat
        dmg_plain = combat.monster_damage(100, 0, random.Random(1), mult=1.0)[0]
        dmg_res = combat.monster_damage(100, 0, random.Random(1), mult=1.0, all_res=10)[0]
        self.assertLess(dmg_res, dmg_plain)
        self.assertEqual(dmg_res, int(dmg_plain * 0.9))
        g = Game(seed=3)
        self.assertEqual(g._neg_chance(30), 30)
        g.player.mods['all_res'] = 10
        self.assertEqual(g._neg_chance(30), 20)             # 30% 即死 → 20%
        g.player.mods['all_res'] = 30
        self.assertEqual(g._neg_chance(30), 0)              # 3 件神器 → 0%

    def test_divine_amp_boosts_damage_buffs_and_duration(self):
        g = Game(seed=3)
        p = g.player
        _open_arena(g)
        target = Monster(11, 10, '木桩', 'o', 'yellow', 10 ** 6, 10 ** 6, 1, 0, 1)
        g.monsters = [target]
        p.mods['crit'] = -10 ** 6                       # 关闭暴击, 让两次伤害只差神力增幅
        g.rng = random.Random(0)
        before = target.hp
        g._strike_monster(target, mult=1.0)
        plain = before - target.hp
        target.hp = before = target.max_hp
        p.mods['divine_amp'] = 10
        g.rng = random.Random(0)
        g._strike_monster(target, mult=1.0)
        amped = before - target.hp
        self.assertEqual(amped, int(plain * 1.1))
        # 增益效果 +10%, 持续 +10% (化整数)
        g._apply_buff('atk_pct', 40, 10)
        buff = next(b for b in p.buffs if b['key'] == 'atk_pct')
        self.assertEqual(buff['value'], 44)
        self.assertEqual(buff['turns'], 11 + 1)

    def test_rename_artifacts_on_win(self):
        g = Game(seed=3)
        p = g.player
        rng = random.Random(6)
        worn = _artifact(rng, artifact_cls='', slot='weapon', quality='perfect')
        equip_sys.equip_item(p, worn)
        bag_art = _artifact(rng, artifact_cls='', slot='shoes', quality='perfect')
        bag_suffix = bag_art['suffix']
        p.bag_items.append(bag_art)
        # 遗失战场的专属职业神器: 通关后也保持英雄之名
        exclusive = _artifact(rng, artifact_cls='warrior', slot='helmet', quality='perfect',
                              keep_hero_name=True)
        exclusive_suffix = exclusive['suffix']
        equip_sys.equip_item(p, exclusive)
        self.assertEqual(equip_sys.rename_artifacts(p, '测试勇者'), 1)
        self.assertEqual(p.equipment['weapon']['suffix'], '测试勇者')     # 身上装备 → 玩家署名
        self.assertEqual(p.bag_items[0]['suffix'], bag_suffix)            # 背包里的不改名
        self.assertEqual(p.equipment['helmet']['suffix'], exclusive_suffix)  # 专属神器改名
        self.assertIn('·测试勇者', equip_sys.full_name(p.equipment['weapon']))

    def test_sacrifice_low_artifact(self):
        g = Game(seed=3)
        p = g.player
        rng = random.Random(7)
        g._learn_skill('heavy_strike')
        art = _artifact(rng, artifact_cls='', slot='weapon', quality='fine')
        equip_sys.equip_item(p, art)
        self.assertEqual(p.all_res(), 5)
        p.hp = 1
        p.mp = 0
        attrs_before = p.attr_dict()
        g.overlay = {'type': 'character', 'page': 1}
        g.step('s')                                        # 属性面板装备页按 s 打开神化-献祭
        self.assertEqual(g.overlay['type'], 'sacrifice')
        g.step('1')                                        # 选择第 1 件神器
        self.assertEqual(g.overlay['stage'], 'skill')
        opts = g._sacrifice_skill_options()
        g.step(str(opts.index('heavy_strike') + 1))
        self.assertIsNone(g.overlay)
        self.assertEqual(p.all_res(), 2)                   # 低级神器: 永久全抗性 +2
        self.assertEqual(p.divine_amp(), 2)                # 永久神力增幅 +2
        self.assertEqual(progression.skill_level(p, 'heavy_strike'), 6)   # 技能 +5 级
        lost_attrs = sum(art['mods'].get(k, 0) for k in ('strength', 'dexterity', 'intellect'))
        self.assertEqual(sum(p.attr_dict().values()) - sum(attrs_before.values()),
                         15 - lost_attrs)                  # 随机属性共 +15 点 (扣除卸下神器的属性词缀)
        self.assertEqual(p.hp, p.max_hp)                   # 状态全满
        self.assertEqual(p.mp, p.max_mp)
        self.assertEqual(g._owned_artifacts(), [])         # 神器已消失

    def test_sacrifice_high_artifact_maxes_skill(self):
        g = Game(seed=4)
        p = g.player
        rng = random.Random(8)
        g._learn_skill('heavy_strike')
        p.skill_levels['heavy_strike'] = 3
        art = _artifact(rng, artifact_cls='', slot='weapon', quality='transcendent')
        p.bag_items.append(art)
        p.hp = 1
        g.overlay = {'type': 'bag', 'page': 0, 'note': ''}
        g.step('s')
        self.assertEqual(g.overlay['type'], 'sacrifice')
        g.step('1')
        opts = g._sacrifice_skill_options()
        g.step(str(opts.index('heavy_strike') + 1))
        self.assertEqual(p.all_res(), 5)                   # 高级神器: 永久全抗性 +5
        self.assertEqual(p.divine_amp(), 5)
        self.assertEqual(progression.skill_level(p, 'heavy_strike'),
                         progression.max_skill_level('heavy_strike', p))   # 直接满级
        self.assertEqual(p.bag_items, [])
        self.assertEqual(p.hp, p.max_hp)


class DemonHeartTest(unittest.TestCase):
    def test_final_boss_has_archdemon_heart(self):
        g = Game(seed=8)
        g.new_level(30)
        boss = next(m for m in g.monsters if m.is_boss)
        self.assertIn('archdemon_heart', [ab['id'] for ab in boss.abilities])
        self.assertEqual(boss.all_res, 10)
        self.assertEqual(boss.divine_amp, 10)
        self.assertEqual(boss.execute_chance, 30)
        self.assertIn('魔王之心', MONSTER_SKILLS['archdemon_heart']['name'])
        desc = MONSTER_SKILLS['archdemon_heart']
        self.assertEqual(desc['all_res'], 10)
        self.assertEqual(desc['divine_amp'], 10)
        self.assertEqual(desc['execute_chance'], 30)

    def test_execute_chance_kills_player_and_is_reduced_by_all_res(self):
        def deaths(all_res):
            g = Game(seed=8)
            g.new_level(30)
            boss = next(m for m in g.monsters if m.is_boss)
            g.monsters = [boss]
            p = g.player
            p.mods['dodge'] = -10 ** 6          # 必定命中
            p.mods['all_res'] = all_res
            g.rng = random.Random(123)
            for _ in range(300):
                if g.status != 'running':
                    break
                p.hp = 10 ** 9                  # 血量足够高: 只会因致死判定而死亡
                g._monster_attack(boss)
            return g.status == 'dead', g.messages

        died, msgs = deaths(0)
        self.assertTrue(died)
        self.assertTrue(any('致死判定' in text for text, _c in msgs))
        # 4 件神器 = 40 全抗性 > 40% (30 + 10 神力增幅) 致死几率 → 0
        survived, _msgs = deaths(40)
        self.assertFalse(survived)

    def test_monster_all_res_and_divine_amp_apply(self):
        g = Game(seed=3)
        _open_arena(g)
        p = g.player
        target = Monster(11, 10, '木桩', 'o', 'yellow', 10 ** 6, 10 ** 6, 1, 0, 1)
        g.monsters = [target]
        p.mods['crit'] = -10 ** 6
        g.rng = random.Random(0)
        before = target.max_hp
        g._strike_monster(target, mult=1.0)
        plain = before - target.hp
        target.hp = before
        target.all_res = 10
        g.rng = random.Random(0)
        g._strike_monster(target, mult=1.0)
        self.assertEqual(before - target.hp, int(plain * 0.9))
        # 怪物的神力增幅: 造成的伤害 +10%
        m = Monster(11, 10, '魔化怪', 'o', 'yellow', 10 ** 6, 10 ** 6, 200, 0, 1)
        g.monsters = [m]
        p.mods['dodge'] = -10 ** 6
        p.hp = 10 ** 6
        g.rng = random.Random(7)
        g._monster_attack(m)
        d1 = 10 ** 6 - p.hp
        p.hp = 10 ** 6
        m.divine_amp = 10
        g.rng = random.Random(7)
        g._monster_attack(m)
        d2 = 10 ** 6 - p.hp
        self.assertEqual(d2, int(d1 * 1.1))


class DungeonV2Test(unittest.TestCase):
    def test_gatekeeper_on_dungeon_floors_only(self):
        for depth in (10, 15, 20, 25):
            g = Game(seed=1)
            g.new_level(depth)
            gk = [m for m in g.monsters if m.kind == 'gatekeeper']
            self.assertEqual(len(gk), 1, depth)
            self.assertEqual(gk[0].dungeon, DUNGEON_FLOORS[depth])
        g = Game(seed=1)
        g.new_level(9)
        self.assertFalse(any(m.kind == 'gatekeeper' for m in g.monsters))

    def test_gatekeeper_drops_portal_and_enter_dungeon(self):
        g = Game(seed=11)
        _enter_dungeon(g, 10)
        self.assertEqual(g.dungeon['id'], 'necropolis')
        self.assertEqual(g.dungeon['layer'], 1)
        self.assertIsNone(g.merchant)
        kinds = {}
        for m in g.monsters:
            kinds[m.kind] = kinds.get(m.kind, 0) + 1
        self.assertEqual(kinds.get('dungeon_boss'), 3)          # 3 个小首领
        self.assertEqual(kinds.get('dungeon_mob'), 10 * 5)      # 层数 × 5 的各类兵
        mob = next(m for m in g.monsters if m.kind == 'dungeon_mob')
        self.assertEqual(mob.dungeon, 'necropolis')
        self.assertLess(mob.xp, int(round(1e9)))               # 经验金币减半 (远小于普通曲线)
        self.assertIn('亡灵', mob.name)

    def test_dungeon_layers_and_clear_removes_portal(self):
        g = Game(seed=12)
        _enter_dungeon(g, 10)
        sx, sy = _stairs_pos(g)
        g.player.x, g.player.y = sx, sy
        g.step('>')
        _dismiss_dungeon_info(g)
        self.assertEqual(g.dungeon['layer'], 2)
        bosses = [m for m in g.monsters if m.kind == 'dungeon_boss']
        guards = [m for m in g.monsters if m.kind == 'dungeon_mob']
        self.assertEqual(len(bosses), 4)
        self.assertEqual(len(guards), 4 * (10 // 5))           # 每个首领带 层数/5 只高级怪
        self.assertTrue(all(m.grade == 'elite' for m in guards))
        for m in bosses:
            m.hp = 0
            g._on_monster_killed(m)
        self.assertTrue(g.dungeon['cleared'])
        sx, sy = _stairs_pos(g)
        g.player.x, g.player.y = sx, sy
        g.step('>')
        self.assertIsNone(g.dungeon)
        self.assertEqual(g.depth, 10)
        self.assertFalse(any(it.kind == 'portal' for it in g.items))
        self.assertTrue(g.monsters)                             # 主地图状态已还原

    def test_leaving_dungeon_early_keeps_portal(self):
        g = Game(seed=13)
        _enter_dungeon(g, 10)
        sx, sy = _stairs_pos(g)
        g.player.x, g.player.y = sx, sy
        g.step('>')
        _dismiss_dungeon_info(g)
        sx, sy = _stairs_pos(g)
        g.player.x, g.player.y = sx, sy
        g.step('>')
        self.assertIsNone(g.dungeon)
        self.assertEqual(g.depth, 10)
        self.assertTrue(any(it.kind == 'portal' for it in g.items))

    def test_fallen_field_titans_and_legends(self):
        g = Game(seed=14)
        _enter_dungeon(g, 25)
        self.assertEqual(g.dungeon['id'], FALLEN_FIELD)
        titans = [m for m in g.monsters if m.kind == 'titan']
        self.assertEqual(len(titans), 10)
        for t in titans:
            self.assertEqual(t.all_res, 5)
            self.assertEqual(t.divine_amp, 5)
            self.assertTrue(any(sid.startswith('titan_') for sid in
                                [t.species_skill]))
            self.assertIn(t.legend_cls, TIER3_CLASSES)
            self.assertEqual(t.skill_level, 30)
            self.assertNotIn('legend_heart', [ab['id'] for ab in t.abilities])
        sx, sy = _stairs_pos(g)
        g.player.x, g.player.y = sx, sy
        g.step('>')
        _dismiss_dungeon_info(g)
        legends = [m for m in g.monsters if m.kind == 'legend']
        self.assertEqual(len(legends), 6)
        self.assertEqual({m.legend_cls for m in legends}, set(TIER3_CLASSES))
        for m in legends:
            self.assertEqual(m.all_res, 10)
            self.assertEqual(m.divine_amp, 10)
            ids = [ab['id'] for ab in m.abilities]
            self.assertIn('legend_heart', ids)
            self.assertIn('legend_' + m.legend_cls, ids)
            self.assertGreaterEqual(sum(1 for ab in m.abilities if ab.get('kind')), 6)

    def test_fallen_field_drops_exclusive_artifact_and_transcendent_gear(self):
        g = Game(seed=15)
        _enter_dungeon(g, 25)
        titan = next(m for m in g.monsters if m.kind == 'titan')
        g.rng = random.Random(1)
        # 泰坦: 20% 通用神器 (强制通用时无 artifact_cls)
        art = g._drop_artifact(titan, artifact_cls='', quality='transcendent')
        self.assertEqual(art['tier'], ARTIFACT_TIER)
        self.assertNotIn('artifact_cls', art)
        self.assertEqual(art['quality'], 'transcendent')
        # 传奇英雄: 必掉该职业的专属神器 (位置随机, 品质绝世) + 1 份永久属性药剂
        legend = next(m for m in g.monsters if m.kind == 'titan')
        legend.kind = 'legend'
        legend.legend_cls = 'sage'
        g.items = []
        g._roll_fallen_field_drops(legend)
        arts = [it.payload for it in g.items if it.kind == 'equip' and it.payload.get('artifact')]
        self.assertEqual(len(arts), 1)
        self.assertEqual(arts[0]['artifact_cls'], 'mage')     # 大贤者 → 法师系
        self.assertEqual(arts[0]['quality'], 'transcendent')
        self.assertTrue(arts[0].get('keep_hero_name'))        # 通关后保持英雄之名
        elixirs = [it for it in g.items if it.kind == 'elixir']
        self.assertEqual(len(elixirs), 1)                     # 必掉 1 份永久属性药剂
        # 泰坦: 必掉 1 件装备 + 1 份永久属性药剂, 20% 通用高级神器
        g.items = []
        g.rng = random.Random(1)
        g._roll_fallen_field_drops(titan)
        self.assertEqual(len([it for it in g.items if it.kind == 'elixir']), 1)
        equips = [it.payload for it in g.items if it.kind == 'equip']
        self.assertTrue(all(e['quality'] == 'transcendent' for e in equips))   # 仅绝世品质
        self.assertGreaterEqual(len(equips), 1)
        # 副本首领: 5%-10% 概率掉落低级神器
        self.assertAlmostEqual(dungeon_boss_artifact_chance(9), 0.0)
        self.assertAlmostEqual(dungeon_boss_artifact_chance(10), 0.05)
        self.assertAlmostEqual(dungeon_boss_artifact_chance(25), 0.10)

    def test_dungeon_entry_shows_enemy_info_overlay(self):
        from game.ui import render, terminal
        terminal._COLOR = False
        g = Game(seed=31)
        g.player.lvl = 26
        g.player.cls = 'wargod'
        g.new_level(10)
        gk = next(m for m in g.monsters if m.kind == 'gatekeeper')
        gk.hp = 0
        g._on_monster_killed(gk)
        portal = next(it for it in g.items if it.kind == 'portal')
        g.player.x, g.player.y = portal.x, portal.y
        g._pick_up()
        g.step('1')                                   # 进入副本 → 弹出敌人情报面板
        self.assertEqual(g.overlay['type'], 'dungeon_info')
        frame = render.render_screen(g)
        self.assertIn('敌人情报', frame)
        self.assertIn('亡灵', frame)                  # 列出副本内的敌人
        self.assertIn('首领', frame)                  # 含小首领
        self.assertIn('亡灵之躯', frame)              # 列出副本怪的技能
        self.assertIn('隐身', frame)                  # 刺客类隐身说明
        g.step('x')                                   # 任意键关闭情报面板
        self.assertIsNone(g.overlay)
        # 遗失战场的情报面板还会说明 神性绽放 / 游荡
        g2 = Game(seed=32)
        g2.player.lvl = 26
        g2.player.cls = 'wargod'
        g2.new_level(25)
        gk = next(m for m in g2.monsters if m.kind == 'gatekeeper')
        gk.hp = 0
        g2._on_monster_killed(gk)
        portal = next(it for it in g2.items if it.kind == 'portal')
        g2.player.x, g2.player.y = portal.x, portal.y
        g2._pick_up()
        g2.step('1')
        frames = [render.render_screen(g2)]
        for _ in range(4):                            # 翻页查看全部情报 (神性绽放说明在末页)
            if g2.overlay is None:
                break
            g2.step('d')
            frames.append(render.render_screen(g2))
        joined = '\n'.join(frames)
        self.assertIn('神性绽放', joined)
        self.assertIn('泰坦', joined)
        self.assertIn('游荡', joined)

    def test_divine_bloom_buffs_remaining_bosses(self):
        from game.data.dungeons import DIVINE_BLOOM_GAIN, DIVINE_BLOOM_HEAL_PCT
        from game.core import dungeon_run
        # 第 1 层 (泰坦): 其余首领 +2 全抗性/神力增幅, 回复一半生命
        g = Game(seed=33)
        _enter_dungeon(g, 25)
        titans = [m for m in g.monsters if m.kind == 'titan']
        self.assertEqual(len(titans), 10)
        victim, other = titans[0], titans[1]
        other.hp = 10
        victim.hp = 0
        g._on_monster_killed(victim)
        self.assertEqual(other.all_res, 5 + DIVINE_BLOOM_GAIN[1])
        self.assertEqual(other.divine_amp, 5 + DIVINE_BLOOM_GAIN[1])
        self.assertEqual(other.divine_bloom, 1)
        self.assertGreaterEqual(other.hp, 10 + other.max_hp * DIVINE_BLOOM_HEAL_PCT // 100)
        self.assertTrue(any('神性绽放' in text for text, _c in g.messages))
        # 再次击杀: 继续叠加
        titans[2].hp = 0
        g._on_monster_killed(titans[2])
        self.assertEqual(other.all_res, 5 + 2 * DIVINE_BLOOM_GAIN[1])
        # 第 2 层 (传奇英雄): +5
        g2 = Game(seed=34)
        _enter_dungeon(g2, 25)
        sx, sy = _stairs_pos(g2)
        g2.player.x, g2.player.y = sx, sy
        g2.step('>')
        _dismiss_dungeon_info(g2)
        legends = [m for m in g2.monsters if m.kind == 'legend']
        victim = next(m for m in legends if m.revives == 0)   # 无复活的首领才会真正死亡
        other = next(m for m in legends if m.kind == 'legend' and m is not victim)
        other.hp = 1
        victim.hp = 0
        g2._on_monster_killed(victim)
        self.assertEqual(other.all_res, 10 + DIVINE_BLOOM_GAIN[2])
        self.assertEqual(other.divine_amp, 10 + DIVINE_BLOOM_GAIN[2])
        self.assertGreater(other.hp, other.max_hp // 2)

    def test_fallen_field_bosses_wander_in_patrol_area(self):
        from game.core import dungeon_run
        g = Game(seed=35)
        _open_arena(g, cx=40, cy=10, half=9)
        g.player.lvl = 26
        g.player.cls = 'wargod'
        p = g.player
        titan = dungeon_run.make_titan(g.rng, 25, 48, 10, 'wargod')
        self.assertEqual((titan.home_x, titan.home_y), (48, 10))
        self.assertGreater(titan.patrol_radius, 0)
        g.monsters = [titan]
        # 玩家在视野外 (距离 16 > 警戒范围): 首领不会索敌, 只在游荡区域内随机移动
        p.x, p.y = 32, 10
        positions = set()
        for _ in range(80):
            g.monster_turn()
            positions.add((titan.x, titan.y))
            self.assertLessEqual(max(abs(titan.x - titan.home_x), abs(titan.y - titan.home_y)),
                                 titan.patrol_radius)
            self.assertFalse(titan.aggro)
        self.assertGreater(len(positions), 1)          # 确实在区域内游荡
        # 进入警戒范围 (视野) 后才会发现玩家
        p.x, p.y = titan.x + 1, titan.y
        g.monster_turn()
        self.assertTrue(titan.aggro)

    def test_artifact_drop_chance_by_depth(self):
        from game.data.dungeons import low_artifact_chance
        # 低级神器: 10 层及以上才会掉落
        self.assertEqual(low_artifact_chance(9), 0.0)
        self.assertAlmostEqual(low_artifact_chance(10), 0.05)
        self.assertAlmostEqual(low_artifact_chance(25), 0.10)
        # 高级神器: 20 层及以上才会掉落
        self.assertEqual(boss_artifact_chance(19), 0.0)
        self.assertAlmostEqual(boss_artifact_chance(20), 0.005)
        self.assertAlmostEqual(boss_artifact_chance(25), 0.0075)
        self.assertAlmostEqual(boss_artifact_chance(30), 0.01)

    def test_shop_hidden_artifact_depth_rules(self):
        from game.data.equipment import QUALITY_INDEX
        from game.systems import shop as shop_sys

        class _ForceEquip(random.Random):
            """强制隐藏商品选择「装备」分支。"""
            def choices(self, population, weights=None, k=None):
                return ['equipment'] if 'equipment' in population else ['potion']

        player = Game(seed=1).player
        # 10 层前隐藏商品里不会出现神器
        stock = []
        shop_sys._add_hidden_item(stock, player, 5, _ForceEquip(1))
        self.assertFalse(any(it.get('kind') == 'equipment' for it in stock))
        # 10~19 层: 低级神器 (普通/优良/卓越, 5 点)
        stock = []
        shop_sys._add_hidden_item(stock, player, 12, _ForceEquip(2))
        item = next(it['item'] for it in stock if it.get('kind') == 'equipment')
        self.assertLessEqual(QUALITY_INDEX[item['quality']], 2)
        self.assertEqual(item['mods']['all_res'], 5)
        self.assertEqual(item['mods']['divine_amp'], 5)
        # 20 层及以上: 高级神器 (完美/绝世, 10 点)
        stock = []
        shop_sys._add_hidden_item(stock, player, 22, _ForceEquip(3))
        item = next(it['item'] for it in stock if it.get('kind') == 'equipment')
        self.assertGreaterEqual(QUALITY_INDEX[item['quality']], 3)
        self.assertEqual(item['mods']['all_res'], 10)
        self.assertEqual(item['mods']['divine_amp'], 10)

    def test_monster_stealth_reveals_only_in_attack_range(self):
        g = Game(seed=16)
        _open_arena(g, cx=10, cy=10, half=8)
        g.player.cls = 'ranger'
        g.player.skill_levels['snipe'] = 1
        p = g.player
        self.assertEqual(p.attack_range, 4)
        m = Monster(15, 10, '隐身刺客', 'i', 'magenta', 100, 100, 1, 0, 1)
        m.stealth = True
        g.monsters = [m]
        g.visible = {(x, y) for x in range(5, 17) for y in range(5, 16)}
        self.assertFalse(g.monster_revealed(m))             # 距离 5 > 攻击范围 4
        from game.ui import render, terminal
        terminal._COLOR = False
        rows = render._build_map_lines(g)
        self.assertNotIn('i', rows[1 + 10])                  # 隐身的怪不会显示在地图上
        m.x = 14                                              # 距离 4 → 显身
        self.assertTrue(g.monster_revealed(m))
        rows = render._build_map_lines(g)
        self.assertIn('i', rows[1 + 10])


class SkillCooldownTest(unittest.TestCase):
    def test_skill_tiers_and_cooldowns(self):
        self.assertEqual(skill_sys.skill_tier('heavy_strike'), 'low')       # 基础职业
        self.assertEqual(skill_sys.skill_tier('g_sharp'), 'low')            # 通用
        self.assertEqual(skill_sys.skill_tier('meteor'), 'high')            # 二阶职业
        self.assertEqual(skill_sys.skill_tier('annihilate'), 'ultimate')    # 三转满阶
        self.assertEqual(skill_sys.skill_tier('hunt'), 'ultimate')          # 满层职业技能
        self.assertEqual(skill_sys.skill_cooldown('heavy_strike', 1, 10), 1)
        self.assertEqual(skill_sys.skill_cooldown('heavy_strike', 10, 10), 0)
        self.assertEqual(skill_sys.skill_cooldown('meteor', 1, 10), 2)
        self.assertEqual(skill_sys.skill_cooldown('meteor', 10, 10), 1)
        self.assertEqual(skill_sys.skill_cooldown('annihilate', 1, 10), 3)
        self.assertEqual(skill_sys.skill_cooldown('annihilate', 10, 10), 2)
        self.assertEqual(skill_sys.skill_cooldown('toughness', 1, 10), 0)   # 被动无冷却

    def test_cast_sets_cooldown_and_blocks_recast(self):
        g = Game(seed=17)
        p = g.player
        p.lvl = 20
        p.cls = 'warrior'
        g._learn_skill('heavy_strike')
        _open_arena(g, half=4)
        target = Monster(11, 10, '木桩', 'o', 'yellow', 10 ** 6, 10 ** 6, 1, 0, 1)
        g.monsters = [target]
        p.mp = 999
        g.rng = random.Random(0)
        slot = str(p.active_skills().index('heavy_strike') + 1)
        g.step(slot)
        self.assertEqual(p.skill_cooldowns.get('heavy_strike'), 1)
        mp_after = p.mp
        hp_before = target.hp
        g.step(slot)                                        # 冷却中: 被拒绝, 不扣蓝不出手
        self.assertEqual(p.mp, mp_after)
        self.assertEqual(target.hp, hp_before)
        self.assertTrue(any('冷却' in text for text, _c in g.messages))
        g.step('w')                                         # 进行一个其他行动 (过一回合)
        self.assertEqual(p.skill_cooldowns.get('heavy_strike', 0), 0)
        g.step(slot)
        self.assertLess(target.hp, hp_before)

    def test_max_level_low_skill_has_no_cooldown(self):
        g = Game(seed=18)
        p = g.player
        g._learn_skill('heavy_strike')
        p.skill_levels['heavy_strike'] = progression.max_skill_level('heavy_strike', p)
        _open_arena(g, half=4)
        target = Monster(11, 10, '木桩', 'o', 'yellow', 10 ** 6, 10 ** 6, 1, 0, 1)
        g.monsters = [target]
        p.mp = 999
        slot = str(p.active_skills().index('heavy_strike') + 1)
        g.step(slot)
        self.assertNotIn('heavy_strike', p.skill_cooldowns)
        hp_after_first = target.hp
        g.step(slot)                                        # 满级低级技能无冷却, 可连续施放
        self.assertLess(target.hp, hp_after_first)


if __name__ == '__main__':
    unittest.main()
