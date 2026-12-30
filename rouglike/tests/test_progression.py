# -*- coding: utf-8 -*-
"""升级、转职与技能选择流程测试。"""

import unittest

from game import Game
from game.config import SKILL_REROLL_BASE, exp_for_level
from game.data.classes import CLASSES
from game.data.skills import HEART_SKILLS, SKILLS


def _level_player_to(game, lvl):
    """把玩家升到指定等级 (用于跳过前置等级)。"""
    p = game.player
    p.lvl = lvl - 1
    p.exp_next = exp_for_level(lvl - 1)
    p.exp = p.exp_next - 1
    game._gain_exp(1)


class ProgressionTest(unittest.TestCase):
    def test_normal_level_up_raises_two_random_stats(self):
        g = Game(seed=1)
        p = g.player
        before = (p.strength, p.dexterity, p.intellect)
        p.exp = p.exp_next - 1
        g._gain_exp(1)
        after = (p.strength, p.dexterity, p.intellect)
        changed = [i for i in range(3) if after[i] != before[i]]
        self.assertEqual(p.lvl, 2)
        self.assertEqual(len(changed), 2)      # 随机提升 2 项属性 (力量/敏捷/智力)
        self.assertEqual(p.exp_next, exp_for_level(2))

    def test_level_5_promotion_and_skill_reroll(self):
        g = Game(seed=2)
        p = g.player
        _level_player_to(g, 5)
        self.assertEqual(p.lvl, 5)
        self.assertEqual(p.hp, p.max_hp)
        self.assertIsNotNone(g.overlay)
        self.assertEqual(g.overlay['type'], 'class')
        self.assertEqual(len(g.overlay['options']), 3)

        g.step('1')
        self.assertEqual(p.cls, 'warrior')
        self.assertEqual(g.overlay['type'], 'skill')
        self.assertEqual(g.overlay['picks'], 2)      # 每次转职可学习 2 个技能
        self.assertEqual(len(g.overlay['options']), 5)
        for sid in g.overlay['options']:
            self.assertIn(sid, CLASSES['warrior']['skills'])

        # 金币不足时无法重新随机
        p.gold = 0
        g.step('r')
        self.assertEqual(g.overlay['rerolls'], 0)
        self.assertEqual(p.gold, 0)

        # 重新随机逐次涨价
        p.gold = 100
        g.step('r')
        self.assertEqual(g.overlay['rerolls'], 1)
        self.assertEqual(p.gold, 100 - SKILL_REROLL_BASE)
        g.step('r')
        self.assertEqual(p.gold, 100 - SKILL_REROLL_BASE - (SKILL_REROLL_BASE + 10))

        g.step('1')
        self.assertEqual(g.overlay['type'], 'skill')   # 还可再学 1 个
        self.assertEqual(g.overlay['picks'], 1)
        g.step('q')                                    # 跳过剩余技能
        self.assertIsNone(g.overlay)
        from game.systems import progression
        # 转职额外自动获得职业技能被动 (不占技能栏): 1 个技能栏位 + 不屈之心
        self.assertEqual(progression.skill_slots_used(p), 1)
        self.assertIn('heart_warrior', p.skills)

    def test_passive_skill_mods_applied(self):
        g = Game(seed=2)
        g._learn_skill('toughness')
        p = g.player
        self.assertEqual(p.mods['hp_pct'], 16)
        self.assertEqual(p.mods['df'], 2)

    def test_promotion_ladder_smooth_levels(self):
        from game.config import PROMOTION_LEVELS
        from game.systems import progression
        self.assertEqual(PROMOTION_LEVELS, (5, 12, 20))     # 第一次 5 级, 之后平滑推进, 不再 15 级顶阶
        g = Game(seed=2)
        p = g.player
        _level_player_to(g, 5)
        g.step('1')  # 战士
        g.step('1')  # 选技能 1/2
        g.step('q')  # 跳过第 2 个技能

        # 10 级不再是转职等级
        _level_player_to(g, 10)
        self.assertEqual(p.lvl, 10)
        self.assertIsNone(g.overlay)
        self.assertEqual(p.cls, 'warrior')

        _level_player_to(g, 12)
        self.assertEqual(p.lvl, 12)
        self.assertEqual(g.overlay['type'], 'class')
        self.assertEqual(g.overlay['options'], ['berserker', 'paladin'])
        g.step('1')
        self.assertEqual(p.cls, 'berserker')
        self.assertEqual(g.overlay['type'], 'skill')
        g.step('1')
        g.step('q')
        self.assertEqual(progression.skill_slots_used(p), 2)   # 职业技能不占技能栏

        # 15 级不再是顶阶
        _level_player_to(g, 15)
        self.assertEqual(p.lvl, 15)
        self.assertIsNone(g.overlay)
        self.assertEqual(p.cls, 'berserker')

        # 20 级: 单分支自动晋升顶阶, 直接进入技能选择
        _level_player_to(g, 20)
        self.assertEqual(p.lvl, 20)
        self.assertEqual(p.cls, 'wargod')
        self.assertEqual(g.overlay['type'], 'skill')
        g.step('1')
        g.step('q')
        self.assertEqual(progression.skill_slots_used(p), 3)
        self.assertIsNone(g.overlay)

    def test_promotion_learns_two_skills_and_can_replace(self):
        from game.config import MAX_SKILLS
        from game.systems import progression
        self.assertEqual(MAX_SKILLS, 10)          # 技能栏上限 10
        g = Game(seed=2)
        p = g.player
        _level_player_to(g, 5)
        g.step('1')
        g.step('1')
        self.assertEqual(g.overlay['type'], 'skill')
        g.step('1')                              # 第二个技能
        self.assertIsNone(g.overlay)
        self.assertEqual(progression.skill_slots_used(p), 2)
        self.assertIn('heart_warrior', p.skills)

        # 技能栏塞满 (10 个) 后, 转职学习新技能会进入替换面板
        extra = ['agility', 'precision', 'snipe', 'volley', 'poison_blade', 'fireball', 'toughness', 'iron_wall']
        g.player.skills += extra
        g.player.skill_levels.update({s: 1 for s in extra})
        self.assertEqual(progression.skill_slots_used(p), 10)
        g.overlay = {'type': 'skill', 'cls': 'warrior', 'options': ['battle_cry'], 'rerolls': 0,
                     'picks': 1, 'note': ''}
        g.step('1')
        self.assertEqual(g.overlay['type'], 'replace')
        old_skill = progression.replaceable_skills(p)[0]
        g.step('1')                              # 遗忘第一个可替换技能
        self.assertNotIn(old_skill, p.skills)
        self.assertIn('battle_cry', p.skills)
        self.assertEqual(progression.skill_slots_used(p), 10)
        self.assertIsNone(g.overlay)

    def test_promotion_skills_show_effects_in_replace_panel(self):
        from game.ui import render, terminal
        from game.ui.text import strip_ansi
        terminal._COLOR = False
        g = Game(seed=2)
        p = g.player
        skills = ['toughness', 'heavy_strike', 'whirlwind', 'battle_cry', 'iron_wall',
                  'bloodthirst', 'snipe', 'fireball', 'g_sharp', 'g_tough']
        p.skills = list(skills)
        p.skill_levels = {sid: 2 for sid in skills}
        g.overlay = {'type': 'skill', 'cls': 'warrior', 'options': ['unyielding'], 'rerolls': 0,
                     'picks': 1, 'note': ''}
        g.step('1')
        self.assertEqual(g.overlay['type'], 'replace')
        frame = strip_ansi(render.render_screen(g))
        self.assertIn('当前效果', frame)
        self.assertIn('最大生命 +18%', frame)       # toughness Lv.2 的具体效果
        if g.overlay['pages'] > 1:
            g.step('d')
            frame = strip_ansi(render.render_screen(g))
        self.assertIn('0. [', frame)                # 第 10 个技能用 0 键

    def test_key_level_stats(self):
        from game.data.attributes import KEY_LEVEL_ATTR_GAIN
        g = Game(seed=4)
        p = g.player
        before = (p.strength, p.dexterity, p.intellect)
        _level_player_to(g, 5)
        self.assertEqual(p.strength, before[0] + KEY_LEVEL_ATTR_GAIN['strength'])
        self.assertEqual(p.dexterity, before[1] + KEY_LEVEL_ATTR_GAIN['dexterity'])
        self.assertEqual(p.intellect, before[2] + KEY_LEVEL_ATTR_GAIN['intellect'])
        self.assertEqual(p.mp, p.max_mp)

    def test_skill_categories_and_max_levels(self):
        from game.config import MAX_SKILL_LEVELS
        from game.systems import progression
        self.assertEqual(progression.max_skill_level('g_sharp'), MAX_SKILL_LEVELS['generic'])
        self.assertEqual(progression.max_skill_level('heavy_strike'), MAX_SKILL_LEVELS['class'])
        self.assertEqual(progression.max_skill_level('h_blood_rage'), MAX_SKILL_LEVELS['hidden'])
        self.assertEqual(progression.max_skill_level('race_rat'), MAX_SKILL_LEVELS['race'])
        self.assertEqual(SKILLS['g_sharp']['cat'], 'generic')
        self.assertEqual(SKILLS['heavy_strike']['cat'], 'class')
        self.assertEqual(SKILLS['h_blood_rage']['cls'], 'berserker')

    def test_skill_upgrade_scales_effects(self):
        from game.systems import progression
        g = Game(seed=4)
        p = g.player
        g._learn_skill('toughness')   # 被动: hp_pct 16, df 2
        self.assertEqual(progression.skill_level(p, 'toughness'), 1)
        self.assertEqual(p.mods['df'], 2)
        result, _ = progression.learn_skill(p, 'toughness')  # 已拥有 → 升级
        self.assertEqual(result, 'upgraded')
        self.assertEqual(progression.skill_level(p, 'toughness'), 2)
        # 2 级: df 2 * 1.15 → 2 (round 2.3), hp_pct 16 * 1.15 = 18
        self.assertEqual(p.mods['hp_pct'], 18)
        for _ in range(10):
            progression.upgrade_skill(p, 'toughness')
        self.assertEqual(progression.skill_level(p, 'toughness'), 10)  # 专属技能上限 10 级
        result, _ = progression.upgrade_skill(p, 'toughness')
        self.assertEqual(result, 'maxed')

    def test_generic_skill_max_ten(self):
        from game.systems import progression
        g = Game(seed=4)
        g._learn_skill('g_sharp')
        for _ in range(15):
            progression.upgrade_skill(g.player, 'g_sharp')
        self.assertEqual(progression.skill_level(g.player, 'g_sharp'), 10)

    def test_forget_skill_reverts_passive_mods(self):
        from game.systems import progression
        g = Game(seed=4)
        p = g.player
        g._learn_skill('toughness')
        self.assertEqual(p.mods['hp_pct'], 16)
        self.assertTrue(progression.forget_skill(p, 'toughness'))
        self.assertNotIn('toughness', p.skills)
        self.assertEqual(p.mods['hp_pct'], 0)
        self.assertEqual(p.mods['df'], 0)
        # 职业本命被动不可遗忘
        self._promote_heart(p, 'heart_warrior')
        self.assertFalse(progression.forget_skill(p, 'heart_warrior'))

    def _promote_heart(self, p, sid):
        from game.systems import progression
        progression.learn_skill(p, sid)


class HeartSkillTest(unittest.TestCase):
    """5 级转职自动获得职业技能被动, 之后每 5 级自动升级。"""

    def _promote(self, g, pick):
        """升到 5 级并选择第 pick 个基础职业 (1 战士 / 2 法师 / 3 游侠), 关闭技能选择。"""
        p = g.player
        p.lvl = 4
        p.exp_next = exp_for_level(4)
        p.exp = p.exp_next - 1
        g._gain_exp(1)
        g.step(str(pick))
        g.step('q')          # 跳过技能选择, 只保留转职赠送的本命被动

    def test_heart_granted_by_lineage(self):
        for pick, expected in ((1, 'heart_warrior'), (2, 'heart_mage'), (3, 'heart_ranger')):
            g = Game(seed=2)
            self._promote(g, pick)
            p = g.player
            self.assertIn(expected, p.skills)
            self.assertEqual(SKILLS[expected]['cat'], 'heart')
            self.assertEqual(SKILLS[expected]['name'], {'heart_warrior': '不屈之心',
                                                        'heart_mage': '求知之心',
                                                        'heart_ranger': '狂猎之心'}[expected])

    def test_heart_levels_up_every_five_levels(self):
        from game.systems import progression
        g = Game(seed=2)
        self._promote(g, 1)
        p = g.player
        self.assertEqual(progression.skill_level(p, 'heart_warrior'), 1)
        _level_player_to(g, 10)
        self.assertEqual(progression.skill_level(p, 'heart_warrior'), 2)
        _level_player_to(g, 15)
        self.assertEqual(progression.skill_level(p, 'heart_warrior'), 3)
        # 高等级时封顶 5 级
        for lvl in (20, 25, 30):
            _level_player_to(g, lvl)
        self.assertEqual(progression.skill_level(p, 'heart_warrior'), 5)

    def test_heart_does_not_use_skill_slots_or_shop_upgrade(self):
        from game.systems import progression
        g = Game(seed=2)
        self._promote(g, 1)
        p = g.player
        self.assertIn('heart_warrior', p.skills)
        self.assertEqual(progression.skill_slots_used(p), 0)   # 职业本命被动不占技能栏
        g._learn_skill('battle_cry')
        self.assertEqual(progression.skill_slots_used(p), 1)
        from game.systems import shop as shop_sys
        reason = shop_sys.purchase_block_reason(
            p, {'kind': 'skill_upgrade', 'sid': 'heart_warrior', 'name': '升级', 'price': 1})
        self.assertIn('自动升级', reason)

    def test_warrior_heart_bonuses_and_stun(self):
        import random
        from game.core.entities import Monster
        g = Game(seed=2)
        base = (g.player.atk, g.player.df, g.player.max_hp)
        self._promote(g, 1)
        p = g.player
        self.assertGreater(p.atk, base[0])
        self.assertGreater(p.df, base[1])
        self.assertGreater(p.max_hp, base[2])
        self.assertEqual(p.mod('dodge'), 10)
        self.assertEqual(p.mod('crit_mult'), HEART_SKILLS['heart_warrior']['mods']['crit_mult'])
        self.assertEqual(p.mod('stun_chance'), 5)
        self.assertEqual(p.mod('atk_pct'), 10)
        self.assertEqual(p.mod('hp_pct'), 10)
        self.assertEqual(p.mod('df_pct'), 10)

        rng = random.Random(0)
        dummy = Monster(11, 10, '木桩', 'o', 'yellow', 10 ** 6, 10 ** 6, 1, 0, 1)
        g.monsters = [dummy]
        g.rng = rng
        stunned = False
        for _ in range(1000):
            g._strike_monster(dummy)
            if dummy.stun > 0:
                stunned = True
                break
        self.assertTrue(stunned)

    def test_mage_heart_mp_on_kill_and_range(self):
        from game.core.entities import Monster
        g = Game(seed=2)
        self._promote(g, 2)
        p = g.player
        self.assertEqual(p.mod('mp_pct'), 10)
        self.assertGreaterEqual(p.mod('spell_pct'), 10)
        self.assertEqual(p.mod('spell_crit'), HEART_SKILLS['heart_mage']['mods']['spell_crit'])
        self.assertEqual(p.mod('skill_range'), 1)
        self.assertEqual(p.mod('fov_pct'), 100)
        p.mp = 0
        target = Monster(11, 10, '木桩', 'o', 'yellow', 1, 1, 1, 0, 5, gold=1)
        g.monsters = [target]
        g._on_monster_killed(target)
        self.assertEqual(p.mp, 1)   # 击杀回蓝 (微量)
        self.assertTrue(any('法力' in txt for txt, _c in list(g.messages)[-3:]))
        # 本层怪物清空时会有提示
        self.assertTrue(any('已全部清除' in txt for txt, _c in g.messages))

    def test_spell_crit_applies_to_spells_only(self):
        from game.core.entities import Monster
        g = Game(seed=2)
        self._promote(g, 2)
        p = g.player
        p.mods['skill_crit'] = 0
        p.mods['spell_crit'] = 100
        dummy = Monster(11, 10, '木桩', 'o', 'yellow', 10 ** 6, 10 ** 6, 1, 0, 1)
        g.monsters = [dummy]
        spell_crits = sum(1 for _ in range(30)
                          if g._strike_monster(dummy, dmg_type='magic', skill=True)[1])
        phys_crits = sum(1 for _ in range(30)
                         if g._strike_monster(dummy, dmg_type='physical', skill=True)[1])
        self.assertGreater(spell_crits, 0)
        self.assertEqual(phys_crits, 0)

    def test_skills_cannot_crit_without_skill_crit(self):
        """技能默认不能暴击 (属性暴击只作用于普通攻击), 学习「技能暴击」后才可暴击。"""
        from game.core.entities import Monster
        g = Game(seed=2)
        self._promote(g, 1)
        p = g.player
        p.mods['crit'] = 100          # 属性暴击很高
        p.mods['skill_crit'] = 0
        dummy = Monster(11, 10, '木桩', 'o', 'yellow', 10 ** 8, 10 ** 8, 1, 0, 1)
        g.monsters = [dummy]
        for _ in range(30):
            _, crit, _, _ = g._strike_monster(dummy, mult=1.0, skill=True)
            self.assertFalse(crit)
        p.mods['skill_crit'] = 100
        skill_crits = sum(1 for _ in range(20)
                          if g._strike_monster(dummy, mult=1.0, skill=True)[1])
        self.assertGreater(skill_crits, 0)
        # 普通攻击使用属性暴击率
        basic_crits = sum(1 for _ in range(20)
                          if g._strike_monster(dummy, mult=1.0)[1])
        self.assertGreater(basic_crits, 0)

    def test_promotion_grants_fov_bonus(self):
        for pick, lineage, expected in ((1, 'warrior', 50), (2, 'mage', 100), (3, 'ranger', 50)):
            g = Game(seed=2)
            before = g.player.mod('fov_pct')
            self._promote(g, pick)
            p = g.player
            self.assertEqual(p.mod('fov_pct'), before + expected, lineage)
            self.assertEqual(g.player.mod('fov_pct'), expected)

    def test_heart_skill_range_extends_nearest_skill(self):
        from game.core.entities import Monster
        for pick, sid, heart, dist in ((2, 'fireball', 'heart_mage', 6), (3, 'snipe', 'heart_ranger', 7)):
            g = Game(seed=3)
            self._promote(g, pick)
            p = g.player
            p.mp = 50
            # 目标位于普通射程之外 1 格: 有射程 +1 才能打到
            target = Monster(p.x + dist, p.y, '木桩', 'o', 'yellow', 100, 100, 1, 0, 1)
            g.monsters = [target]
            g.visible = {(target.x, target.y), (p.x, p.y)}
            hp0 = target.hp
            g._cast_skill(sid)
            self.assertLess(target.hp, hp0, heart)
            g.player.skills.remove(heart)
            g.player.skill_levels.pop(heart, None)
            g.player.mods['skill_range'] = 0
            g.monsters = [Monster(p.x + dist, p.y, '木桩', 'o', 'yellow', 100, 100, 1, 0, 1)]
            g.visible = {(p.x + dist, p.y), (p.x, p.y)}
            g._cast_skill(sid)
            self.assertEqual(g.monsters[0].hp, 100)  # 无射程加成时打不到

    def test_ranger_heart_shows_monster_hp_bars(self):
        from game.core.entities import Monster
        from game.ui import render, terminal
        terminal._COLOR = False
        g = Game(seed=3)
        self._promote(g, 3)
        p = g.player
        self.assertEqual(p.mod('skill_range'), 1)
        self.assertEqual(p.mod('fov_pct'), 50)
        self.assertEqual(p.mod('see_monster_hp'), 1)
        m = Monster(p.x, p.y - 1, '木桩', 'o', 'yellow', 5, 10, 1, 0, 1)
        g.grid[p.y - 1][p.x] = g.grid[p.y][p.x]  # 确保目标格可站立且可见
        g.monsters = [m]
        g.update_fov()
        # 血条行由 _monster_hp_lines 直接生成 (与是否在 FOV 内无关)
        lines = render._monster_hp_lines(g)
        self.assertEqual(len(lines), 1)
        self.assertIn('木桩', lines[0])
        self.assertIn('5/10', lines[0])
        p.mods['see_monster_hp'] = 0
        self.assertEqual(render._monster_hp_lines(g), [])

    def test_character_panel_shows_heart_description(self):
        from game.ui import render, terminal
        from game.ui.text import strip_ansi
        terminal._COLOR = False
        g = Game(seed=3)
        self._promote(g, 1)
        g.step('c')
        frame = strip_ansi(render.render_screen(g))
        self.assertIn('[职业] 不屈之心 Lv.1/5', frame)
        self.assertIn('攻击 +10%', frame)
        self.assertIn('眩晕', frame)

    def test_skill_description_uses_current_level(self):
        from game.systems.skills import describe_skill
        from game.systems import progression
        g = Game(seed=3)
        g._learn_skill('heavy_strike')   # 主动: 205% 攻击 +3
        lvl1 = describe_skill('heavy_strike', 1)
        lvl3 = describe_skill('heavy_strike', 3)
        self.assertIn('205%', lvl1)
        self.assertIn('额外 +3', lvl1)
        self.assertIn('266%', lvl3)      # 205% × 1.3 = 266.5 → 266 (四舍六入五成双)
        self.assertIn('额外 +4', lvl3)    # 3 × 1.3 = 3.9 → 4
        # 被动技能也按等级换算显示
        g._learn_skill('toughness')      # 最大生命 +16%, 防御 +2
        self.assertIn('最大生命 +16%', describe_skill('toughness', 1))
        self.assertIn('防御 +2', describe_skill('toughness', 1))
        self.assertIn('最大生命 +23%', describe_skill('toughness', 4))   # 16 × 1.45
        self.assertIn('防御 +3', describe_skill('toughness', 4))
        self.assertEqual(describe_skill('toughness', 1),
                         describe_skill('toughness', progression.skill_level(g.player, 'toughness')))

    def test_fov_grows_with_heart(self):
        from game.config import FLOOR
        g = Game(seed=4)
        p = g.player
        for yy in range(0, 20):
            for xx in range(5, 55):
                g.grid[yy][xx] = FLOOR
        p.x, p.y = 30, 10
        g.update_fov()
        base = len(g.visible)
        self._promote(g, 2)
        p.x, p.y = 30, 10
        g.update_fov()
        self.assertGreater(len(g.visible), base)


if __name__ == '__main__':
    unittest.main()
