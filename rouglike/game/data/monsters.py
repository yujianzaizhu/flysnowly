# -*- coding: utf-8 -*-
"""怪物数据表: 模板、等阶(普通/精英/头领/领主)、技能与 Boss 机制。

模板元组:
    (名称, 符号, 颜色, 生命, 攻击, 防御, 经验, 最低出现深度,
     专属技能 id, 种族技能 id, 掉落种族技能 id)
其中专属技能 / 种族技能引用 MONSTER_SKILLS (怪物侧效果),
掉落种族技能引用 SKILLS 中的 race_* 技能 (玩家可学习)。
"""

from ..config import MAX_DEPTH

# 难度按层数指数增长: 高于最低出现的每一层, 生命/攻击/经验/金币按倍率指数放大
# (配合怪物密度与深层机制, 通关率约 5%)
GROWTH_HP = 1.66
GROWTH_ATK = 1.38
GROWTH_XP = 1.07
GROWTH_GOLD = 1.12

# 怪物等阶: 属性倍率与掉落
GRADES = {
    'normal': {'name': '', 'hp': 1.0, 'atk': 1.0, 'df': 0, 'xp': 1.0, 'gold': 1.0,
               'drop_chance': 0.0, 'skill_chance': 0.0, 'potion_chance': 0.0, 'label': '普通'},
    'elite': {'name': '精英', 'hp': 1.6, 'atk': 1.25, 'df': 0, 'xp': 2.0, 'gold': 2.0,
              'drop_chance': 0.0, 'skill_chance': 0.0, 'potion_chance': 0.0, 'label': '精英'},
    'head': {'name': '头领', 'hp': 2.3, 'atk': 1.45, 'df': 1, 'xp': 3.2, 'gold': 3.2,
             'drop_chance': 0.18, 'skill_chance': 0.06, 'potion_chance': 0.40, 'label': '头领'},
    'lord': {'name': '领主', 'hp': 1.0, 'atk': 1.0, 'df': 0, 'xp': 1.0, 'gold': 1.0,
             'drop_chance': 0.55, 'skill_chance': 0.12, 'potion_chance': 0.85, 'label': '领主'},
}


# 等阶配色: 难度越高颜色越醒目 (普通怪使用种族本色)
GRADE_COLORS = {
    'elite': 'bright_cyan',
    'head': 'bright_yellow',
    'lord': 'bright_red',
}
HIDDEN_BOSS_COLOR = 'bright_magenta'
FINAL_BOSS_COLOR = 'bright_red'


def display_color(grade, kind, base_color):
    """怪物在图上的显示颜色: 由难度(等阶/Boss 类型)决定, 普通怪沿用种族配色。"""
    if kind == 'hidden_boss':
        return HIDDEN_BOSS_COLOR
    if kind == 'final_boss':
        return FINAL_BOSS_COLOR
    return GRADE_COLORS.get(grade, base_color or 'white')


def grade_chances(depth):
    """各层普通怪物的等阶概率: 返回 (精英概率, 头领概率)。"""
    if depth <= 2:
        return (0.0, 0.0)
    return (min(0.35, 0.05 * depth), min(0.12, 0.015 * depth))


MONSTER_TEMPLATES = [
    ('老鼠', 'r', 'gray', 9, 5, 0, 6, 1, 'gnaw', 'rat_instinct', 'race_rat'),
    ('蝙蝠', 'b', 'magenta', 11, 5, 0, 7, 1, 'blood_sucker', 'bat_echo', 'race_bat'),
    ('哥布林', 'g', 'green', 22, 9, 1, 12, 2, 'goblin_fury', 'goblin_cunning', 'race_goblin'),
    ('巨型蜘蛛', 'x', 'bright_white', 38, 11, 1, 18, 3, 'venom_bite', 'spider_sense', 'race_spider'),
    ('骷髅兵', 's', 'bright_white', 62, 14, 3, 26, 4, 'bone_slash', 'bone_armor', 'race_skeleton'),
    ('兽人', 'o', 'yellow', 115, 20, 3, 38, 5, 'crush', 'orc_tough', 'race_orc'),
    ('石像鬼', 'G', 'cyan', 185, 24, 5, 52, 6, 'stone_skin', 'gargoyle_wing', 'race_gargoyle'),
    ('暗影法师', 'w', 'bright_blue', 230, 29, 3, 66, 7, 'curse', 'shadow_veil', 'race_shadow'),
    ('巨魔', 'T', 'green', 380, 34, 4, 88, 8, 'mend', 'troll_regen', 'race_troll'),
    ('深渊恶魔', 'd', 'red', 520, 41, 6, 115, 9, 'demon_rage', 'demon_might', 'race_demon'),
]

TEMPLATE_BY_NAME = {t[0]: t for t in MONSTER_TEMPLATES}

# 怪物侧技能 (专属技能 / 种族技能)
# 主动 kind: heavy 重击 / poison 毒击(附带玩家持续伤害) / heal 回复自身 / buff 自身狂暴
# 被动字段直接叠加到怪物属性: dodge / crit / lifesteal / regen / dmg_reduce / df / atk_pct
MONSTER_SKILLS = {
    # ---- 主动 ----
    'gnaw': {'name': '撕咬', 'type': 'active', 'kind': 'heavy', 'mult': 1.5, 'cooldown': 3,
             'desc': '撕咬敌人, 造成 150% 攻击伤害'},
    'venom_bite': {'name': '毒咬', 'type': 'active', 'kind': 'poison', 'mult': 1.1, 'dot': (2, 3), 'cooldown': 3,
                   'desc': '造成 110% 攻击伤害并使目标中毒 2 回合 (每回合 3 伤害)'},
    'goblin_fury': {'name': '狂暴', 'type': 'active', 'kind': 'buff', 'atk_pct': 25, 'turns': 3, 'cooldown': 5,
                    'desc': '3 回合内攻击 +25%'},
    'bone_slash': {'name': '骨刃', 'type': 'active', 'kind': 'heavy', 'mult': 1.6, 'cooldown': 3,
                   'desc': '挥出骨刃, 造成 160% 攻击伤害'},
    'crush': {'name': '重击', 'type': 'active', 'kind': 'heavy', 'mult': 1.9, 'cooldown': 3,
              'desc': '全力重击, 造成 190% 攻击伤害'},
    'curse': {'name': '暗影诅咒', 'type': 'active', 'kind': 'poison', 'mult': 1.2, 'dot': (3, 6), 'cooldown': 4,
              'desc': '造成 120% 攻击伤害并诅咒目标 3 回合 (每回合 6 伤害)'},
    'mend': {'name': '再生', 'type': 'active', 'kind': 'heal', 'pct': 12, 'cooldown': 4,
             'desc': '回复 12% 最大生命'},
    'demon_rage': {'name': '恶魔之怒', 'type': 'active', 'kind': 'buff', 'atk_pct': 30, 'turns': 3, 'cooldown': 5,
                   'desc': '3 回合内攻击 +30%'},
    # ---- 被动 ----
    'rat_instinct': {'name': '鼠群本能', 'type': 'passive', 'dodge': 12, 'desc': '闪避率 +12%'},
    'blood_sucker': {'name': '吸血', 'type': 'passive', 'lifesteal': 25, 'desc': '攻击回复伤害的 25%'},
    'bat_echo': {'name': '回声定位', 'type': 'passive', 'crit': 20, 'desc': '暴击率 +20%'},
    'goblin_cunning': {'name': '哥布林狡诈', 'type': 'passive', 'dodge': 10, 'desc': '闪避率 +10%'},
    'spider_sense': {'name': '蛛网感知', 'type': 'passive', 'crit': 15, 'desc': '暴击率 +15%'},
    'bone_armor': {'name': '白骨护甲', 'type': 'passive', 'dmg_reduce': 20, 'df': 3,
                   'desc': '受到伤害 -20%, 防御 +3'},
    'orc_tough': {'name': '兽人血脉', 'type': 'passive', 'atk_pct': 15, 'desc': '攻击 +15%'},
    'stone_skin': {'name': '石肤', 'type': 'passive', 'dmg_reduce': 30, 'desc': '受到伤害 -30%'},
    'gargoyle_wing': {'name': '石像鬼之翼', 'type': 'passive', 'dodge': 15, 'df': 4,
                      'desc': '闪避率 +15%, 防御 +4'},
    'shadow_veil': {'name': '暗影帷幕', 'type': 'passive', 'dodge': 10, 'dmg_reduce': 15,
                    'desc': '闪避率 +10%, 受到伤害 -15%'},
    'troll_regen': {'name': '巨魔再生', 'type': 'passive', 'regen': 6, 'desc': '每回合回复 6% 最大生命'},
    'demon_might': {'name': '恶魔之躯', 'type': 'passive', 'atk_pct': 20, 'desc': '攻击 +20%'},
    # ---- 深层机制: 临时减益 / 永久吸取 / 法力燃烧 ----
    'drain_hp': {'name': '生命汲取', 'type': 'active', 'kind': 'drain', 'stat': 'base_max_hp', 'pct': 4,
                 'mult': 1.0, 'cooldown': 4,
                 'desc': '造成 100% 攻击伤害, 并永久降低目标 4% 生命上限'},
    'drain_atk': {'name': '力量窃取', 'type': 'active', 'kind': 'drain', 'stat': 'base_atk', 'pct': 5,
                  'mult': 1.0, 'cooldown': 5,
                  'desc': '造成 100% 攻击伤害, 并永久降低目标 5% 攻击'},
    'drain_mp': {'name': '法力汲取', 'type': 'active', 'kind': 'drain', 'stat': 'base_max_mp', 'pct': 8,
                 'mult': 0.8, 'cooldown': 4,
                 'desc': '造成 80% 攻击伤害, 并永久降低目标 8% 法力上限'},
    'sunder': {'name': '破甲', 'type': 'active', 'kind': 'weaken', 'key': 'df_pct', 'pct': 30,
               'turns': 3, 'mult': 1.2, 'cooldown': 4,
               'desc': '造成 120% 攻击伤害, 并使目标防御 -30% (3 回合)'},
    'hex': {'name': '虚弱诅咒', 'type': 'active', 'kind': 'weaken', 'key': 'atk_pct', 'pct': 25,
            'turns': 3, 'mult': 0.8, 'cooldown': 4,
            'desc': '造成 80% 攻击伤害, 并使目标攻击 -25% (3 回合)'},
    'mana_burn': {'name': '灼魂', 'type': 'active', 'kind': 'mana_burn', 'pct': 30, 'mult': 1.1,
                  'cooldown': 4,
                  'desc': '造成 110% 攻击伤害, 并燃烧目标当前法力的 30%'},
}

# ---------------- 怪物多样性: 射程 / 视野 / 多条命 / 亡语 ----------------

# 物种基础攻击距离 (1 = 近战; 远程怪物更远), 随层数继续提升
SPECIES_RANGE = {'巨型蜘蛛': 2, '石像鬼': 2, '暗影法师': 3, '深渊恶魔': 2, '蝙蝠': 2}
RANGE_DEPTH_STEP = 8          # 每 RANGE_DEPTH_STEP 层攻击距离 +1
RANGE_MAX = 5
BOSS_BASE_RANGE = 1
AGGRO_BASE = 6                # 怪物基础视野 (索敌) 距离
AGGRO_DEPTH_STEP = 3          # 每 AGGRO_DEPTH_STEP 层视野距离 +1
AGGRO_MAX = 12

# 深层怪物额外技能 (临时减益 / 永久吸取 / 法力燃烧)
DEEP_ABILITY_MIN_DEPTH = 4
DEEP_ABILITY_CHANCE = 0.15
DEEP_ABILITIES = ['drain_hp', 'drain_atk', 'drain_mp', 'sunder', 'hex', 'mana_burn']

# 多条命: 部分物种死亡后复活一次
REVIVE_SPECIES = {'石像鬼': 1, '巨魔': 1}
REVIVE_MIN_DEPTH = 8
REVIVE_LORD_DEPTH = 9         # 该层起领主级怪物也会复活一次

# 亡语: 死亡时触发
MONSTER_DEATHRATTLES = {
    'bone_burst': {'name': '白骨爆裂', 'desc': '死亡时自爆, 对 2 格内的敌人造成 120% 攻击伤害'},
    'acid': {'name': '酸液喷溅', 'desc': '死亡时腐蚀周围地面, 留下一片酸液 (踩到会受伤)'},
    'weaken': {'name': '临终诅咒', 'desc': '死亡时诅咒敌人: 攻击与防御 -20% (3 回合)'},
    'spawn': {'name': '临终召唤', 'desc': '死亡时召唤援军'},
}
SPECIES_DEATHRATTLE = {'骷髅兵': 'bone_burst', '巨型蜘蛛': 'acid', '暗影法师': 'weaken',
                       '巨魔': 'spawn', '深渊恶魔': 'spawn', '石像鬼': 'acid'}
DEATHRATTLE_MIN_DEPTH = 4
DEATHRATTLE_CHANCE = 0.15


def species_range(name, depth):
    """物种在指定层数的攻击距离 (随层数增长)。"""
    base = SPECIES_RANGE.get(name, 1) + depth // RANGE_DEPTH_STEP
    return max(1, min(RANGE_MAX, base))

# ---------------- Boss ----------------
# 每 3 层出现道中 boss (领主级, 拥有独立机制)
MID_BOSSES = {
    3: {'name': '哥布林酋长', 'sym': 'C', 'color': 'bright_green',
        'hp': 144, 'atk': 13, 'df': 2, 'xp': 130, 'gold': 110,
        'abilities': ['goblin_fury', 'crush'], 'passive': {},
        'enrage': (0.35, 25), 'summons': [{'pct': 0.4, 'templates': ['哥布林'], 'count': 1}],
        'drop_skill': 'race_goblin', 'desc': '哥布林部落的首领, 会召唤小弟并在残血时狂暴'},
    6: {'name': '石像鬼领主', 'sym': 'L', 'color': 'cyan',
        'hp': 576, 'atk': 40, 'df': 8, 'xp': 420, 'gold': 340,
        'abilities': ['crush'], 'passive': {'dmg_reduce': 20, 'regen': 2},
        'enrage': (0.5, 25), 'summons': [{'pct': 0.4, 'templates': ['石像鬼'], 'count': 2}],
        'deathrattle': 'acid',
        'drop_skill': 'race_gargoyle', 'desc': '守护石殿的领主, 拥有厚重石肤与再生能力'},
    9: {'name': '深渊魔将', 'sym': 'W', 'color': 'bright_red',
        'hp': 5440, 'atk': 118, 'df': 16, 'xp': 1700, 'gold': 1200,
        'abilities': ['curse', 'demon_rage', 'crush'], 'passive': {'lifesteal': 30},
        'enrage': (0.5, 45), 'summons': [{'pct': 0.4, 'templates': ['深渊恶魔'], 'count': 1}],
        'deathrattle': 'spawn',
        'drop_skill': 'race_demon', 'desc': '深渊军团的前锋统领, 吸血且越战越勇'},
}

# 三层以上的地图概率出现隐藏 boss (属性按层数指数缩放, base_depth=4 为基准层)
HIDDEN_BOSS_CHANCE = 0.22
HIDDEN_BOSS = {'name': '幻影刺客', 'sym': 'P', 'color': 'bright_magenta', 'base_depth': 4,
               'hp': 150, 'atk': 16, 'df': 4, 'xp': 200, 'gold': 180,
               'abilities': ['crush'], 'passive': {'dodge': 15, 'crit': 15},
               'enrage': (0.35, 20), 'summons': [],
               'deathrattle': 'weaken',
               'drop_skill': 'race_shadow', 'desc': '隐藏在暗处的刺客, 高闪避高暴击'}

# 第 10 层最终 boss
FINAL_BOSS = {'name': '魔王', 'sym': 'D', 'color': 'bright_red',
              'hp': 6500, 'atk': 125, 'df': 18, 'xp': 3200, 'gold': 2500,
              'abilities': ['crush', 'curse', 'demon_rage'], 'passive': {'dmg_reduce': 15, 'lifesteal': 20},
              'enrage': (0.5, 35),
              'summons': [{'pct': 0.66, 'templates': ['深渊恶魔'], 'count': 2},
                          {'pct': 0.33, 'templates': ['暗影法师'], 'count': 2}],
              'drop_skill': 'race_demon', 'desc': '地牢的统治者, 会召唤大军并在残血时狂暴'}


def pick_template(rng, depth):
    """按深度挑选普通怪物模板 (Boss 不参与)。"""
    avail = [t for t in MONSTER_TEMPLATES if t[7] <= depth <= t[7] + 2 and t[7] < MAX_DEPTH]
    return rng.choice(avail)
