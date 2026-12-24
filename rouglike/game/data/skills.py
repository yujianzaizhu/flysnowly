# -*- coding: utf-8 -*-
"""技能数据表与属性修正描述。

主动技能 kind:
    strike   对相邻敌人          nearest  对范围内最近敌人
    nova     对周围半径内敌人     volley   对所有可见敌人
    multi    对随机多个可见敌人   buff     自身增益         heal 回复生命

被动技能 mods 会累加到玩家属性修正 (Player.mods) 中。
"""

SKILLS = {
    # ----- 战士 -----
    'heavy_strike': {'name': '重击', 'type': 'active', 'cost': 6, 'kind': 'strike', 'mult': 2.2, 'bonus': 4,
                     'desc': '对相邻敌人造成 220% 攻击 +4 伤害'},
    'whirlwind': {'name': '旋风斩', 'type': 'active', 'cost': 10, 'kind': 'nova', 'radius': 1, 'mult': 1.3,
                  'desc': '对周围 8 格内所有敌人造成 130% 攻击伤害'},
    'battle_cry': {'name': '战吼', 'type': 'active', 'cost': 8, 'kind': 'buff', 'buffs': [('atk_pct', 50, 3)],
                   'desc': '3 回合内攻击 +50%'},
    'toughness': {'name': '坚韧', 'type': 'passive', 'mods': {'hp_pct': 25, 'df': 2},
                  'desc': '最大生命 +25%, 防御 +2'},
    'bloodthirst': {'name': '嗜血', 'type': 'passive', 'mods': {'lifesteal_kill': 20},
                    'desc': '每次击杀回复 20% 最大生命'},
    'iron_wall': {'name': '铁壁', 'type': 'passive', 'mods': {'dmg_reduce': 15, 'df': 1},
                  'desc': '受到伤害 -15%, 防御 +1'},
    # ----- 法师 -----
    'fireball': {'name': '火球术', 'type': 'active', 'cost': 10, 'kind': 'nearest', 'range': 5, 'mult': 2.5, 'bonus': 8,
                 'spell': True, 'desc': '对 5 格内最近敌人造成 250% 攻击 +8 法术伤害'},
    'frost_nova': {'name': '冰霜新星', 'type': 'active', 'cost': 14, 'kind': 'nova', 'radius': 2, 'mult': 1.2, 'stun': 1,
                   'spell': True, 'desc': '冻结周围 2 格内敌人 1 回合并造成 120% 法术伤害'},
    'arcane_missiles': {'name': '奥术飞弹', 'type': 'active', 'cost': 12, 'kind': 'nearest', 'range': 5, 'mult': 0.8,
                        'hits': 3, 'spell': True, 'desc': '对 5 格内最近敌人发射 3 发飞弹, 每发 80% 法术伤害'},
    'mana_surge': {'name': '法力涌动', 'type': 'passive', 'mods': {'max_mp': 15, 'mp_regen': 1},
                   'desc': '最大法力 +15, 每回合回蓝 +1'},
    'spell_power': {'name': '法术强化', 'type': 'passive', 'mods': {'spell_pct': 35},
                    'desc': '法术伤害 +35%'},
    'mana_shield': {'name': '魔力护盾', 'type': 'passive', 'mods': {'mana_shield': 40},
                    'desc': '受到伤害的 40% 由法力承担 (2 点法力抵消 1 点伤害)'},
    # ----- 游侠 -----
    'snipe': {'name': '精准射击', 'type': 'active', 'cost': 6, 'kind': 'nearest', 'range': 6, 'mult': 2.0,
              'desc': '对 6 格内最近敌人造成 200% 攻击伤害'},
    'volley': {'name': '箭雨', 'type': 'active', 'cost': 14, 'kind': 'volley', 'mult': 1.1,
               'desc': '对所有可见敌人造成 110% 攻击伤害'},
    'poison_blade': {'name': '毒刃', 'type': 'active', 'cost': 8, 'kind': 'strike', 'mult': 1.4, 'dot': (3, 6),
                     'desc': '对相邻敌人造成 140% 攻击伤害, 并使其中毒 3 回合 (每回合 6 伤害)'},
    'precision': {'name': '精准', 'type': 'passive', 'mods': {'crit': 20},
                  'desc': '暴击率 +20% (暴击造成 150% 伤害)'},
    'agility': {'name': '灵巧', 'type': 'passive', 'mods': {'dodge': 15, 'atk': 2},
                'desc': '闪避率 +15%, 攻击 +2'},
    'hunter_instinct': {'name': '猎手本能', 'type': 'passive', 'mods': {'atk': 3, 'crit_mult': 50},
                        'desc': '攻击 +3, 暴击伤害 +50%'},
    # ----- 狂战士 -----
    'frenzy': {'name': '狂暴', 'type': 'active', 'cost': 12, 'kind': 'buff', 'buffs': [('atk_pct', 80, 3)],
               'desc': '3 回合内攻击 +80%'},
    'blood_cleave': {'name': '嗜血斩', 'type': 'active', 'cost': 10, 'kind': 'strike', 'mult': 2.6, 'drain': 30,
                     'desc': '对相邻敌人造成 260% 攻击伤害, 并回复伤害的 30% 生命'},
    'executioner': {'name': '处决', 'type': 'passive', 'mods': {'execute': 60},
                    'desc': '对生命低于 30% 的敌人伤害 +60%'},
    'berserk_vitality': {'name': '狂战之躯', 'type': 'passive', 'mods': {'hp_pct': 15, 'atk': 4},
                         'desc': '最大生命 +15%, 攻击 +4'},
    # ----- 圣骑士 -----
    'holy_light': {'name': '圣光', 'type': 'active', 'cost': 12, 'kind': 'heal', 'heal_pct': 30,
                   'desc': '回复 30% 最大生命'},
    'shield_bash': {'name': '盾击', 'type': 'active', 'cost': 8, 'kind': 'strike', 'mult': 1.6, 'def_scale': 2,
                    'stun': 1, 'desc': '对相邻敌人造成 160% 攻击 + 200% 防御伤害并眩晕 1 回合'},
    'divine_guard': {'name': '神圣守护', 'type': 'passive', 'mods': {'dmg_reduce': 20, 'df': 3},
                     'desc': '受到伤害 -20%, 防御 +3'},
    'retribution': {'name': '惩戒', 'type': 'passive', 'mods': {'thorns': 50},
                    'desc': '受到近战攻击时反弹 50% 攻击力的伤害'},
    # ----- 大法师 -----
    'meteor': {'name': '陨石术', 'type': 'active', 'cost': 18, 'kind': 'nearest', 'range': 5, 'mult': 4.0, 'bonus': 15,
               'spell': True, 'desc': '对 5 格内最近敌人造成 400% 攻击 +15 法术伤害'},
    'chain_lightning': {'name': '闪电链', 'type': 'active', 'cost': 14, 'kind': 'multi', 'count': 3, 'mult': 1.8,
                        'spell': True, 'desc': '对最多 3 个可见敌人各造成 180% 法术伤害'},
    'arcane_mastery': {'name': '奥术精通', 'type': 'passive', 'mods': {'spell_pct': 25, 'max_mp': 20},
                       'desc': '法术伤害 +25%, 最大法力 +20'},
    'meditation': {'name': '冥想', 'type': 'passive', 'mods': {'mp_regen': 2, 'max_mp': 10},
                   'desc': '每回合回蓝 +2, 最大法力 +10'},
    # ----- 元素使 -----
    'inferno': {'name': '烈焰风暴', 'type': 'active', 'cost': 16, 'kind': 'volley', 'mult': 1.5, 'dot': (2, 8),
                'spell': True, 'desc': '对所有可见敌人造成 150% 法术伤害并灼烧 2 回合 (每回合 8 伤害)'},
    'ice_armor': {'name': '寒冰护甲', 'type': 'active', 'cost': 12, 'kind': 'nova', 'radius': 1, 'mult': 0.8, 'stun': 1,
                  'buffs': [('dmg_reduce', 40, 3)], 'spell': True,
                  'desc': '3 回合内受伤 -40%, 冻结周围 1 格敌人 1 回合并造成 80% 法术伤害'},
    'elemental_mastery': {'name': '元素掌控', 'type': 'passive', 'mods': {'spell_pct': 20, 'max_mp': 15, 'mp_regen': 1},
                          'desc': '法术伤害 +20%, 最大法力 +15, 每回合回蓝 +1'},
    'elemental_body': {'name': '元素之躯', 'type': 'passive', 'mods': {'hp_pct': 20, 'dmg_reduce': 10},
                       'desc': '最大生命 +20%, 受到伤害 -10%'},
    # ----- 神射手 -----
    'piercing_shot': {'name': '穿透射击', 'type': 'active', 'cost': 14, 'kind': 'volley', 'mult': 1.6,
                      'desc': '对所有可见敌人造成 160% 攻击伤害'},
    'aimed_shot': {'name': '致命狙击', 'type': 'active', 'cost': 10, 'kind': 'nearest', 'range': 8, 'mult': 3.2,
                   'desc': '对 8 格内最近敌人造成 320% 攻击伤害'},
    'eagle_eye': {'name': '鹰眼', 'type': 'passive', 'mods': {'crit': 25, 'crit_mult': 30},
                  'desc': '暴击率 +25%, 暴击伤害 +30%'},
    'rapid_fire': {'name': '连射', 'type': 'passive', 'mods': {'atk': 5, 'crit': 10},
                   'desc': '攻击 +5, 暴击率 +10%'},
    # ----- 刺客 -----
    'shadow_strike': {'name': '暗影突袭', 'type': 'active', 'cost': 10, 'kind': 'nearest', 'range': 3, 'mult': 3.0,
                      'desc': '对 3 格内最近敌人造成 300% 攻击伤害'},
    'poison_cloud': {'name': '毒雾', 'type': 'active', 'cost': 12, 'kind': 'nova', 'radius': 2, 'mult': 0.8, 'dot': (3, 12),
                     'desc': '对周围 2 格内所有敌人造成 80% 攻击伤害, 并中毒 3 回合 (每回合 12 伤害)'},
    'lethality': {'name': '致命', 'type': 'passive', 'mods': {'crit': 25, 'crit_mult': 50},
                  'desc': '暴击率 +25%, 暴击伤害 +50%'},
    'shadow_step': {'name': '影步', 'type': 'passive', 'mods': {'dodge': 20, 'atk': 4},
                    'desc': '闪避率 +20%, 攻击 +4'},
    # ----- 战神 -----
    'annihilate': {'name': '灭世一击', 'type': 'active', 'cost': 20, 'kind': 'nearest', 'range': 3, 'mult': 5.0, 'bonus': 20,
                   'desc': '对 3 格内最近敌人造成 500% 攻击 +20 伤害'},
    'battle_trance': {'name': '战斗专注', 'type': 'active', 'cost': 12, 'kind': 'buff',
                      'buffs': [('atk_pct', 60, 4), ('dmg_reduce', 20, 4)],
                      'desc': '4 回合内攻击 +60%, 受到伤害 -20%'},
    'undying': {'name': '不屈战意', 'type': 'passive', 'mods': {'hp_pct': 30, 'dmg_reduce': 15},
                'desc': '最大生命 +30%, 受到伤害 -15%'},
    'slayer': {'name': '屠戮', 'type': 'passive', 'mods': {'atk': 6, 'lifesteal_kill': 25},
               'desc': '攻击 +6, 击杀回复 25% 最大生命'},
    # ----- 神罚骑士 -----
    'judgment': {'name': '神罚', 'type': 'active', 'cost': 16, 'kind': 'nova', 'radius': 2, 'mult': 2.2, 'stun': 1,
                 'desc': '对周围 2 格内所有敌人造成 220% 攻击伤害并眩晕 1 回合'},
    'sanctuary': {'name': '庇护', 'type': 'active', 'cost': 16, 'kind': 'heal', 'heal_pct': 40,
                  'buffs': [('dmg_reduce', 30, 3)], 'desc': '回复 40% 最大生命, 3 回合内受到伤害 -30%'},
    'aegis': {'name': '神圣壁垒', 'type': 'passive', 'mods': {'df': 5, 'dmg_reduce': 15},
              'desc': '防御 +5, 受到伤害 -15%'},
    'zeal': {'name': '狂热', 'type': 'passive', 'mods': {'atk': 5, 'thorns': 60},
             'desc': '攻击 +5, 反弹 60% 攻击力的伤害'},
    # ----- 大贤者 -----
    'apocalypse': {'name': '天启', 'type': 'active', 'cost': 22, 'kind': 'volley', 'mult': 2.6, 'bonus': 10, 'spell': True,
                   'desc': '对所有可见敌人造成 260% 攻击 +10 法术伤害'},
    'void_bolt': {'name': '虚空之箭', 'type': 'active', 'cost': 16, 'kind': 'nearest', 'range': 8, 'mult': 4.5, 'bonus': 10,
                  'spell': True, 'desc': '对 8 格内最近敌人造成 450% 攻击 +10 法术伤害'},
    'omniscience': {'name': '全知', 'type': 'passive', 'mods': {'spell_pct': 30, 'mp_regen': 2, 'max_mp': 20},
                    'desc': '法术伤害 +30%, 每回合回蓝 +2, 最大法力 +20'},
    'arcane_body': {'name': '奥术之躯', 'type': 'passive', 'mods': {'hp_pct': 15, 'mana_shield': 30},
                    'desc': '最大生命 +15%, 受伤的 30% 由法力承担'},
    # ----- 元素之主 -----
    'cataclysm': {'name': '元素浩劫', 'type': 'active', 'cost': 20, 'kind': 'volley', 'mult': 2.2, 'dot': (2, 15),
                  'spell': True, 'desc': '对所有可见敌人造成 220% 法术伤害并灼烧 2 回合 (每回合 15 伤害)'},
    'absolute_zero': {'name': '绝对零度', 'type': 'active', 'cost': 18, 'kind': 'nova', 'radius': 2, 'mult': 1.5, 'stun': 2,
                      'spell': True, 'desc': '冻结周围 2 格内敌人 2 回合并造成 150% 法术伤害'},
    'elemental_grace': {'name': '元素恩泽', 'type': 'passive', 'mods': {'spell_pct': 25, 'hp_pct': 20, 'dmg_reduce': 10},
                        'desc': '法术伤害 +25%, 最大生命 +20%, 受到伤害 -10%'},
    'storm_lord': {'name': '风暴之主', 'type': 'passive', 'mods': {'atk': 6, 'mp_regen': 2, 'spell_pct': 15},
                   'desc': '攻击 +6, 每回合回蓝 +2, 法术伤害 +15%'},
    # ----- 箭神 -----
    'rain_of_arrows': {'name': '万箭齐发', 'type': 'active', 'cost': 18, 'kind': 'volley', 'mult': 2.2,
                       'desc': '对所有可见敌人造成 220% 攻击伤害'},
    'deadeye': {'name': '死神之眼', 'type': 'active', 'cost': 14, 'kind': 'nearest', 'range': 10, 'mult': 5.0,
                'desc': '对 10 格内最近敌人造成 500% 攻击伤害'},
    'god_eye': {'name': '神之眼', 'type': 'passive', 'mods': {'crit': 30, 'crit_mult': 60},
                'desc': '暴击率 +30%, 暴击伤害 +60%'},
    'wind_walker': {'name': '风行者', 'type': 'passive', 'mods': {'dodge': 20, 'atk': 6},
                    'desc': '闪避率 +20%, 攻击 +6'},
    # ----- 影舞者 -----
    'thousand_cuts': {'name': '千影', 'type': 'active', 'cost': 16, 'kind': 'nova', 'radius': 2, 'mult': 2.5, 'dot': (3, 15),
                      'desc': '对周围 2 格内所有敌人造成 250% 攻击伤害, 并中毒 3 回合 (每回合 15 伤害)'},
    'assassinate': {'name': '终结', 'type': 'active', 'cost': 14, 'kind': 'nearest', 'range': 3, 'mult': 4.5, 'drain': 25,
                    'desc': '对 3 格内最近敌人造成 450% 攻击伤害, 并回复伤害的 25% 生命'},
    'phantom': {'name': '幻影', 'type': 'passive', 'mods': {'dodge': 25, 'crit': 15},
                'desc': '闪避率 +25%, 暴击率 +15%'},
    'night_lord': {'name': '暗夜之主', 'type': 'passive', 'mods': {'atk': 6, 'crit_mult': 40, 'lifesteal_kill': 20},
                   'desc': '攻击 +6, 暴击伤害 +40%, 击杀回复 20% 最大生命'},
}

MOD_LABELS = {
    'atk': '攻击', 'atk_pct': '攻击', 'df': '防御', 'hp_pct': '最大生命', 'max_mp': '最大法力',
    'mp_regen': '回蓝', 'crit': '暴击率', 'crit_mult': '暴击伤害', 'dodge': '闪避率',
    'dmg_reduce': '受伤减免', 'spell_pct': '法术伤害', 'lifesteal_kill': '击杀回复',
    'lifesteal_hit': '攻击吸血', 'mana_shield': '魔力护盾', 'hp_regen': '生命回复',
    'thorns': '荆棘反弹', 'execute': '处决增伤',
}
PCT_MODS = {'atk_pct', 'hp_pct', 'crit', 'crit_mult', 'dodge', 'dmg_reduce', 'spell_pct',
            'lifesteal_kill', 'lifesteal_hit', 'mana_shield', 'thorns', 'execute'}


def new_mods():
    """玩家属性修正的初始值 (全部为 0)。"""
    return {
        'hp_pct': 0, 'atk': 0, 'atk_pct': 0, 'df': 0, 'max_mp': 0, 'mp_regen': 0,
        'crit': 0, 'crit_mult': 0, 'dodge': 0, 'dmg_reduce': 0, 'spell_pct': 0,
        'lifesteal_kill': 0, 'lifesteal_hit': 0, 'mana_shield': 0, 'hp_regen': 0,
        'thorns': 0, 'execute': 0,
    }


def describe_mods(mods):
    parts = []
    for k, v in mods.items():
        label = MOD_LABELS.get(k, k)
        parts.append(f'{label} +{v}%' if k in PCT_MODS else f'{label} +{v}')
    return ', '.join(parts)


# ---------------- 技能分类 ----------------
# class   专属技能: 转职获得, 限定职业, 最高 5 级
# generic 通用技能: 无限制, 最高 3 级 (商店出售)
# hidden  隐藏技能: 限定职业, 10 级后解锁, 最高 10 级 (商店极小概率出现)
# race    种族技能: 怪物掉落, 最高 5 级

for _sk in SKILLS.values():
    _sk.setdefault('cat', 'class')

GENERIC_SKILLS = {
    'g_sharp': {'name': '武器精通', 'type': 'passive', 'cat': 'generic', 'mods': {'atk': 3},
                'desc': '攻击 +3'},
    'g_tough': {'name': '强身健体', 'type': 'passive', 'cat': 'generic', 'mods': {'hp_pct': 8, 'df': 1},
                'desc': '最大生命 +8%, 防御 +1'},
    'g_arcana': {'name': '魔力亲和', 'type': 'passive', 'cat': 'generic', 'mods': {'max_mp': 10},
                 'desc': '最大法力 +10'},
    'g_agile': {'name': '身法', 'type': 'passive', 'cat': 'generic', 'mods': {'dodge': 5, 'crit': 5},
                'desc': '闪避率 +5%, 暴击率 +5%'},
    'g_first_aid': {'name': '急救术', 'type': 'active', 'cat': 'generic', 'cost': 6, 'kind': 'heal', 'heal_pct': 20,
                    'desc': '回复 20% 最大生命'},
    'g_armor_break': {'name': '破甲击', 'type': 'active', 'cat': 'generic', 'cost': 8, 'kind': 'strike', 'mult': 1.3,
                      'bonus': 3, 'desc': '对相邻敌人造成 130% 攻击 +3 伤害'},
}

HIDDEN_SKILLS = {
    'h_blood_rage': {'name': '血之狂怒', 'type': 'passive', 'cat': 'hidden', 'cls': 'berserker',
                     'mods': {'atk_pct': 10, 'lifesteal_hit': 3}, 'desc': '攻击 +10%, 攻击吸血 +3%'},
    'h_judgment_aura': {'name': '审判光环', 'type': 'passive', 'cat': 'hidden', 'cls': 'paladin',
                        'mods': {'dmg_reduce': 8, 'thorns': 25}, 'desc': '受到伤害 -8%, 荆棘反弹 +25%'},
    'h_arcane_echo': {'name': '奥术回响', 'type': 'passive', 'cat': 'hidden', 'cls': 'archmage',
                      'mods': {'spell_pct': 12, 'mp_regen': 1}, 'desc': '法术伤害 +12%, 每回合回蓝 +1'},
    'h_elemental_fury': {'name': '元素沸腾', 'type': 'passive', 'cat': 'hidden', 'cls': 'elementalist',
                         'mods': {'spell_pct': 10, 'atk': 3}, 'desc': '法术伤害 +10%, 攻击 +3'},
    'h_deadeye_focus': {'name': '死眼专注', 'type': 'passive', 'cat': 'hidden', 'cls': 'marksman',
                        'mods': {'crit': 8, 'crit_mult': 20}, 'desc': '暴击率 +8%, 暴击伤害 +20%'},
    'h_shadow_form': {'name': '暗影形态', 'type': 'passive', 'cat': 'hidden', 'cls': 'assassin',
                      'mods': {'dodge': 6, 'lifesteal_hit': 4}, 'desc': '闪避率 +6%, 攻击吸血 +4%'},
}

RACE_SKILLS = {
    'race_rat': {'name': '鼠群本能', 'type': 'passive', 'cat': 'race', 'mods': {'dodge': 5},
                 'desc': '闪避率 +5%'},
    'race_bat': {'name': '黑暗视觉', 'type': 'passive', 'cat': 'race', 'mods': {'crit': 5},
                 'desc': '暴击率 +5%'},
    'race_goblin': {'name': '哥布林狡诈', 'type': 'passive', 'cat': 'race', 'mods': {'dodge': 4, 'crit': 4},
                    'desc': '闪避率 +4%, 暴击率 +4%'},
    'race_spider': {'name': '蜘蛛毒液', 'type': 'passive', 'cat': 'race', 'mods': {'lifesteal_hit': 4},
                    'desc': '攻击吸血 +4%'},
    'race_skeleton': {'name': '亡灵意志', 'type': 'passive', 'cat': 'race', 'mods': {'lifesteal_kill': 6},
                      'desc': '击杀回复 6% 最大生命'},
    'race_orc': {'name': '兽人战吼', 'type': 'passive', 'cat': 'race', 'mods': {'atk': 3},
                 'desc': '攻击 +3'},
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

