# -*- coding: utf-8 -*-
"""技能数据表与属性修正描述。

主动技能 kind:
    strike   对相邻敌人          nearest  对范围内最近敌人
    nova     对周围半径内敌人     volley   对所有可见敌人
    multi    对随机多个可见敌人   buff     自身增益         heal 回复生命

伤害类型 dmg_type:
    physical 物理 (受目标防御与物理抗性影响, 会被闪避)
    magic    法术 (受目标魔法抗性/元素抗性/魔法折射影响, 受法术伤害加成)
    true     真实伤害 (无视防御与一切抗性/折射)

被动技能 mods 会累加到玩家属性修正 (Player.mods) 中。
技能默认不能暴击: 需要的技能暴击率来自 skill_crit / spell_crit (由技能或装备提供)。
"""

from ..config import STATUS_TURN_BONUS

SKILLS = {
    # ----- 战士 -----
    'heavy_strike': {'name': '重击', 'type': 'active', 'cost': 4, 'kind': 'nearest', 'range': 2, 'mult': 2.05, 'bonus': 3,
                     'desc': '对 2 格内最近敌人造成 205% 攻击 +3 物理伤害'},
    'whirlwind': {'name': '旋风斩', 'type': 'active', 'cost': 7, 'kind': 'nova', 'radius': 2, 'mult': 1.15,
                  'desc': '对周围 2 格内所有敌人造成 115% 攻击物理伤害'},
    'battle_cry': {'name': '战吼', 'type': 'active', 'cost': 6, 'kind': 'buff', 'buffs': [('atk_pct', 40, 3)],
                   'desc': '6 回合内攻击 +40%'},
    'toughness': {'name': '坚韧', 'type': 'passive', 'mods': {'hp_pct': 16, 'df': 2},
                  'desc': '最大生命 +16%, 防御 +2'},
    'bloodthirst': {'name': '嗜血', 'type': 'passive', 'mods': {'lifesteal_kill': 12},
                    'desc': '每次击杀回复 12% 最大生命'},
    'iron_wall': {'name': '铁壁', 'type': 'passive', 'mods': {'dmg_reduce': 10, 'df': 1},
                  'desc': '受到伤害 -10%, 防御 +1'},
    'armor_break': {'name': '破甲斩', 'type': 'active', 'cost': 6, 'kind': 'nearest', 'range': 2, 'mult': 1.7, 'bonus': 2,
                    'desc': '对 2 格内最近敌人造成 170% 攻击 +2 物理伤害'},
    'true_cleave': {'name': '断罪斩', 'type': 'active', 'cost': 8, 'kind': 'strike', 'mult': 1.6, 'bonus': 4,
                    'dmg_type': 'true', 'desc': '对相邻敌人造成 160% 攻击 +4 真实伤害 (无视防御与抗性)'},
    'unyielding': {'name': '不屈', 'type': 'passive', 'mods': {'hp_pct': 10, 'dmg_reduce': 8},
                   'desc': '最大生命 +10%, 受到伤害 -8%'},
    'armor_crush': {'name': '碎甲击', 'type': 'active', 'cost': 6, 'kind': 'nearest', 'range': 2, 'mult': 1.45, 'bonus': 2,
                    'debuff': ('phys_res', 12, 3),
                    'desc': '对 2 格内最近敌人造成 145% 攻击 +2 物理伤害, 并碎甲 (物理抗性 -12, 3 回合)'},
    'sunder_focus': {'name': '破防专注', 'type': 'passive', 'mods': {'phys_pen': 4, 'hit': 3},
                     'desc': '物理穿透 +4%, 命中 +3% (对抗怪物闪避)'},
    # ----- 法师 -----
    'fireball': {'name': '火球术', 'type': 'active', 'cost': 8, 'kind': 'nearest', 'range': 5, 'mult': 2.8, 'bonus': 12,
                 'spell': True, 'element': 'fire', 'desc': '对 5 格内最近敌人造成 280% 法伤 +12 火元素伤害'},
    'frost_nova': {'name': '冰霜新星', 'type': 'active', 'cost': 12, 'kind': 'nova', 'radius': 2, 'mult': 1.4, 'stun': 1,
                   'spell': True, 'element': 'frost', 'desc': '冻结周围 2 格内敌人 1 回合并造成 140% 冰元素法伤'},
    'arcane_missiles': {'name': '奥术飞弹', 'type': 'active', 'cost': 10, 'kind': 'nearest', 'range': 5, 'mult': 1.0,
                        'hits': 3, 'spell': True, 'desc': '对 5 格内最近敌人发射 3 发飞弹, 每发 100% 奥术法伤'},
    'mana_surge': {'name': '法力涌动', 'type': 'passive', 'mods': {'max_mp': 25, 'mp_regen': 2},
                   'desc': '最大法力 +25, 每回合回蓝 +2'},
    'spell_power': {'name': '法术强化', 'type': 'passive', 'mods': {'spell_pct': 50},
                    'desc': '法术伤害 +50%'},
    'mana_shield': {'name': '魔力护盾', 'type': 'passive', 'mods': {'mana_shield': 50},
                    'desc': '受到伤害的 50% 由法力承担 (2 点法力抵消 1 点伤害)'},
    'thunder_strike': {'name': '落雷', 'type': 'active', 'cost': 9, 'kind': 'nearest', 'range': 4, 'mult': 2.2, 'bonus': 6,
                       'spell': True, 'element': 'lightning', 'desc': '对 4 格内最近敌人造成 220% 法伤 +6 雷元素伤害'},
    'void_pierce': {'name': '虚空穿刺', 'type': 'active', 'cost': 10, 'kind': 'nearest', 'range': 4, 'mult': 1.5, 'bonus': 8,
                    'spell': True, 'dmg_type': 'true',
                    'desc': '对 4 格内最近敌人造成 150% 法伤 +8 真实伤害 (无视魔免、防御与折射)'},
    'spell_insight': {'name': '法术洞察', 'type': 'passive', 'mods': {'skill_crit': 5, 'spell_crit': 5},
                      'desc': '技能暴击率 +5%, 法术暴击 +5%'},
    'spell_break': {'name': '破法', 'type': 'active', 'cost': 9, 'kind': 'nearest', 'range': 4, 'mult': 1.5,
                    'spell': True, 'debuff': ('magic_res', 10, 3),
                    'desc': '对 4 格内最近敌人造成 150% 法伤, 并削弱其魔法抗性 (魔免 -10, 3 回合)'},
    'arcane_penetration': {'name': '奥术穿透', 'type': 'passive', 'mods': {'magic_pen': 4, 'elem_pen': 4},
                           'desc': '法术穿透 +4%, 元素穿透 +4%'},
    # ----- 游侠 -----
    'snipe': {'name': '精准射击', 'type': 'active', 'cost': 6, 'kind': 'nearest', 'range': 6, 'mult': 2.4,
              'desc': '对 6 格内最近敌人造成 240% 攻击物理伤害'},
    'volley': {'name': '箭雨', 'type': 'active', 'cost': 14, 'kind': 'volley', 'mult': 1.3,
               'desc': '对所有可见敌人造成 130% 攻击物理伤害'},
    'poison_blade': {'name': '毒刃', 'type': 'active', 'cost': 8, 'kind': 'strike', 'mult': 1.4, 'dot': (3, 8),
                     'desc': '对相邻敌人造成 140% 攻击物理伤害, 并使其中毒 3 回合 (每回合 8 伤害)'},
    'precision': {'name': '精准', 'type': 'passive', 'mods': {'crit': 16},
                  'desc': '暴击率 +16% (暴击造成 150% 伤害)'},
    'agility': {'name': '灵巧', 'type': 'passive', 'mods': {'dodge': 15, 'atk': 2},
                'desc': '闪避率 +15%, 攻击 +2'},
    'hunter_instinct': {'name': '猎手本能', 'type': 'passive', 'mods': {'atk': 4, 'crit_mult': 36},
                        'desc': '攻击 +4, 暴击伤害 +36%'},
    'pierce_arrow': {'name': '穿甲箭', 'type': 'active', 'cost': 7, 'kind': 'nearest', 'range': 5, 'mult': 1.6, 'bonus': 4,
                     'dmg_type': 'true', 'desc': '对 5 格内最近敌人造成 160% 攻击 +4 真实伤害 (无视防御与抗性)'},
    'fire_arrow': {'name': '火矢', 'type': 'active', 'cost': 8, 'kind': 'nearest', 'range': 5, 'mult': 1.8, 'dot': (2, 8),
                   'element': 'fire', 'desc': '对 5 格内最近敌人造成 180% 攻击伤害并灼烧 2 回合 (每回合 8 伤害)'},
    'keen_instinct': {'name': '战斗直觉', 'type': 'passive', 'mods': {'skill_crit': 5, 'crit': 4},
                      'desc': '技能暴击率 +5%, 暴击率 +4%'},
    'shatter_shot': {'name': '碎甲箭', 'type': 'active', 'cost': 7, 'kind': 'nearest', 'range': 4, 'mult': 1.45, 'bonus': 2,
                     'debuff': ('phys_res', 10, 3),
                     'desc': '对 4 格内最近敌人造成 145% 攻击 +2 物理伤害, 并碎甲 (物理抗性 -10, 3 回合)'},
    'steady_aim': {'name': '稳定瞄准', 'type': 'passive', 'mods': {'hit': 5, 'refract_resist': 10},
                   'desc': '命中 +5%, 折射抵抗 +10% (削弱物理/魔法折射)'},
    # ----- 狂战士 -----
    'frenzy': {'name': '狂暴', 'type': 'active', 'cost': 9, 'kind': 'buff', 'buffs': [('atk_pct', 80, 3)],
               'desc': '6 回合内攻击 +80%'},
    'blood_cleave': {'name': '嗜血斩', 'type': 'active', 'cost': 7, 'kind': 'nearest', 'range': 2, 'mult': 2.6, 'drain': 30,
                     'desc': '对 2 格内最近敌人造成 260% 攻击伤害, 并回复伤害的 30% 生命'},
    'executioner': {'name': '处决', 'type': 'passive', 'mods': {'execute': 60},
                    'desc': '对生命低于 30% 的敌人伤害 +60%'},
    'berserk_vitality': {'name': '狂战之躯', 'type': 'passive', 'mods': {'hp_pct': 10, 'atk': 3},
                         'desc': '最大生命 +10%, 攻击 +3'},
    'savage_penetration': {'name': '狂暴穿透', 'type': 'passive', 'mods': {'phys_pen': 6, 'hit': 4},
                           'desc': '物理穿透 +6%, 命中 +4%'},
    # ----- 圣骑士 -----
    'holy_light': {'name': '圣光', 'type': 'active', 'cost': 9, 'kind': 'heal', 'heal_pct': 30,
                   'desc': '回复 30% 最大生命'},
    'shield_bash': {'name': '盾击', 'type': 'active', 'cost': 6, 'kind': 'nearest', 'range': 2, 'mult': 1.4, 'def_scale': 2,
                    'stun': 1, 'desc': '对 2 格内最近敌人造成 140% 攻击 + 200% 防御伤害并眩晕 1 回合'},
    'divine_guard': {'name': '神圣守护', 'type': 'passive', 'mods': {'dmg_reduce': 12, 'df': 3},
                     'desc': '受到伤害 -12%, 防御 +3'},
    'retribution': {'name': '惩戒', 'type': 'passive', 'mods': {'thorns': 50},
                    'desc': '受到近战攻击时反弹 50% 攻击力的伤害'},
    'holy_sunder': {'name': '圣光碎甲', 'type': 'active', 'cost': 8, 'kind': 'nearest', 'range': 2, 'mult': 1.45,
                    'debuff': ('phys_res', 10, 3),
                    'desc': '对 2 格内最近敌人造成 145% 攻击物理伤害, 并碎甲 (物理抗性 -10, 3 回合)'},
    # ----- 大法师 -----
    'meteor': {'name': '陨石术', 'type': 'active', 'cost': 14, 'kind': 'nearest', 'range': 5, 'mult': 4.8, 'bonus': 20,
               'spell': True, 'element': 'fire', 'desc': '对 5 格内最近敌人造成 480% 法伤 +20 火元素伤害'},
    'chain_lightning': {'name': '闪电链', 'type': 'active', 'cost': 12, 'kind': 'multi', 'count': 3, 'mult': 2.2,
                        'spell': True, 'element': 'lightning', 'desc': '对最多 3 个可见敌人各造成 220% 雷元素法伤'},
    'arcane_mastery': {'name': '奥术精通', 'type': 'passive', 'mods': {'spell_pct': 30, 'max_mp': 30},
                       'desc': '法术伤害 +30%, 最大法力 +30'},
    'meditation': {'name': '冥想', 'type': 'passive', 'mods': {'mp_regen': 3, 'max_mp': 20},
                   'desc': '每回合回蓝 +3, 最大法力 +20'},
    'spell_pierce': {'name': '法术穿刺', 'type': 'passive', 'mods': {'magic_pen': 6, 'elem_pen': 6},
                     'desc': '法术穿透 +6%, 元素穿透 +6% (对抗高魔免与元素抗性)'},
    # ----- 元素使 -----
    'inferno': {'name': '烈焰风暴', 'type': 'active', 'cost': 14, 'kind': 'volley', 'mult': 1.8, 'dot': (2, 8),
                'spell': True, 'element': 'fire', 'desc': '对所有可见敌人造成 180% 火元素法伤并灼烧 2 回合 (每回合 8 伤害)'},
    'ice_armor': {'name': '寒冰护甲', 'type': 'active', 'cost': 10, 'kind': 'nova', 'radius': 1, 'mult': 1.0, 'stun': 1,
                  'buffs': [('dmg_reduce', 40, 3)], 'spell': True, 'element': 'frost',
                  'desc': '6 回合内受伤 -40%, 冻结周围 1 格敌人 1 回合并造成 100% 冰元素法伤'},
    'elemental_mastery': {'name': '元素掌控', 'type': 'passive', 'mods': {'spell_pct': 25, 'max_mp': 25, 'mp_regen': 2},
                          'desc': '法术伤害 +25%, 最大法力 +25, 每回合回蓝 +2'},
    'elemental_body': {'name': '元素之躯', 'type': 'passive', 'mods': {'hp_pct': 25, 'dmg_reduce': 15},
                       'desc': '最大生命 +25%, 受到伤害 -15%'},
    'element_sunder': {'name': '元素剥离', 'type': 'active', 'cost': 12, 'kind': 'volley', 'mult': 1.2,
                       'spell': True, 'debuff': ('elem_res', 12, 3),
                       'desc': '对所有可见敌人造成 120% 法伤, 并剥离其元素抗性 (元素抗性 -12, 3 回合)'},
    # ----- 神射手 -----
    'piercing_shot': {'name': '穿透射击', 'type': 'active', 'cost': 14, 'kind': 'volley', 'mult': 1.6,
                      'desc': '对所有可见敌人造成 160% 攻击物理伤害'},
    'aimed_shot': {'name': '致命狙击', 'type': 'active', 'cost': 8, 'kind': 'nearest', 'range': 8, 'mult': 3.6,
                   'desc': '对 8 格内最近敌人造成 360% 攻击物理伤害'},
    'eagle_eye': {'name': '鹰眼', 'type': 'passive', 'mods': {'crit': 18, 'crit_mult': 22},
                  'desc': '暴击率 +18%, 暴击伤害 +22%'},
    'rapid_fire': {'name': '连射', 'type': 'passive', 'mods': {'atk': 6, 'crit': 8},
                   'desc': '攻击 +6, 暴击率 +8%'},
    'armor_piercer': {'name': '破甲狙击', 'type': 'passive', 'mods': {'phys_pen': 6, 'refract_resist': 12},
                      'desc': '物理穿透 +6%, 折射抵抗 +12% (对抗物理折射与物理抗性)'},
    # ----- 刺客 -----
    'shadow_strike': {'name': '暗影突袭', 'type': 'active', 'cost': 8, 'kind': 'nearest', 'range': 3, 'mult': 3.2,
                      'desc': '对 3 格内最近敌人造成 320% 攻击物理伤害'},
    'poison_cloud': {'name': '毒雾', 'type': 'active', 'cost': 12, 'kind': 'nova', 'radius': 2, 'mult': 0.8, 'dot': (3, 12),
                     'desc': '对周围 2 格内所有敌人造成 80% 攻击伤害, 并中毒 3 回合 (每回合 12 伤害)'},
    'lethality': {'name': '致命', 'type': 'passive', 'mods': {'crit': 18, 'crit_mult': 32},
                  'desc': '暴击率 +18%, 暴击伤害 +32%'},
    'shadow_step': {'name': '影步', 'type': 'passive', 'mods': {'dodge': 25, 'atk': 5},
                    'desc': '闪避率 +25%, 攻击 +5'},
    'shadow_pierce': {'name': '影袭破甲', 'type': 'active', 'cost': 8, 'kind': 'nearest', 'range': 3, 'mult': 1.7,
                      'bonus': 3, 'debuff': ('dodge', 15, 3),
                      'desc': '对 3 格内最近敌人造成 170% 攻击 +3 物理伤害, 并降低其闪避 15% (3 回合)'},
    # ----- 战神 -----
    'annihilate': {'name': '灭世一击', 'type': 'active', 'cost': 14, 'kind': 'nearest', 'range': 4, 'mult': 4.5, 'bonus': 16,
                   'desc': '对 4 格内最近敌人造成 450% 攻击 +16 物理伤害'},
    'battle_trance': {'name': '战斗专注', 'type': 'active', 'cost': 9, 'kind': 'buff',
                      'buffs': [('atk_pct', 50, 4), ('dmg_reduce', 20, 4)],
                      'desc': '7 回合内攻击 +50%, 受到伤害 -20%'},
    'undying': {'name': '不屈战意', 'type': 'passive', 'mods': {'hp_pct': 20, 'dmg_reduce': 10},
                'desc': '最大生命 +20%, 受到伤害 -10%'},
    'slayer': {'name': '屠戮', 'type': 'passive', 'mods': {'atk': 5, 'lifesteal_kill': 15},
               'desc': '攻击 +5, 击杀回复 15% 最大生命'},
    'war_breaker': {'name': '破军', 'type': 'passive', 'mods': {'phys_pen': 8, 'hit': 5},
                    'desc': '物理穿透 +8%, 命中 +5%'},
    # ----- 神罚骑士 -----
    'judgment': {'name': '神罚', 'type': 'active', 'cost': 11, 'kind': 'nova', 'radius': 2, 'mult': 2.0, 'stun': 1,
                 'desc': '对周围 2 格内所有敌人造成 200% 攻击物理伤害并眩晕 1 回合'},
    'sanctuary': {'name': '庇护', 'type': 'active', 'cost': 12, 'kind': 'heal', 'heal_pct': 40,
                  'buffs': [('dmg_reduce', 30, 3)], 'desc': '回复 40% 最大生命, 6 回合内受到伤害 -30%'},
    'aegis': {'name': '神圣壁垒', 'type': 'passive', 'mods': {'df': 3, 'dmg_reduce': 10},
              'desc': '防御 +3, 受到伤害 -10%'},
    'zeal': {'name': '狂热', 'type': 'passive', 'mods': {'atk': 5, 'thorns': 60},
             'desc': '攻击 +5, 反弹 60% 攻击力的伤害'},
    'divine_pierce': {'name': '神圣穿刺', 'type': 'passive', 'mods': {'phys_pen': 4, 'magic_pen': 4, 'hit': 3},
                      'desc': '物理穿透 +4%, 法术穿透 +4%, 命中 +3%'},
    # ----- 大贤者 -----
    'apocalypse': {'name': '天启', 'type': 'active', 'cost': 18, 'kind': 'volley', 'mult': 3.0, 'bonus': 14, 'spell': True,
                   'desc': '对所有可见敌人造成 300% 法伤 +14 奥术伤害'},
    'void_bolt': {'name': '虚空之箭', 'type': 'active', 'cost': 13, 'kind': 'nearest', 'range': 8, 'mult': 5.0, 'bonus': 14,
                  'spell': True, 'desc': '对 8 格内最近敌人造成 500% 法伤 +14 奥术伤害'},
    'omniscience': {'name': '全知', 'type': 'passive', 'mods': {'spell_pct': 35, 'mp_regen': 3, 'max_mp': 30},
                    'desc': '法术伤害 +35%, 每回合回蓝 +3, 最大法力 +30'},
    'arcane_body': {'name': '奥术之躯', 'type': 'passive', 'mods': {'hp_pct': 20, 'mana_shield': 40},
                    'desc': '最大生命 +20%, 受伤的 40% 由法力承担'},
    'truth_pierce': {'name': '真理之眼', 'type': 'passive', 'mods': {'magic_pen': 8, 'elem_pen': 8},
                     'desc': '法术穿透 +8%, 元素穿透 +8%'},
    # ----- 元素之主 -----
    'cataclysm': {'name': '元素浩劫', 'type': 'active', 'cost': 16, 'kind': 'volley', 'mult': 2.6, 'dot': (2, 15),
                  'spell': True, 'element': 'fire', 'desc': '对所有可见敌人造成 260% 火元素法伤并灼烧 2 回合 (每回合 15 伤害)'},
    'absolute_zero': {'name': '绝对零度', 'type': 'active', 'cost': 15, 'kind': 'nova', 'radius': 2, 'mult': 1.7, 'stun': 2,
                      'spell': True, 'element': 'frost', 'desc': '冻结周围 2 格内敌人 2 回合并造成 170% 冰元素法伤'},
    'elemental_grace': {'name': '元素恩泽', 'type': 'passive', 'mods': {'spell_pct': 30, 'hp_pct': 25, 'dmg_reduce': 10},
                        'desc': '法术伤害 +30%, 最大生命 +25%, 受到伤害 -10%'},
    'storm_lord': {'name': '风暴之主', 'type': 'passive', 'mods': {'magic': 8, 'mp_regen': 3, 'spell_pct': 20},
                   'desc': '法伤 +8, 每回合回蓝 +3, 法术伤害 +20%'},
    'element_dominion': {'name': '元素统御', 'type': 'passive', 'mods': {'elem_pen': 8, 'refract_resist': 10},
                         'desc': '元素穿透 +8%, 折射抵抗 +10%'},
    # ----- 箭神 -----
    'rain_of_arrows': {'name': '万箭齐发', 'type': 'active', 'cost': 18, 'kind': 'volley', 'mult': 2.2,
                       'desc': '对所有可见敌人造成 220% 攻击物理伤害'},
    'deadeye': {'name': '死神之眼', 'type': 'active', 'cost': 12, 'kind': 'nearest', 'range': 10, 'mult': 5.0,
                'desc': '对 10 格内最近敌人造成 500% 攻击物理伤害'},
    'god_eye': {'name': '神之眼', 'type': 'passive', 'mods': {'crit': 20, 'crit_mult': 38},
                'desc': '暴击率 +20%, 暴击伤害 +38%'},
    'wind_walker': {'name': '风行者', 'type': 'passive', 'mods': {'dodge': 25, 'atk': 7},
                    'desc': '闪避率 +25%, 攻击 +7'},
    'god_aim': {'name': '神射', 'type': 'passive', 'mods': {'hit': 8, 'refract_resist': 15},
                'desc': '命中 +8%, 折射抵抗 +15%'},
    # ----- 影舞者 -----
    'thousand_cuts': {'name': '千影', 'type': 'active', 'cost': 16, 'kind': 'nova', 'radius': 2, 'mult': 2.5, 'dot': (3, 15),
                      'desc': '对周围 2 格内所有敌人造成 250% 攻击物理伤害, 并中毒 3 回合 (每回合 15 伤害)'},
    'assassinate': {'name': '终结', 'type': 'active', 'cost': 12, 'kind': 'nearest', 'range': 3, 'mult': 4.8, 'drain': 30,
                    'desc': '对 3 格内最近敌人造成 480% 攻击物理伤害, 并回复伤害的 30% 生命'},
    'phantom': {'name': '幻影', 'type': 'passive', 'mods': {'dodge': 30, 'crit': 12},
                'desc': '闪避率 +30%, 暴击率 +12%'},
    'night_lord': {'name': '暗夜之主', 'type': 'passive', 'mods': {'atk': 7, 'crit_mult': 28, 'lifesteal_kill': 25},
                   'desc': '攻击 +7, 暴击伤害 +28%, 击杀回复 25% 最大生命'},
    'death_mark': {'name': '死亡印记', 'type': 'active', 'cost': 10, 'kind': 'nearest', 'range': 3, 'mult': 1.6,
                   'debuff': ('dodge', 15, 3),
                   'desc': '对 3 格内最近敌人造成 160% 攻击物理伤害, 并降低其闪避 15% (3 回合)'},
    # ================= 二级转职: 职业特色技能 =================
    # ----- 狂战士: 血祭 (消耗生命百分比, 伤害与消耗的生命相关) -----
    'blood_bath': {'name': '浴血斩', 'type': 'active', 'cost': 8, 'kind': 'nearest', 'range': 2,
                   'mult': 2.2, 'hp_cost': 10, 'hp_scale': 3.0, 'drain': 15,
                   'desc': '消耗 10% 最大生命, 对 2 格内最近敌人造成 220% 攻击 + 消耗生命×300% 的物理伤害 (吸血 15%)'},
    'blood_pact': {'name': '血之契约', 'type': 'active', 'cost': 6, 'kind': 'buff', 'hp_cost': 15,
                   'buffs': [('atk_pct', 45, 3), ('crit', 10, 3)],
                   'desc': '消耗 15% 最大生命, 4 回合内攻击 +45%, 暴击率 +10%'},
    # ----- 圣骑士 (盾战士): 伤害与防御相关 -----
    'shield_charge': {'name': '盾冲', 'type': 'active', 'cost': 7, 'kind': 'nearest', 'range': 2,
                      'mult': 1.2, 'def_scale': 3.5, 'stun': 1,
                      'desc': '对 2 格内最近敌人造成 120% 攻击 + 350% 防御伤害, 并眩晕 1 回合'},
    'bulwark': {'name': '铁壁壁垒', 'type': 'passive', 'mods': {'df_pct': 30, 'thorns': 40},
                'desc': '防御 +30%, 荆棘反弹 +40%'},
    # ----- 大法师 (奥术师): 技能上限 / 照明术 / 净化术 -----
    'arcane_expansion': {'name': '奥术扩容', 'type': 'passive', 'mods': {'skill_slots': 1},
                         'desc': '技能栏上限 +1 (可同时装备更多技能)'},
    'light': {'name': '照明术', 'type': 'active', 'cost': 5, 'kind': 'light',
              'desc': '照亮整层地牢 (揭开全图), 并标记本层商人'},
    'purify': {'name': '净化术', 'type': 'active', 'cost': 8, 'kind': 'purify',
               'desc': '解除自身减益与持续伤害, 驱散怪物的增益, 并净化场上全部环境地形 (酸液)'},
    # ----- 元素使: 召唤元素体 / 元素化 / 元素合体 -----
    'summon_elemental': {'name': '召唤元素体', 'type': 'active', 'cost': 12, 'kind': 'summon',
                         'element': 'fire', 'summon_turns': 4, 'summon_pct': 40,
                         'desc': '召唤火元素体 (持续 4 回合): 每回合自动攻击最近的敌人, 造成 40% 法伤的火元素伤害'},
    'elementalize': {'name': '元素化', 'type': 'active', 'cost': 14, 'kind': 'buff',
                     'buffs': [('phys_immune', 1, 2)],
                     'desc': '元素化 3 回合: 免疫一切物理伤害'},
    'elemental_fusion': {'name': '元素合体', 'type': 'active', 'cost': 16, 'kind': 'buff',
                         'buffs': [('spell_pct', 50, 3), ('elem_pen', 20, 3), ('dmg_reduce', 20, 3)],
                         'consume_elements': True,
                         'desc': '与元素体合体 3 回合: 法术伤害 +50%, 元素穿透 +20%, 受到伤害 -20% (每吸收 1 个元素体延长 2 回合)'},
    # ----- 神射手: 疾风 (概率闪避敌方远程技能) -----
    'gale': {'name': '疾风', 'type': 'passive', 'mods': {'skill_dodge': 25},
             'desc': '有 25% 概率闪避敌方的远程/技能攻击 (可升级提高概率)'},
    # ----- 刺客: 潜行 / 暗影伏击 -----
    'stealth': {'name': '潜行', 'type': 'active', 'cost': 8, 'kind': 'stealth', 'stealth_turns': 3,
                'desc': '进入潜行 3 回合: 怪物无法发现你; 潜行中首次攻击伤害 +100% 并必定暴露'},
    'shadow_ambush': {'name': '暗影伏击', 'type': 'active', 'cost': 8, 'kind': 'nearest', 'range': 3,
                      'mult': 2.0, 'bonus': 4, 'stealth_mult': 1.8,
                      'desc': '对 3 格内最近敌人造成 200% 攻击 +4 物理伤害; 潜行中使用伤害额外 ×1.8 并眩晕 1 回合'},
    # ================= 三级转职 (三转自动获得): 满层职业技能与特色技能 =================
    # ----- 战神 / 神罚骑士: 满层职业技能「复活」 + 特色技能 -----
    'wargod_revive': {'name': '战神不灭', 'type': 'passive', 'cat': 'capstone', 'capstone': 'revive',
                      'charge_max': 16, 'charge_per_kill': 1, 'revive_cd': 110, 'revive_cd_reduce': 10,
                      'desc': '每次击杀获得充能; 充能满时随机获得属性点; 充能满足时可在致命伤害后复活 '
                              '(冷却很长, Lv.1 为 110 回合); 升级降低复活冷却并提高每次击杀的充能'},
    'blood_tide': {'name': '血潮', 'type': 'active', 'cost': 10, 'kind': 'nova', 'radius': 2, 'mult': 1.7,
                   'hp_cost': 12, 'hp_scale': 2.0,
                   'desc': '消耗 12% 最大生命, 对周围 2 格内所有敌人造成 170% 攻击 + 消耗生命×200% 的物理伤害'},
    'judicator_revive': {'name': '圣光重生', 'type': 'passive', 'cat': 'capstone', 'capstone': 'revive',
                         'charge_max': 16, 'charge_per_kill': 1, 'revive_cd': 110, 'revive_cd_reduce': 10,
                         'desc': '每次击杀获得充能; 充能满时随机获得属性点; 充能满足时可在致命伤害后复活 '
                                 '(冷却很长, Lv.1 为 110 回合); 升级降低复活冷却并提高每次击杀的充能'},
    'holy_retribution': {'name': '神圣惩戒', 'type': 'active', 'cost': 9, 'kind': 'nearest', 'range': 2,
                         'mult': 1.0, 'def_scale': 4.5,
                         'desc': '对 2 格内最近敌人造成 100% 攻击 + 450% 防御伤害'},
    # ----- 大贤者 / 元素之主: 满层职业技能「技能融合」 + 元素军团 -----
    'skill_fusion': {'name': '技能融合', 'type': 'passive', 'cat': 'capstone', 'capstone': 'fusion',
                     'desc': '每次升级 (商店) 后可融合 1 对技能: 选 1 个职业技能 + 1 个非职业技能融合成更强的融合技能; '
                             '融合技能等级上限 = 10 + 技能融合等级; 每个技能只能融合一次; 按 k 进行融合'},
    'elemental_army': {'name': '元素军团', 'type': 'active', 'cost': 16, 'kind': 'summon',
                       'element': 'fire', 'summon_turns': 4, 'summon_pct': 45, 'summon_count': 2,
                       'desc': '召唤 2 个火元素体 (持续 4 回合): 每回合各自攻击最近的敌人, 造成 45% 法伤的火元素伤害'},
    # ----- 箭神 / 影舞者: 满层职业技能「猎杀」 + 暗影披风 -----
    'hunt': {'name': '猎杀', 'type': 'active', 'cat': 'capstone', 'capstone': 'hunt', 'cost': 0,
             'kind': 'empower', 'charge_max': 8, 'charge_per_event': 1,
             'empower_pct': 60,
             'desc': '每次暴击或击杀累计充能, 充能满获得 1 点狂猎神力 (上限随技能等级提升, 最高 100); '
                     '每点神力提高命中/闪避/暴伤/护甲穿透/真伤加成/技能闪避; '
                     '主动使用消耗 1 点神力, 对下一击强力增幅'},
    'shadow_cloak': {'name': '暗影披风', 'type': 'active', 'cost': 10, 'kind': 'stealth', 'stealth_turns': 4,
                     'buffs': [('crit', 12, 4)],
                     'desc': '进入潜行 4 回合并提高暴击率 12%: 怪物无法发现你; 潜行中首次攻击伤害 +100% 并必定暴露'},
}

DMG_LABELS = {'physical': '物理', 'magic': '法术', 'true': '真实'}
ELEMENT_LABELS = {'fire': '火', 'frost': '冰', 'lightning': '雷'}

MOD_LABELS = {
    'atk': '攻击', 'atk_pct': '攻击', 'df': '防御', 'df_pct': '防御', 'hp_pct': '最大生命',
    'max_mp': '最大法力', 'mp_pct': '最大法力', 'mp_regen': '回蓝', 'crit': '暴击率',
    'crit_mult': '暴击伤害', 'dodge': '闪避率', 'dmg_reduce': '受伤减免', 'spell_pct': '法术伤害',
    'lifesteal_kill': '击杀回复', 'lifesteal_hit': '攻击吸血', 'mana_shield': '魔力护盾',
    'hp_regen': '生命回复', 'thorns': '荆棘反弹', 'execute': '处决增伤',
    'stun_chance': '眩晕概率', 'skill_range': '技能射程', 'fov_pct': '视野范围',
    'see_monster_hp': '怪物血条', 'mp_on_kill': '击杀回蓝', 'spell_crit': '法术暴击',
    'burn_chance': '灼烧概率', 'hp_regen_pct': '生命回复', 'combo_chance': '连击概率',
    'mp_on_kill_pct': '击杀回蓝', 'revive_once': '复活次数',
    # 属性系统
    'strength': '力量', 'dexterity': '敏捷', 'intellect': '智力', 'hp': '生命', 'magic': '法伤',
    'skill_crit': '技能暴击',
    # 命中与抗性对抗
    'hit': '命中', 'phys_pen': '物理穿透', 'magic_pen': '法术穿透', 'elem_pen': '元素穿透',
    'refract_resist': '折射抵抗', 'reflect_resist': '反射抵抗',
    # 职业特色: 技能栏上限 / 护甲穿透 / 技能闪避 / 真伤加成 / 物理免疫 / 潜行
    'skill_slots': '技能上限', 'armor_pen': '护甲穿透', 'skill_dodge': '技能闪避',
    'true_dmg_pct': '真实伤害', 'phys_immune': '物理免疫', 'stealth': '潜行',
    # 神器 (artifact): 全抗性 / 神力增幅
    'all_res': '全抗性', 'divine_amp': '神力增幅',
}
PCT_MODS = {'atk_pct', 'hp_pct', 'crit', 'crit_mult', 'dodge', 'dmg_reduce', 'spell_pct',
            'lifesteal_kill', 'lifesteal_hit', 'mana_shield', 'thorns', 'execute',
            'df_pct', 'mp_pct', 'stun_chance', 'fov_pct', 'spell_crit', 'burn_chance',
            'hp_regen_pct', 'combo_chance', 'mp_on_kill_pct', 'skill_crit',
            'hit', 'phys_pen', 'magic_pen', 'elem_pen', 'refract_resist', 'reflect_resist',
            'armor_pen', 'skill_dodge', 'true_dmg_pct', 'all_res', 'divine_amp'}
# 开关型状态 (值不随等级缩放, 只延长持续回合): 物理免疫 / 潜行
BOOL_BUFF_KEYS = {'phys_immune', 'stealth'}
# 小数型修正 (装备回蓝/回血等下调到 0.2 倍后以小数累积)
FLOAT_MODS = {'hp_regen', 'mp_regen', 'hp_regen_pct', 'mp_on_kill_pct', 'lifesteal_hit', 'lifesteal_kill'}


def new_mods():
    """玩家属性修正的初始值 (全部为 0)。"""
    return {
        'hp_pct': 0, 'atk': 0, 'atk_pct': 0, 'df': 0, 'df_pct': 0, 'max_mp': 0, 'mp_pct': 0,
        'mp_regen': 0, 'crit': 0, 'crit_mult': 0, 'dodge': 0, 'dmg_reduce': 0, 'spell_pct': 0,
        'lifesteal_kill': 0, 'lifesteal_hit': 0, 'mana_shield': 0, 'hp_regen': 0,
        'thorns': 0, 'execute': 0, 'stun_chance': 0, 'skill_range': 0, 'fov_pct': 0,
        'see_monster_hp': 0, 'mp_on_kill': 0, 'spell_crit': 0, 'burn_chance': 0,
        'hp_regen_pct': 0, 'combo_chance': 0, 'mp_on_kill_pct': 0, 'revive_once': 0,
        'strength': 0, 'dexterity': 0, 'intellect': 0, 'hp': 0, 'magic': 0, 'skill_crit': 0,
        'hit': 0, 'phys_pen': 0, 'magic_pen': 0, 'elem_pen': 0, 'refract_resist': 0,
        'reflect_resist': 0, 'skill_slots': 0, 'armor_pen': 0, 'skill_dodge': 0,
        'true_dmg_pct': 0, 'all_res': 0, 'divine_amp': 0,
    }


def fmt_num(value):
    """数值显示: 整数原样, 小数去掉多余的 0 (例如 0.6 / 1.25)。"""
    if isinstance(value, float) and abs(value - round(value)) > 1e-9:
        return ('%.2f' % value).rstrip('0').rstrip('.')
    return str(int(round(value)))


def describe_mods(mods):
    parts = []
    for k, v in mods.items():
        label = MOD_LABELS.get(k, k)
        parts.append(f'{label} +{fmt_num(v)}%' if k in PCT_MODS else f'{label} +{fmt_num(v)}')
    return ', '.join(parts)


# ---------------- 技能分类 ----------------
# class   专属技能: 转职获得, 限定职业, 最高 10 级
# generic 通用技能: 无限制, 最高 10 级 (商店出售)
# hidden  隐藏技能: 限定职业, 10 级后解锁, 最高 10 级 (商店极小概率出现)
# race    种族技能: 怪物掉落, 最高 10 级

for _sk in SKILLS.values():
    _sk.setdefault('cat', 'class')
    if _sk['type'] == 'active':
        _sk.setdefault('dmg_type', 'magic' if _sk.get('spell') else 'physical')

# ---------------- 主动技能冷却 ----------------
# 低级技能 (通用 / 基础职业) cd 1 回合, 满级后 0 回合;
# 高级技能 (二阶职业) cd 2 回合, 满级 1 回合; 终级技能 (三转满阶 / 满层职业技能) cd 3 回合, 满级 2 回合
SKILL_CD_BASE = {'low': 1, 'high': 2, 'ultimate': 3}

GENERIC_SKILLS = {
    'g_sharp': {'name': '武器精通', 'type': 'passive', 'cat': 'generic', 'mods': {'atk': 3},
                'desc': '攻击 +3'},
    'g_tough': {'name': '强身健体', 'type': 'passive', 'cat': 'generic', 'mods': {'hp_pct': 8, 'df': 1},
                'desc': '最大生命 +8%, 防御 +1'},
    'g_arcana': {'name': '魔力亲和', 'type': 'passive', 'cat': 'generic', 'mods': {'max_mp': 10},
                 'desc': '最大法力 +10'},
    'g_agile': {'name': '身法', 'type': 'passive', 'cat': 'generic', 'mods': {'dodge': 5, 'crit': 3},
                'desc': '闪避率 +5%, 暴击率 +3%'},
    'g_first_aid': {'name': '急救术', 'type': 'active', 'cat': 'generic', 'cost': 6, 'kind': 'heal', 'heal_pct': 20,
                    'desc': '回复 20% 最大生命'},
    'g_armor_break': {'name': '破甲击', 'type': 'active', 'cat': 'generic', 'cost': 8, 'kind': 'strike', 'mult': 1.3,
                      'bonus': 3, 'desc': '对相邻敌人造成 130% 攻击 +3 物理伤害'},
    'g_skill_crit': {'name': '战斗技艺', 'type': 'passive', 'cat': 'generic', 'mods': {'skill_crit': 5},
                     'desc': '技能暴击率 +5% (学习后技能才可能暴击)'},
    'g_true_strike': {'name': '破魔一击', 'type': 'active', 'cat': 'generic', 'cost': 7, 'kind': 'nearest', 'range': 2,
                      'mult': 1.5, 'bonus': 4, 'dmg_type': 'true',
                      'desc': '对 2 格内最近敌人造成 150% 攻击 +4 真实伤害 (无视防御与抗性)'},
    'g_flame_bolt': {'name': '烈焰弹', 'type': 'active', 'cat': 'generic', 'cost': 7, 'kind': 'nearest', 'range': 4,
                     'mult': 1.6, 'spell': True, 'dmg_type': 'magic', 'element': 'fire',
                     'desc': '对 4 格内最近敌人造成 160% 法伤 (火元素)'},
    'g_bulwark': {'name': '铁壁防御', 'type': 'passive', 'cat': 'generic', 'mods': {'df': 2, 'dmg_reduce': 5},
                  'desc': '防御 +2, 受到伤害 -5%'},
    'g_precise': {'name': '专注瞄准', 'type': 'passive', 'cat': 'generic', 'mods': {'hit': 4},
                  'desc': '命中 +4% (抵消怪物的闪避)'},
    'g_sunder': {'name': '破防', 'type': 'passive', 'cat': 'generic', 'mods': {'phys_pen': 3, 'magic_pen': 3},
                 'desc': '物理穿透 +3%, 法术穿透 +3%'},
    'g_refract_ward': {'name': '折光', 'type': 'passive', 'cat': 'generic', 'mods': {'refract_resist': 8},
                       'desc': '折射抵抗 +8% (削弱怪物的物理/魔法折射)'},
}

HIDDEN_SKILLS = {
    'h_blood_rage': {'name': '血之狂怒', 'type': 'passive', 'cat': 'hidden', 'cls': 'berserker',
                     'mods': {'atk_pct': 10, 'lifesteal_hit': 3}, 'desc': '攻击 +10%, 攻击吸血 +3%'},
    'h_judgment_aura': {'name': '审判光环', 'type': 'passive', 'cat': 'hidden', 'cls': 'paladin',
                        'mods': {'dmg_reduce': 8, 'thorns': 25}, 'desc': '受到伤害 -8%, 荆棘反弹 +25%'},
    'h_arcane_echo': {'name': '奥术回响', 'type': 'passive', 'cat': 'hidden', 'cls': 'archmage',
                      'mods': {'spell_pct': 12, 'mp_regen': 1}, 'desc': '法术伤害 +12%, 每回合回蓝 +1'},
    'h_elemental_fury': {'name': '元素沸腾', 'type': 'passive', 'cat': 'hidden', 'cls': 'elementalist',
                         'mods': {'spell_pct': 10, 'magic': 3}, 'desc': '法术伤害 +10%, 法伤 +3'},
    'h_deadeye_focus': {'name': '死眼专注', 'type': 'passive', 'cat': 'hidden', 'cls': 'marksman',
                        'mods': {'crit': 6, 'crit_mult': 12}, 'desc': '暴击率 +6%, 暴击伤害 +12%'},
    'h_shadow_form': {'name': '暗影形态', 'type': 'passive', 'cat': 'hidden', 'cls': 'assassin',
                      'mods': {'dodge': 6, 'lifesteal_hit': 4}, 'desc': '闪避率 +6%, 攻击吸血 +4%'},
    'h_skill_mastery': {'name': '技艺宗师', 'type': 'passive', 'cat': 'hidden', 'cls': 'wargod',
                        'mods': {'skill_crit': 6, 'atk_pct': 8}, 'desc': '技能暴击率 +6%, 攻击 +8%'},
    'h_arcane_focus': {'name': '奥术专注', 'type': 'passive', 'cat': 'hidden', 'cls': 'sage',
                       'mods': {'skill_crit': 6, 'spell_pct': 10}, 'desc': '技能暴击率 +6%, 法术伤害 +10%'},
    'h_true_shot': {'name': '破魔箭', 'type': 'active', 'cat': 'hidden', 'cls': 'arrow_god', 'cost': 10,
                    'kind': 'nearest', 'range': 8, 'mult': 2.2, 'bonus': 10, 'dmg_type': 'true',
                    'desc': '对 8 格内最近敌人造成 220% 攻击 +10 真实伤害 (无视防御与抗性)'},
    'h_shadow_blade': {'name': '暗影之刃', 'type': 'active', 'cat': 'hidden', 'cls': 'shadow_dancer', 'cost': 9,
                       'kind': 'nearest', 'range': 3, 'mult': 2.0, 'bonus': 8, 'dmg_type': 'true',
                       'desc': '对 3 格内最近敌人造成 200% 攻击 +8 真实伤害 (无视防御与抗性)'},
    'h_void_echo': {'name': '虚空回响', 'type': 'active', 'cat': 'hidden', 'cls': 'element_lord', 'cost': 12,
                    'kind': 'volley', 'mult': 1.4, 'bonus': 6, 'spell': True, 'dmg_type': 'true',
                    'desc': '对所有可见敌人造成 140% 法伤 +6 真实伤害 (无视魔免与折射)'},
    'h_starlight': {'name': '星辉', 'type': 'passive', 'cat': 'hidden', 'cls': 'judicator',
                    'mods': {'skill_crit': 5, 'dmg_reduce': 6}, 'desc': '技能暴击率 +5%, 受到伤害 -6%'},
    # 隐藏技能: 针对怪物抗性的对策技能 (数值保持温和)
    'h_breach': {'name': '破军之势', 'type': 'passive', 'cat': 'hidden', 'cls': 'berserker',
                 'mods': {'phys_pen': 6, 'hit': 4}, 'desc': '物理穿透 +6%, 命中 +4%'},
    'h_ward_breaker': {'name': '破邪', 'type': 'passive', 'cat': 'hidden', 'cls': 'paladin',
                       'mods': {'magic_pen': 6, 'reflect_resist': 15}, 'desc': '法术穿透 +6%, 反射抵抗 +15%'},
    'h_mana_shatter': {'name': '碎法', 'type': 'passive', 'cat': 'hidden', 'cls': 'archmage',
                       'mods': {'magic_pen': 6, 'reflect_resist': 15}, 'desc': '法术穿透 +6%, 反射抵抗 +15%'},
    'h_element_break': {'name': '元素崩解', 'type': 'passive', 'cat': 'hidden', 'cls': 'elementalist',
                        'mods': {'elem_pen': 8, 'refract_resist': 10}, 'desc': '元素穿透 +8%, 折射抵抗 +10%'},
    'h_eagle_pierce': {'name': '穿云', 'type': 'passive', 'cat': 'hidden', 'cls': 'marksman',
                       'mods': {'hit': 5, 'phys_pen': 5, 'refract_resist': 10},
                       'desc': '命中 +5%, 物理穿透 +5%, 折射抵抗 +10%'},
    'h_shadow_sunder': {'name': '影袭', 'type': 'passive', 'cat': 'hidden', 'cls': 'assassin',
                        'mods': {'phys_pen': 5, 'hit': 4}, 'desc': '物理穿透 +5%, 命中 +4%'},
}

RACE_SKILLS = {
    'race_rat': {'name': '鼠群本能', 'type': 'passive', 'cat': 'race', 'mods': {'dodge': 5},
                 'desc': '闪避率 +5%'},
    'race_bat': {'name': '黑暗视觉', 'type': 'passive', 'cat': 'race', 'mods': {'crit': 3},
                 'desc': '暴击率 +3%'},
    'race_goblin': {'name': '哥布林狡诈', 'type': 'passive', 'cat': 'race', 'mods': {'dodge': 4, 'crit': 3},
                    'desc': '闪避率 +4%, 暴击率 +3%'},
    'race_spider': {'name': '蜘蛛毒液', 'type': 'passive', 'cat': 'race', 'mods': {'lifesteal_hit': 4},
                    'desc': '攻击吸血 +4%'},
    'race_skeleton': {'name': '亡灵意志', 'type': 'passive', 'cat': 'race', 'mods': {'lifesteal_kill': 6},
                      'desc': '击杀回复 6% 最大生命'},
    'race_orc': {'name': '兽人战吼', 'type': 'passive', 'cat': 'race', 'mods': {'strength': 2},
                 'desc': '力量 +2'},
    'race_gargoyle': {'name': '岩石皮肤', 'type': 'passive', 'cat': 'race', 'mods': {'df': 3},
                      'desc': '防御 +3'},
    'race_shadow': {'name': '暗影亲和', 'type': 'passive', 'cat': 'race', 'mods': {'spell_pct': 8},
                    'desc': '法术伤害 +8%'},
    'race_troll': {'name': '巨魔再生', 'type': 'passive', 'cat': 'race', 'mods': {'hp_regen': 1},
                   'desc': '每回合回复 1 点生命'},
    'race_demon': {'name': '恶魔之力', 'type': 'passive', 'cat': 'race', 'mods': {'atk_pct': 5},
                   'desc': '攻击 +5%'},
}

SKILLS.update(GENERIC_SKILLS)
SKILLS.update(HIDDEN_SKILLS)
SKILLS.update(RACE_SKILLS)

for _sk in SKILLS.values():
    if _sk['type'] == 'active':
        _sk.setdefault('dmg_type', 'magic' if _sk.get('spell') else 'physical')

# ---------------- 职业本命被动 (cat='heart') ----------------
# 5 级转职后自动获得 (按职业系别: 战士/游侠/法师), 每 5 级自动 +1 级, 不占技能栏
# 视野加成改为转职统一赠送 (战士/游侠 +50%, 法师 +100%, 见 data/attributes.PROMOTION_FOV_PCT)
# extra 为不随等级缩放的特性说明; 数值部分由 mods 按当前等级自动换算
HEART_SKILLS = {
    'heart_warrior': {
        'name': '不屈之心', 'type': 'passive', 'cat': 'heart',
        'mods': {'atk_pct': 10, 'df_pct': 10, 'hp_pct': 10, 'dodge': 10, 'crit_mult': 7,
                 'stun_chance': 5},
        'extra': '造成伤害时可使怪物眩晕 1 回合',
        'desc': '攻击、防御、血量、闪避 +10%, 暴击伤害 +7%, 5% 概率造成伤害时眩晕怪物 1 回合'},
    'heart_ranger': {
        'name': '狂猎之心', 'type': 'passive', 'cat': 'heart',
        'mods': {'skill_range': 1, 'atk_pct': 10, 'dodge': 10, 'crit': 7, 'see_monster_hp': 1},
        'extra': '可以看到怪物血条',
        'desc': '技能射程 +1, 攻击、闪避 +10%, 暴击 +7%, 可以看到怪物血条'},
    'heart_mage': {
        'name': '求知之心', 'type': 'passive', 'cat': 'heart',
        'mods': {'skill_range': 1, 'spell_pct': 10, 'spell_crit': 7, 'mp_pct': 10, 'mp_on_kill': 1},
        'extra': '',
        'desc': '技能射程 +1, 法术伤害、蓝量 +10%, 法术暴击 +7%, 击杀怪物恢复法力'},
}

HEART_BY_LINEAGE = {'warrior': 'heart_warrior', 'ranger': 'heart_ranger', 'mage': 'heart_mage'}

SKILLS.update(HEART_SKILLS)
for _sk in HEART_SKILLS.values():
    _sk.setdefault('cat', 'heart')

# ---------------- 技能关键等级质变 (Lv3 / Lv6 / Lv9 的个性化质变) ----------------
# 未列出的技能使用通用质变规则 (见 systems/skills.py):
#   伤害类 Lv3 范围/伤害提升, Lv6 破甲+吸血, Lv9 眩晕+技能暴击;
#   增益类延长持续, 治疗类提高治疗量, 召唤/潜行延长持续或强化, 被动类获得命中/穿透/减伤新词条。
# 每次质变同时提高该技能的 1 级法力消耗 (+2)。
SKILL_EVOLUTIONS = {
    # 血祭技能: 质变提高伤害系数 / 吸血, 后期降低生命消耗
    'blood_bath': {3: {'hp_scale': 0.8, 'drain': 5, 'note': '伤害系数 +80%, 吸血 +5%'},
                   6: {'hp_scale': 1.0, 'note': '伤害系数 +100%'},
                   9: {'hp_cost': -2, 'hp_scale': 0.6, 'note': '生命消耗 -2%, 伤害系数 +60%'}},
    'blood_pact': {3: {'turns': 2, 'note': '增益持续 +2 回合'},
                   6: {'buffs_add': [('crit_mult', 15, 3)], 'note': '新词条: 暴击伤害 +15%'},
                   9: {'turns': 2, 'note': '增益持续 +2 回合'}},
    'blood_tide': {3: {'radius': 1, 'note': '半径 +1'},
                   6: {'hp_scale': 0.8, 'note': '伤害系数 +80%'},
                   9: {'hp_cost': -3, 'note': '生命消耗 -3%'}},
    'shield_charge': {3: {'range': 1, 'note': '射程 +1'},
                      6: {'def_scale': 1.0, 'note': '防御加成 +100%'},
                      9: {'stun': 1, 'note': '眩晕 +1 回合'}},
    'holy_retribution': {3: {'def_scale': 1.0, 'note': '防御加成 +100%'},
                         6: {'def_scale': 1.5, 'note': '防御加成 +150%'},
                         9: {'range': 1, 'note': '射程 +1'}},
    # 奥术师: 照明 / 净化
    'light': {3: {'note': '照明术揭示全图并标记本层全部怪物'}, 6: {'note': '照明术同时标记全部物品'},
              9: {'mp_refund': 20, 'note': '施放后回复 20 点法力'}},
    'purify': {3: {'heal_pct': 10, 'note': '净化后回复 10% 生命'},
               6: {'mp_refund': 15, 'note': '施放后回复 15 点法力'},
               9: {'heal_pct': 15, 'note': '净化后额外回复 15% 生命'}},
    # 元素使: 元素体 / 元素化 / 元素合体
    'summon_elemental': {3: {'summon_turns': 2, 'note': '元素体持续 +2 回合'},
                         6: {'summon_pct': 10, 'note': '元素体伤害 +10%'},
                         9: {'summon_count': 1, 'note': '额外召唤 1 个元素体'}},
    'elementalize': {3: {'turns': 1, 'note': '元素化持续 +1 回合'},
                     6: {'turns': 1, 'mp_refund': 6, 'note': '元素化持续 +1 回合, 并回复 6 法力'},
                     9: {'turns': 1, 'note': '元素化持续 +1 回合'}},
    'elemental_fusion': {3: {'turns': 2, 'note': '合体持续 +2 回合'},
                         6: {'buffs_add': [('elem_pen', 10, 3)], 'note': '元素穿透额外 +10%'},
                         9: {'turns': 2, 'note': '合体持续 +2 回合'}},
    'elemental_army': {3: {'summon_turns': 2, 'note': '元素体持续 +2 回合'},
                       6: {'summon_pct': 10, 'note': '元素体伤害 +10%'},
                       9: {'summon_count': 1, 'note': '额外召唤 1 个元素体'}},
    # 潜行 / 暗影
    'stealth': {3: {'stealth_turns': 1, 'note': '潜行持续 +1 回合'},
                6: {'stealth_bonus': 50, 'note': '潜行增伤 +50%'},
                9: {'stealth_turns': 1, 'note': '潜行持续 +1 回合'}},
    'shadow_cloak': {3: {'stealth_turns': 1, 'note': '潜行持续 +1 回合'},
                     6: {'stealth_bonus': 50, 'note': '潜行增伤 +50%'},
                     9: {'stealth_turns': 1, 'buffs_add': [('crit', 8, 4)], 'note': '潜行持续 +1 回合, 暴击 +8%'}},
    'shadow_ambush': {3: {'range': 1, 'note': '射程 +1'},
                      6: {'stealth_mult': 0.4, 'mult': 0.3, 'note': '潜行倍率 +0.4, 伤害 +30%'},
                      9: {'stealth_mult': 0.4, 'note': '潜行倍率 +0.4'}},
    # 猎杀: 主动消耗神力增幅下一击
    'hunt': {3: {'empower_pct': 15, 'note': '神力增幅 +15%'},
             6: {'empower_pct': 15, 'note': '神力增幅 +15%'},
             9: {'empower_pct': 20, 'note': '神力增幅 +20%'}},
}
for _sid, _evolve in SKILL_EVOLUTIONS.items():
    if _sid in SKILLS:
        SKILLS[_sid]['evolve'] = _evolve

# ---------------- 技能融合 (法师满层职业技能「技能融合」) ----------------
# 融合技能 id: fused_<职业(或隐藏)技能>__<非职业技能>, 运行时注册进 SKILLS。
# 规则: 一个职业技能 + 一个非职业技能 → 更强的融合技能; 每个技能只能融合一次;
#      融合技能不能再融合; 「技能融合」本身不能融合。
FUSED_SEP = '__'
FUSED_PREFIX = 'fused_'
FUSED_ACTIVE_SCALE = 1.3      # 两个主动技能融合: 主技能倍率 ×1.3 + 副技能倍率 ×0.45
FUSED_SECONDARY_SCALE = 0.45
FUSED_PASSIVE_SCALE = 1.5     # 两个被动技能融合: 数值 ×1.5
FUSED_MIXED_SCALE = 1.35      # 主动 + 被动: 主动倍率 ×1.35, 被动转化为施放后的增益
FUSED_MIXED_BUFF_TURNS = 4


def is_fused_skill(sid):
    """是否为融合技能 id。"""
    return isinstance(sid, str) and sid.startswith(FUSED_PREFIX)


def fused_skill_id(a, b):
    return f'{FUSED_PREFIX}{a}{FUSED_SEP}{b}'


def fused_parent_ids(sid):
    """融合技能的原技能 id (不是融合技能时返回 None)。"""
    if not is_fused_skill(sid) or FUSED_SEP not in sid:
        return None
    body = sid[len(FUSED_PREFIX):]
    a, b = body.split(FUSED_SEP, 1)
    if a in SKILLS and b in SKILLS:
        return a, b
    return None


def _scale_fused_mods(mods, factor):
    out = {}
    for k, v in mods.items():
        out[k] = round(v * factor, 2) if k in FLOAT_MODS else max(1, int(round(v * factor)))
    return out


def _fuse_active_active(sa, sb):
    if (sa.get('mult') or 0) >= (sb.get('mult') or 0):
        primary, secondary = sa, sb
    else:
        primary, secondary = sb, sa
    new = {k: v for k, v in primary.items() if k not in ('cat', 'cls', 'fused', 'parents')}
    pm, sm = primary.get('mult') or 0, secondary.get('mult') or 0
    if pm or sm:
        new['mult'] = round(pm * FUSED_ACTIVE_SCALE + sm * FUSED_SECONDARY_SCALE, 2)
    if primary.get('bonus') or secondary.get('bonus'):
        new['bonus'] = (primary.get('bonus') or 0) + (secondary.get('bonus') or 0)
    new['cost'] = max(primary.get('cost', 0), secondary.get('cost', 0))
    new['hits'] = max(primary.get('hits', 1), secondary.get('hits', 1))
    for key in ('range', 'radius', 'count', 'stun', 'drain', 'def_scale', 'heal_pct', 'heal'):
        vals = [v.get(key) for v in (primary, secondary) if v.get(key)]
        if vals:
            new[key] = max(vals)
    dots = [v['dot'] for v in (primary, secondary) if v.get('dot')]
    if dots:
        new['dot'] = max(dots, key=lambda d: d[1])
    if primary.get('debuff') or secondary.get('debuff'):
        new['debuff'] = primary.get('debuff') or secondary.get('debuff')
    elem = primary.get('element') or secondary.get('element')
    if elem:
        new['element'] = elem
    if 'true' in (primary.get('dmg_type'), secondary.get('dmg_type')):
        new['dmg_type'] = 'true'
    buffs = list(primary.get('buffs', ()))
    for b in secondary.get('buffs', ()):
        if b not in buffs:
            buffs.append(b)
    if buffs:
        new['buffs'] = buffs
    if primary.get('spell') or secondary.get('spell'):
        new['spell'] = True
    if 'hp_cost' in primary or 'hp_cost' in secondary:
        new['hp_cost'] = max(primary.get('hp_cost', 0), secondary.get('hp_cost', 0))
    if primary.get('hp_scale') or secondary.get('hp_scale'):
        new['hp_scale'] = max(primary.get('hp_scale', 0), secondary.get('hp_scale', 0))
    new['desc'] = f'{primary["desc"]}; 并附加【{secondary["name"]}】的效果'
    return new


def _fuse_passive_passive(sa, sb):
    mods = {}
    for base in (sa.get('mods', {}), sb.get('mods', {})):
        for k, v in base.items():
            mods[k] = mods.get(k, 0) + _scale_fused_mods({k: v}, FUSED_PASSIVE_SCALE)[k]
    return {'type': 'passive', 'mods': mods,
            'desc': f'{sa.get("desc", "")}; {sb.get("desc", "")} (融合加成 ×1.5)'}


def _fuse_active_passive(sa, sb):
    active, passive = (sa, sb) if sa['type'] == 'active' else (sb, sa)
    new = {k: v for k, v in active.items() if k not in ('cat', 'cls', 'fused', 'parents')}
    if new.get('mult'):
        new['mult'] = round(new['mult'] * FUSED_MIXED_SCALE, 2)
    if new.get('bonus'):
        new['bonus'] = int(round(new['bonus'] * 1.15))
    buffs = list(new.get('buffs', ()))
    for k, v in passive.get('mods', {}).items():
        buffs.append((k, v, FUSED_MIXED_BUFF_TURNS))
    new['buffs'] = buffs
    new['desc'] = (f'{active.get("desc", "")}; 施放后 {FUSED_MIXED_BUFF_TURNS + STATUS_TURN_BONUS} 回合内获得'
                   f'【{passive["name"]}】: {passive.get("desc", "")}')
    return new


def build_fused_skill(a, b):
    """把两个技能融合为一个更强的融合技能并注册进 SKILLS; 返回融合技能 id。"""
    sid = fused_skill_id(a, b)
    if sid in SKILLS:
        return sid
    sa, sb = SKILLS[a], SKILLS[b]
    if sa['type'] == 'passive' and sb['type'] == 'passive':
        merged = _fuse_passive_passive(sa, sb)
    elif sa['type'] == 'active' and sb['type'] == 'active':
        merged = _fuse_active_active(sa, sb)
    else:
        merged = _fuse_active_passive(sa, sb)
    merged['name'] = f'{sa["name"]}·{sb["name"]}'
    merged['cat'] = 'fused'
    merged['fused'] = True
    merged['parents'] = [a, b]
    if merged.get('type') == 'active':
        merged.setdefault('dmg_type', 'magic' if merged.get('spell') else 'physical')
    SKILLS[sid] = merged
    return sid


def ensure_fused_skill(sid):
    """确保融合技能定义存在 (读档后根据 id 重建); 返回技能定义或 None。"""
    if sid in SKILLS:
        return SKILLS[sid]
    parents = fused_parent_ids(sid)
    if not parents:
        return None
    return SKILLS[build_fused_skill(*parents)]
