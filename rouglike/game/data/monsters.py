# -*- coding: utf-8 -*-
"""怪物数据表: 30 层模板、等阶(普通/精英/头领/领主)、抗性、技能与 Boss 机制。

模板元组:
    (名称, 符号, 颜色, 生命, 攻击, 防御, 经验, 最低出现深度,
     专属技能 id, 种族技能 id, 掉落种族技能 id)
其中专属技能 / 种族技能引用 MONSTER_SKILLS (怪物侧效果),
掉落种族技能引用 SKILLS 中的 race_* 技能 (玩家可学习)。

模板的 生命/攻击/经验 为「最低出现深度」时的数值, 更深的层按 GROWTH_* 指数放大。
"""

from ..config import MAX_DEPTH

# 怪物强度随层数增长 (幂函数曲线: 与玩家等级/属性/装备的成长曲线匹配)
# 生命/攻击/经验/金币 的基准值按层数换算, 再乘上物种倍率与等阶倍率。
HP_BASE, HP_POW = 11.0, 1.325
ATK_BASE, ATK_POW = 3.6, 1.165
XP_BASE, XP_POW = 6.0, 1.30
GOLD_BASE, GOLD_POW = 6.0, 0.90


def _curve(base, power, depth):
    return base * (max(1, depth) ** power)


def depth_hp(depth):
    """该层普通怪物的基准生命。"""
    return max(1, int(round(_curve(HP_BASE, HP_POW, depth))))


def depth_atk(depth):
    """该层普通怪物的基准攻击。"""
    return max(1, int(round(_curve(ATK_BASE, ATK_POW, depth))))


def depth_xp(depth):
    """该层普通怪物的基准经验。"""
    return max(1, int(round(_curve(XP_BASE, XP_POW, depth))))


def depth_gold(depth):
    """该层普通怪物的基准金币。"""
    return max(1, int(round(_curve(GOLD_BASE, GOLD_POW, depth))))

# 怪物等阶: 属性倍率与掉落
GRADES = {
    'normal': {'name': '', 'hp': 1.0, 'atk': 1.0, 'df': 0, 'xp': 1.0, 'gold': 1.0,
               'drop_chance': 0.0, 'skill_chance': 0.0, 'potion_chance': 0.0, 'label': '普通'},
    'elite': {'name': '精英', 'hp': 1.6, 'atk': 1.25, 'df': 0, 'xp': 2.0, 'gold': 2.0,
              'drop_chance': 0.0, 'skill_chance': 0.0, 'potion_chance': 0.0, 'label': '精英'},
    'head': {'name': '头领', 'hp': 2.3, 'atk': 1.45, 'df': 1, 'xp': 3.2, 'gold': 3.2,
             'drop_chance': 0.18, 'skill_chance': 0.06, 'potion_chance': 0.40, 'label': '头领'},
    'lord': {'name': '领主', 'hp': 3.4, 'atk': 1.7, 'df': 2, 'xp': 5.0, 'gold': 5.0,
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

LORD_GRADE_MIN_DEPTH = 12      # 该层起普通怪物中有小概率刷出领主级
LORD_GRADE_CHANCE = 0.012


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
    return (min(0.45, 0.045 * depth), min(0.18, 0.012 * depth))


def lord_grade_chance(depth):
    """该层普通怪物刷出领主级的概率 (深层才有)。"""
    return LORD_GRADE_CHANCE if depth >= LORD_GRADE_MIN_DEPTH else 0.0


# ---------------- 物种模板 ----------------
# (名称, 符号, 颜色, 最低出现深度, 生命倍率, 攻击倍率, 防御, 经验倍率,
#  专属技能, 种族技能, 掉落种族技能)
# 30 层地牢: 每个物种覆盖 3 层 (min_depth ~ min_depth+2), 1..30 层全部覆盖
SPECIES = [
    ('老鼠', 'r', 'gray', 1, 0.9, 1.0, 0, 0.9, 'gnaw', 'rat_instinct', 'race_rat'),
    ('蝙蝠', 'b', 'magenta', 1, 1.1, 1.0, 0, 1.0, 'blood_sucker', 'bat_echo', 'race_bat'),
    ('哥布林', 'g', 'green', 2, 1.3, 1.2, 0, 1.2, 'goblin_fury', 'goblin_cunning', 'race_goblin'),
    ('巨型蜘蛛', 'x', 'bright_white', 4, 1.4, 1.25, 1, 1.3, 'venom_bite', 'spider_sense', 'race_spider'),
    ('骷髅兵', 's', 'bright_white', 6, 1.5, 1.35, 2, 1.4, 'bone_slash', 'bone_armor', 'race_skeleton'),
    ('兽人', 'o', 'yellow', 8, 1.6, 1.45, 2, 1.5, 'crush', 'orc_tough', 'race_orc'),
    ('石像鬼', 'G', 'cyan', 10, 1.7, 1.4, 4, 1.6, 'mend', 'gargoyle_wing', 'race_gargoyle'),
    ('暗影法师', 'w', 'bright_blue', 12, 1.4, 1.6, 2, 1.7, 'curse', 'shadow_veil', 'race_shadow'),
    ('巨魔', 'T', 'green', 14, 1.9, 1.4, 3, 1.8, 'mend', 'troll_regen', 'race_troll'),
    ('深渊恶魔', 'd', 'red', 16, 1.8, 1.6, 4, 1.9, 'demon_rage', 'demon_might', 'race_demon'),
    ('石魔像', 'M', 'cyan', 18, 2.0, 1.4, 6, 2.0, 'crush', 'stone_skin', 'race_gargoyle'),
    ('幽魂', 'w', 'bright_magenta', 20, 1.6, 1.7, 2, 2.1, 'curse', 'shadow_veil', 'race_shadow'),
    ('地狱犬', 'h', 'red', 22, 1.8, 1.7, 3, 2.2, 'gnaw', 'demon_might', 'race_demon'),
    ('腐沼巨魔', 'T', 'bright_green', 24, 2.1, 1.5, 4, 2.3, 'mend', 'troll_regen', 'race_troll'),
    ('魔化兽人', 'O', 'bright_yellow', 26, 2.1, 1.7, 3, 2.4, 'crush', 'orc_tough', 'race_orc'),
    ('深渊领主', 'D', 'bright_red', 28, 2.2, 1.8, 5, 2.5, 'demon_rage', 'demon_might', 'race_demon'),
]


def _tpl_hp(min_depth, mult):
    return max(1, int(round(depth_hp(min_depth) * mult)))


def _tpl_atk(min_depth, mult):
    return max(1, int(round(depth_atk(min_depth) * mult)))


def _tpl_xp(min_depth, mult):
    return max(1, int(round(depth_xp(min_depth) * mult)))


def build_templates():
    """按当前成长常量生成物种模板列表 (含最低出现深度时的生命/攻击/经验)。"""
    return [
        (name, sym, color, _tpl_hp(md, hp_m), _tpl_atk(md, atk_m), df, _tpl_xp(md, xp_m), md,
         species_skill, race_skill, drop_skill)
        for (name, sym, color, md, hp_m, atk_m, df, xp_m, species_skill, race_skill, drop_skill) in SPECIES
    ]


MONSTER_TEMPLATES = build_templates()
TEMPLATE_BY_NAME = {t[0]: t for t in MONSTER_TEMPLATES}


def rebuild_templates():
    """按当前成长常量重建物种模板 (数值调整 / 模拟调参用)。"""
    global MONSTER_TEMPLATES, TEMPLATE_BY_NAME
    MONSTER_TEMPLATES = build_templates()
    TEMPLATE_BY_NAME = {t[0]: t for t in MONSTER_TEMPLATES}
    return MONSTER_TEMPLATES

# 怪物侧技能 (专属技能 / 种族技能)
# 主动 kind: heavy 重击 / poison 毒击(附带玩家持续伤害) / heal 回复自身 / buff 自身狂暴
# 被动字段直接叠加到怪物属性:
#   dodge / crit / lifesteal / regen / dmg_reduce / df / atk_pct
#   phys_res 物理抗性 / magic_res 魔法抗性 / elem_res 元素抗性 / crit_res 暴击伤害减免
#   heal_res 重伤(降低目标吸血) / ranged_dodge 对远程攻击的额外闪避
#   phys_refract 物理折射 / magic_refract 魔法折射 / magic_reflect 魔法反射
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
    'stone_skin': {'name': '石肤', 'type': 'passive', 'dmg_reduce': 30, 'df': 2, 'desc': '受到伤害 -30%, 防御 +2'},
    'gargoyle_wing': {'name': '石像鬼之翼', 'type': 'passive', 'dodge': 15, 'df': 4,
                      'desc': '闪避率 +15%, 防御 +4'},
    'shadow_veil': {'name': '暗影帷幕', 'type': 'passive', 'dodge': 10, 'dmg_reduce': 15,
                    'desc': '闪避率 +10%, 受到伤害 -15%'},
    'troll_regen': {'name': '巨魔再生', 'type': 'passive', 'regen': 6, 'desc': '每回合回复 6% 最大生命'},
    'demon_might': {'name': '恶魔之躯', 'type': 'passive', 'atk_pct': 20, 'desc': '攻击 +20%'},
    # ---- 深层机制: 临时减益 / 永久吸取 / 法力燃烧 ----
    'drain_hp': {'name': '生命汲取', 'type': 'active', 'kind': 'drain', 'stat': 'strength', 'pct': 4,
                 'mult': 1.0, 'cooldown': 4,
                 'desc': '造成 100% 攻击伤害, 并永久降低目标 4% 力量 (生命与攻击随之下降)'},
    'drain_atk': {'name': '力量窃取', 'type': 'active', 'kind': 'drain', 'stat': 'strength', 'pct': 5,
                  'mult': 1.0, 'cooldown': 5,
                  'desc': '造成 100% 攻击伤害, 并永久降低目标 5% 力量'},
    'drain_mp': {'name': '法力汲取', 'type': 'active', 'kind': 'drain', 'stat': 'intellect', 'pct': 6,
                 'mult': 0.8, 'cooldown': 4,
                 'desc': '造成 80% 攻击伤害, 并永久降低目标 6% 智力 (法力随之下降)'},
    'drain_dex': {'name': '敏捷窃取', 'type': 'active', 'kind': 'drain', 'stat': 'dexterity', 'pct': 5,
                  'mult': 0.9, 'cooldown': 5,
                  'desc': '造成 90% 攻击伤害, 并永久降低目标 5% 敏捷 (防御与闪避随之下降)'},
    'sunder': {'name': '破甲', 'type': 'active', 'kind': 'weaken', 'key': 'df_pct', 'pct': 30,
               'turns': 3, 'mult': 1.2, 'cooldown': 4,
               'desc': '造成 120% 攻击伤害, 并使目标防御 -30% (3 回合)'},
    'hex': {'name': '虚弱诅咒', 'type': 'active', 'kind': 'weaken', 'key': 'atk_pct', 'pct': 25,
            'turns': 3, 'mult': 0.8, 'cooldown': 4,
            'desc': '造成 80% 攻击伤害, 并使目标攻击 -25% (3 回合)'},
    'mana_burn': {'name': '灼魂', 'type': 'active', 'kind': 'mana_burn', 'pct': 30, 'mult': 1.1,
                  'cooldown': 4,
                  'desc': '造成 110% 攻击伤害, 并燃烧目标当前法力的 30%'},
    # ---- 抗性类被动 (深层 / Boss) ----
    'spell_ward': {'name': '法术护壁', 'type': 'passive', 'magic_res': 25, 'desc': '受到的魔法伤害 -25% (高魔免)'},
    'element_ward': {'name': '元素抗性', 'type': 'passive', 'elem_res': 25,
                     'desc': '受到的火/冰/雷元素伤害额外 -25%'},
    'magic_refract': {'name': '魔法折射', 'type': 'passive', 'magic_refract': 10,
                      'desc': '魔法折射: 施法距离每多 1 格, 魔法伤害 -10%'},
    'magic_reflect': {'name': '魔法反射', 'type': 'passive', 'magic_reflect': 25,
                      'desc': '25% 概率反射 30% 的魔法伤害给施法者'},
    'grievous': {'name': '重伤', 'type': 'passive', 'heal_res': 40,
                 'desc': '被攻击时目标吸血/击杀回复效果 -40%'},
    'crit_ward': {'name': '暴击减免', 'type': 'passive', 'crit_res': 35, 'desc': '受到的暴击伤害 -35%'},
    'high_regen': {'name': '高再生', 'type': 'passive', 'regen': 5, 'desc': '每回合回复 5% 最大生命'},
    'ranged_evade': {'name': '远程闪避', 'type': 'passive', 'ranged_dodge': 30,
                     'desc': '对 2 格以外的远程攻击额外闪避 30%'},
    'phys_refract': {'name': '物理折射', 'type': 'passive', 'phys_refract': 10,
                     'desc': '物理折射: 攻击距离每多 1 格, 物理伤害 -10%'},
    'physical_ward': {'name': '物理抗性', 'type': 'passive', 'phys_res': 20, 'desc': '受到的物理伤害 -20%'},
}

# ---------------- 怪物抗性档案 (针对不同职业的 Boss) ----------------
# 字段含义见 MONSTER_SKILLS 注释
RESIST_PROFILES = {
    # 克制战士: 近战物理 / 暴击 / 吸血
    'anti_warrior': {
        'dodge': 15, 'crit_res': 35, 'heal_res': 45, 'regen': 2,
        'desc': '高闪避 / 暴击伤害减免 / 重伤 (降低吸血) / 再生',
    },
    # 克制法师: 法术 / 元素 / 远程施法
    'anti_mage': {
        'magic_res': 35, 'elem_res': 30, 'magic_refract': 12, 'magic_reflect': 20,
        'desc': '高魔免 / 元素抗性 / 魔法折射 (施法越远伤害越低) / 魔法反射',
    },
    # 克制游侠: 远程物理
    'anti_ranger': {
        'ranged_dodge': 35, 'phys_refract': 12, 'phys_res': 15,
        'desc': '远程高闪避 / 物理折射 (攻击越远伤害越低) / 物理抗性',
    },
    'balanced': {
        'dodge': 8, 'crit_res': 20, 'magic_res': 15, 'phys_res': 10, 'ranged_dodge': 15,
        'desc': '中等抗性, 对三种职业都有一点克制',
    },
    'final': {
        'dodge': 12, 'crit_res': 25, 'heal_res': 35, 'regen': 1,
        'magic_res': 25, 'elem_res': 25, 'magic_refract': 8, 'magic_reflect': 15,
        'ranged_dodge': 25, 'phys_refract': 8, 'phys_res': 12,
        'desc': '兼具闪避/暴击减免/重伤/再生/魔免/元素抗性/魔法折射/魔法反射/远程闪避/物理折射',
    },
}
# 普通怪物在深层获得的弱化抗性 (概率与缩放)
RESIST_MIN_DEPTH = 10
RESIST_CHANCE = 0.22
RESIST_SCALE = 0.4
GRUNT_PROFILES = ['anti_warrior', 'anti_mage', 'anti_ranger', 'balanced']

PROFILE_FIELDS = ('dodge', 'crit', 'lifesteal', 'regen', 'dmg_reduce', 'phys_res', 'magic_res',
                  'elem_res', 'crit_res', 'heal_res', 'ranged_dodge', 'phys_refract',
                  'magic_refract', 'magic_reflect')


def profile_values(profile_id, scale=1.0):
    """取抗性档案的数值 (scale < 1 用于弱化版), 返回 {字段: 数值}。"""
    prof = RESIST_PROFILES.get(profile_id, {})
    return {k: max(1, int(round(v * scale))) for k, v in prof.items()
            if k in PROFILE_FIELDS and v}


# ---------------- 怪物多样性: 射程 / 视野 / 多条命 / 亡语 ----------------

# 物种基础攻击距离 (1 = 近战; 远程怪物更远), 随层数继续提升
SPECIES_RANGE = {'巨型蜘蛛': 2, '石像鬼': 2, '暗影法师': 3, '深渊恶魔': 2, '蝙蝠': 2,
                 '石魔像': 2, '幽魂': 3, '地狱犬': 2, '腐沼巨魔': 2, '魔化兽人': 2, '深渊领主': 2}
RANGE_DEPTH_STEP = 10         # 每 RANGE_DEPTH_STEP 层攻击距离 +1
RANGE_MAX = 5
BOSS_BASE_RANGE = 1
AGGRO_BASE = 6                # 怪物基础视野 (索敌) 距离
AGGRO_DEPTH_STEP = 4          # 每 AGGRO_DEPTH_STEP 层视野距离 +1
AGGRO_MAX = 14

# 深层怪物额外技能 (临时减益 / 永久吸取 / 法力燃烧)
DEEP_ABILITY_MIN_DEPTH = 4
DEEP_ABILITY_CHANCE = 0.15
DEEP_ABILITIES = ['drain_hp', 'drain_atk', 'drain_mp', 'drain_dex', 'sunder', 'hex', 'mana_burn']

# 多条命: 部分物种死亡后复活一次
REVIVE_SPECIES = {'石像鬼': 1, '巨魔': 1, '石魔像': 1, '腐沼巨魔': 1}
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
                       '巨魔': 'spawn', '深渊恶魔': 'spawn', '石像鬼': 'acid', '幽魂': 'weaken',
                       '腐沼巨魔': 'spawn', '深渊领主': 'spawn'}
DEATHRATTLE_MIN_DEPTH = 4
DEATHRATTLE_CHANCE = 0.15


def species_range(name, depth):
    """物种在指定层数的攻击距离 (随层数增长)。"""
    base = SPECIES_RANGE.get(name, 1) + depth // RANGE_DEPTH_STEP
    return max(1, min(RANGE_MAX, base))


# ---------------- Boss ----------------
# 每 3 层出现道中 boss (领主级, 拥有独立机制与抗性档案)
# Boss 属性 = 同层普通怪物的倍数 (倍数随层数缓慢提高: 前期 Boss 较弱, 后期更强)
_BOSS_HP_MULT = 3.4            # 基础生命倍数
_BOSS_HP_PER_DEPTH = 0.16      # 每层增加的生命倍数
_BOSS_ATK_MULT = 0.95          # 基础攻击倍数
_BOSS_ATK_PER_DEPTH = 0.02     # 每层增加的攻击倍数
_BOSS_DF = 2
_BOSS_XP_MULT = 8
_BOSS_GOLD_MULT = 7


def boss_hp_mult(depth):
    return _BOSS_HP_MULT + _BOSS_HP_PER_DEPTH * depth


def boss_atk_mult(depth):
    return _BOSS_ATK_MULT + _BOSS_ATK_PER_DEPTH * depth


def _boss_hp(depth, mult=1.0):
    return max(1, int(round(depth_hp(depth) * mult)))


def _boss_atk(depth, mult=1.0):
    return max(1, int(round(depth_atk(depth) * mult)))


def _boss_xp(depth, mult=1.0):
    return max(1, int(round(depth_xp(depth) * mult)))


def _boss_spec(depth, name, outline, abilities, profile, extra=None):
    extra = dict(extra or {})
    hp_mult = boss_hp_mult(depth) * extra.pop('hp_scale', 1.0)
    atk_mult = boss_atk_mult(depth) * extra.pop('atk_scale', 1.0)
    spec = {
        'name': name, 'sym': outline[0], 'color': outline[1], 'base_depth': depth,
        'hp': _boss_hp(depth, hp_mult), 'atk': _boss_atk(depth, atk_mult),
        'df': _BOSS_DF + depth // 4, 'xp': _boss_xp(depth, _BOSS_XP_MULT),
        'gold': _boss_xp(depth, _BOSS_GOLD_MULT),
        'abilities': abilities, 'profile': profile,
        'enrage': (0.4, 30),
        'summons': [{'pct': 0.45, 'templates': [outline[2]], 'count': 1}],
    }
    spec.update(extra)
    return spec


# 道中 Boss 定义: (层数, 名称, (符号, 颜色, 召唤模板), 主动技能, 抗性档案, 额外配置)
_MID_BOSS_DEFS = [
    (3, '哥布林酋长', ('C', 'bright_green', '哥布林'),
     ['goblin_fury', 'crush'], 'balanced',
     {'desc': '哥布林部落的首领, 会召唤小弟并在残血时狂暴', 'drop_skill': 'race_goblin'}),
    (6, '石像鬼领主', ('L', 'cyan', '石像鬼'),
     ['crush'], 'anti_warrior',
     {'passive': {'dmg_reduce': 15, 'df': 2}, 'deathrattle': 'acid',
      'desc': '守护石殿的领主: 高闪避、暴击减免、重伤与再生, 克制近战物理',
      'drop_skill': 'race_gargoyle'}),
    (9, '深渊魔将', ('W', 'bright_red', '深渊恶魔'),
     ['curse', 'demon_rage', 'crush'], 'anti_mage',
     {'passive': {'lifesteal': 25},
      'desc': '深渊军团的前锋统领: 高魔免、元素抗性与魔法折射, 克制法术',
      'drop_skill': 'race_demon'}),
    (12, '暗影猎手', ('H', 'bright_magenta', '幽魂'),
     ['curse', 'hex'], 'anti_ranger',
     {'passive': {'crit': 15}, 'deathrattle': 'weaken',
      'desc': '游荡在暗影中的猎手: 远程高闪避与物理折射, 克制远程游侠',
      'drop_skill': 'race_shadow'}),
    (15, '腐沼巨魔酋长', ('T', 'green', '腐沼巨魔'),
     ['crush', 'mend'], 'anti_warrior',
     {'deathrattle': 'spawn',
      'desc': '腐沼的巨魔酋长: 惊人再生与重伤之力, 让近战无从下手',
      'drop_skill': 'race_troll'}),
    (18, '虚空术士', ('V', 'bright_blue', '暗影法师'),
     ['curse', 'mana_burn', 'demon_rage'], 'anti_mage',
     {'passive': {'dmg_reduce': 10},
      'desc': '操控虚空的术士: 魔法反射与魔法折射让法术反噬其身',
      'drop_skill': 'race_shadow'}),
    (21, '炼狱魔犬', ('B', 'red', '地狱犬'),
     ['gnaw', 'crush', 'demon_rage'], 'anti_ranger',
     {'passive': {'lifesteal': 20},
      'desc': '炼狱深处的魔犬: 远程攻击几乎无法命中, 物理伤害被折射削弱',
      'drop_skill': 'race_demon'}),
    (24, '魔化兽人战将', ('O', 'bright_yellow', '魔化兽人'),
     ['crush', 'hex', 'goblin_fury'], 'anti_warrior',
     {'deathrattle': 'bone_burst',
      'desc': '被魔气侵蚀的兽人战将: 越战越勇且难以吸血回复',
      'drop_skill': 'race_orc'}),
    (27, '深渊领主', ('D', 'bright_red', '深渊领主'),
     ['curse', 'demon_rage', 'crush'], 'anti_mage',
     {'deathrattle': 'spawn', 'passive': {'lifesteal': 20},
      'desc': '深渊领主: 法术在它面前会被折射与反射, 元素伤害也大打折扣',
      'drop_skill': 'race_demon'}),
]

# 三层以上的地图概率出现隐藏 boss (属性按深度曲线缩放, base_depth=4 为基准层)
HIDDEN_BOSS_CHANCE = 0.22
HIDDEN_BOSS_PROFILES = ['anti_warrior', 'anti_mage', 'anti_ranger']
_HIDDEN_BOSS_BASE = {'name': '幻影刺客', 'sym': 'P', 'color': 'bright_magenta', 'base_depth': 4,
                     'df': 3, 'abilities': ['crush'], 'passive': {'dodge': 15, 'crit': 15},
                     'enrage': (0.35, 20), 'summons': [], 'deathrattle': 'weaken',
                     'drop_skill': 'race_shadow', 'desc': '隐藏在暗处的刺客, 高闪避高暴击'}
# 最终 boss (第 30 层)
_FINAL_BOSS_BASE = {'name': '魔王', 'sym': 'D', 'color': 'bright_red', 'base_depth': MAX_DEPTH,
                    'df': 8, 'abilities': ['crush', 'curse', 'demon_rage', 'mana_burn'],
                    'passive': {'dmg_reduce': 15, 'lifesteal': 20}, 'profile': 'final',
                    'enrage': (0.5, 35),
                    'summons': [{'pct': 0.66, 'templates': ['深渊恶魔'], 'count': 2},
                                {'pct': 0.33, 'templates': ['暗影法师'], 'count': 2}],
                    'drop_skill': 'race_demon', 'desc': '地牢的统治者, 兼具多种抗性并会召唤大军'}


def build_bosses():
    """按当前成长常量生成 Boss 配置, 返回 (道中 boss 字典, 隐藏 boss, 最终 boss)。"""
    mid = {depth: _boss_spec(depth, name, outline, abilities, profile, extra)
           for (depth, name, outline, abilities, profile, extra) in _MID_BOSS_DEFS}
    hidden = dict(_HIDDEN_BOSS_BASE)
    hb = hidden['base_depth']
    hidden.update({'hp': _boss_hp(hb, boss_hp_mult(hb) * 0.8),
                   'atk': _boss_atk(hb, boss_atk_mult(hb) * 1.1),
                   'xp': _boss_xp(hb, _BOSS_XP_MULT), 'gold': _boss_xp(hb, _BOSS_GOLD_MULT)})
    final = dict(_FINAL_BOSS_BASE)
    fd = final['base_depth']
    final.update({'hp': _boss_hp(fd, boss_hp_mult(fd) * 1.35),
                  'atk': _boss_atk(fd, boss_atk_mult(fd) * 1.15),
                  'df': _BOSS_DF + fd // 4, 'xp': _boss_xp(fd, _BOSS_XP_MULT * 2),
                  'gold': _boss_xp(fd, _BOSS_GOLD_MULT * 2)})
    return mid, hidden, final


MID_BOSSES, HIDDEN_BOSS, FINAL_BOSS = build_bosses()
MID_BOSS_SPECS = [MID_BOSSES[d] for d in sorted(MID_BOSSES)]


def rebuild_bosses():
    """按当前怪物成长常量重建 Boss 配置 (数值调整 / 模拟调参用)。"""
    global MID_BOSSES, MID_BOSS_SPECS, HIDDEN_BOSS, FINAL_BOSS
    MID_BOSSES, HIDDEN_BOSS, FINAL_BOSS = build_bosses()
    MID_BOSS_SPECS = [MID_BOSSES[d] for d in sorted(MID_BOSSES)]
    return MID_BOSSES, HIDDEN_BOSS, FINAL_BOSS


def pick_template(rng, depth):
    """按深度挑选普通怪物模板 (Boss 不参与)。"""
    avail = [t for t in MONSTER_TEMPLATES if t[7] <= depth <= t[7] + 2 and t[7] < MAX_DEPTH]
    return rng.choice(avail)
