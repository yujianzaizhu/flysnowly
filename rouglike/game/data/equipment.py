# -*- coding: utf-8 -*-
"""装备数据表: 部位、等阶、品质、主属性与词缀池。

规则:
    - 6 个部位, 每个部位最多装备 1 件装备。
    - 等阶 (白银/黄金/秘银/耀金/紫晶/神器) 决定: 可出现的品质范围、附加词缀条数、可强化等级上限。
    - 品质 (普通/优良/卓越/完美/绝世) 决定数值倍率。
    - 秘银最多强化 +1, 耀金最多 +3, 紫晶最多 +5, 神器最多 +7 (在商店铸造升级)。
    - 同名装备唯一, 玩家只能拥有 1 件。
    - 神器 (holy) 为隐藏等阶: 固定 5000 金币; 每件额外提供 10 点全抗性与 10 点神力增幅,
      拥有英雄后缀, 且分「通用」与「限定职业」两种 (限定职业的神器只能由对应职业系穿戴);
      通关后神器后缀会改为玩家署名。
"""

# 部位: (id, 显示名)
SLOTS = [
    ('weapon', '武器'),
    ('helmet', '头盔'),
    ('armor', '衣服'),
    ('pants', '裤子'),
    ('shoes', '鞋子'),
    ('accessory', '饰品'),
]
SLOT_LABELS = dict(SLOTS)

# 品质: (id, 显示名, 颜色, 数值倍率, 价格倍率)
QUALITIES = [
    ('common', '普通', 'white', 1.0, 1.0),
    ('fine', '优良', 'bright_green', 1.25, 1.25),
    ('excellent', '卓越', 'bright_cyan', 1.5, 1.6),
    ('perfect', '完美', 'bright_magenta', 1.8, 2.0),
    ('transcendent', '绝世', 'bright_yellow', 2.2, 2.6),
]
QUALITY_INDEX = {q[0]: i for i, q in enumerate(QUALITIES)}
QUALITY_INFO = {q[0]: {'name': q[1], 'color': q[2], 'mult': q[3], 'price_mult': q[4]} for q in QUALITIES}

# 等阶: qmin/qmax 为可出现的品质下标区间; affixes 为附加词缀条数; max_level 为铸造升级上限
# 神器 (holy) 为隐藏等阶: 不在常规掉落/商店池中, 仅通过商店隐藏商品 (随层数 ≤2%, 10 层起)、
# Boss 掉落或副本掉落出现; 属性与可锻造层数都高于紫晶
# 神器分两级 (按品质): 普通/优良/卓越 = 低级神器, 完美/绝世 = 高级神器
TIERS = {
    'silver': {'name': '白银', 'color': 'white', 'qmin': 0, 'qmax': 2, 'affixes': 1, 'power': 1.15,
               'max_level': 0, 'price': 28},
    'gold': {'name': '黄金', 'color': 'yellow', 'qmin': 0, 'qmax': 2, 'affixes': 2, 'power': 1.7,
             'max_level': 0, 'price': 85},
    'epic': {'name': '秘银', 'color': 'bright_magenta', 'qmin': 1, 'qmax': 3, 'affixes': 3, 'power': 2.5,
             'max_level': 1, 'price': 200},
    'legendary': {'name': '耀金', 'color': 'bright_yellow', 'qmin': 1, 'qmax': 3, 'affixes': 4, 'power': 3.5,
                  'max_level': 3, 'price': 420},
    'god': {'name': '紫晶', 'color': 'bright_red', 'qmin': 2, 'qmax': 4, 'affixes': 5, 'power': 5.0,
            'max_level': 5, 'price': 850},
    'holy': {'name': '神器', 'color': 'bright_cyan', 'qmin': 0, 'qmax': 4, 'affixes': 6, 'power': 6.6,
             'max_level': 7, 'price': 5000, 'artifact': True},
}

# 铸造升级 (秘银 +1 / 耀金 +3 / 紫晶 +5 / 神器 +7, 每级属性 +25%)
FORGE_LEVEL_BONUS = 0.25
FORGE_BASE_COST = {'epic': 110, 'legendary': 200, 'god': 380, 'holy': 650}

# ---------------- 神器 (artifact): 固定 5000 金币, 全抗性 + 神力增幅, 英雄后缀 ----------------
ARTIFACT_TIER = 'holy'
ARTIFACT_PRICE = 5000                     # 神器固定售价 (不随层数/强化变化)
# 神器按品质分两级: 普通/优良/卓越 = 低级神器 (5 点), 完美/绝世 = 高级神器 (10 点)
ARTIFACT_LOW_MAX_QUALITY = 2              # 品质下标 <= 2 (卓越) → 低级神器
ARTIFACT_LOW_POINTS = 5                   # 低级神器: 全抗性 +5, 神力增幅 +5
ARTIFACT_HIGH_POINTS = 10                 # 高级神器: 全抗性 +10, 神力增幅 +10
ARTIFACT_ALL_RES = ARTIFACT_HIGH_POINTS   # 兼容旧常量 (高级神器的全抗性点数)
ARTIFACT_DIVINE_AMP = ARTIFACT_HIGH_POINTS  # 兼容旧常量 (高级神器的神力增幅点数)
ARTIFACT_MIN_DEPTH_LOW = 10               # 10 层及以上才会掉落 / 商店刷新低级神器
ARTIFACT_MIN_DEPTH_HIGH = 20              # 20 层及以上才会掉落 / 商店刷新高级神器
ARTIFACT_SUFFIXES = ('赫尔墨斯', '阿喀琉斯', '阿尔忒弥斯', '赫拉克勒斯', '珀尔修斯',
                     '奥德修斯', '忒修斯', '伊阿宋', '阿特拉斯', '普罗米修斯')
ARTIFACT_DEFAULT_NAME = '无名冒险者'      # 通关后神器后缀改为玩家署名 (留空时使用)
# 限定职业的神器: 只能由对应职业系穿戴 (通用神器无此限制)
ARTIFACT_CLASS_LABELS = {'warrior': '战士', 'mage': '法师', 'ranger': '游侠'}
ARTIFACT_CLASS_CHOICES = tuple(ARTIFACT_CLASS_LABELS)
ARTIFACT_CLASS_LIMIT_CHANCE = 0.5         # 生成神器时成为「限定职业」的概率 (其余为通用)
# 不随强化等级缩放的神器属性
FLAT_MOD_KEYS = ('all_res', 'divine_amp')

# ---------------- 神化-献祭 (消耗一件神器换取永久奖励) ----------------
# 低级神器: 随机属性 +15, 永久全抗性 +2, 神力增幅 +2, 一个技能 +5 级; 高级神器: +30 / +5 / +5 / 技能直接满级
SACRIFICE_LOW = {'attr': 15, 'res': 2, 'amp': 2, 'skill_levels': 5}
SACRIFICE_HIGH = {'attr': 30, 'res': 5, 'amp': 5, 'skill_levels': 'max'}

# 各部位主属性 (白银·普通 基准值, 实际数值 = 基准 × 等阶强度 × 品质倍率 × 强化倍率)
SLOT_MAIN_STATS = {
    'weapon': {'atk': 5},
    'helmet': {'df': 3},
    'armor': {'hp_pct': 6},
    'pants': {'hp_pct': 5},
    'shoes': {'dodge': 2},
    'accessory': {'crit': 3},
}

# 附加词缀池 (白银·普通 基准值)
# 回血/回蓝类词缀 (hp_regen / mp_regen / lifesteal_* / mp_on_kill_pct) 数值为调整前的 0.2 倍左右
REGEN_SCALE = 0.2
# 注意: 魔力护盾 (mana_shield) 只来自法师技能「魔力护盾 / 奥术之躯」, 不进入装备词缀池
AFFIX_POOL = {
    'atk': 1, 'df': 1, 'hp_pct': 3, 'max_mp': 5, 'crit': 3, 'crit_mult': 6,
    'dodge': 2, 'dmg_reduce': 3, 'spell_pct': 4, 'lifesteal_kill': 3 * REGEN_SCALE,
    'mp_regen': 1 * REGEN_SCALE, 'atk_pct': 3, 'thorns': 5, 'execute': 8,
    'hp_regen': 1 * REGEN_SCALE, 'lifesteal_hit': 2 * REGEN_SCALE,
    # 属性词缀 (力量/敏捷/智力, 生成时再乘以 ATTR_AFFIX_SCALE) 与 法伤 / 技能暴击 / 命中
    'strength': 1, 'dexterity': 1, 'intellect': 1, 'magic': 1, 'skill_crit': 2, 'hit': 2,
}
# 装备属性随机浮动: 每次生成时整体强度与单条词缀都有随机浮动 (同一件装备不再固定)
ITEM_ROLL_RANGE = (0.86, 1.14)       # 整体属性浮动
AFFIX_ROLL_RANGE = (0.85, 1.2)       # 单条词缀浮动
# 属性词缀的缩放系数 (属性是强数值, 只取一半)
ATTR_AFFIX_SCALE = 0.5
ATTR_MOD_KEYS = ('strength', 'dexterity', 'intellect')
# 百分比类词缀 (暴击/暴伤/闪避/减伤/攻防血百分比/法术伤害等) 的成长系数:
# 只按等阶/品质倍率的很小一部分线性增长, 否则高层神器会把百分比堆到几百 %
PCT_AFFIX_GROWTH = 0.13

# ---------------- 装备属性需求 ----------------
# 越高等阶/品质/铸造等级的装备对主属性要求越高; 不同种类的武器要求不同的属性
TIER_REQ = {'silver': 3, 'gold': 6, 'epic': 10, 'legendary': 15, 'god': 22, 'holy': 30}
QUALITY_REQ_BONUS = {'common': 0, 'fine': 1, 'excellent': 2, 'perfect': 3, 'transcendent': 5}
FORGE_REQ_PER_LEVEL = 1
# 非武器装备: 防具偏力量/敏捷, 饰品偏智力
SLOT_REQ_ATTR = {
    'helmet': 'strength', 'armor': 'strength',
    'pants': 'dexterity', 'shoes': 'dexterity',
    'accessory': 'intellect',
}
# 武器: 按名称关键字决定要求的属性 (法杖类→智力, 匕首/刃/镰刀→敏捷, 剑/斧/锤→力量)
WEAPON_ATTR_RULES = [
    (('法杖', '权杖', '短杖'), 'intellect'),
    (('匕首', '之刃', '镰刀'), 'dexterity'),
    (('剑', '斧', '锤', '刀'), 'strength'),
]
# 少数名称与默认规则冲突时的显式覆盖 (套装武器 / 圣阶武器等)
WEAPON_NAME_ATTR = {
    '炎龙之刃': 'strength', '磐石战锤': 'strength',
    '疾风之刃': 'dexterity', '夜影之刃': 'dexterity',
    '奥术法杖': 'intellect',
    '圣光之剑': 'strength', '圣裁之刃': 'strength', '圣域战锤': 'strength',
    '圣言法杖': 'intellect', '创世权杖': 'intellect', '圣祈匕首': 'dexterity',
}


def req_attr_for(slot, name):
    """该装备要求的主属性种类 (武器按武器种类, 防具/饰品按部位)。"""
    if slot == 'weapon':
        if name in WEAPON_NAME_ATTR:
            return WEAPON_NAME_ATTR[name]
        for keys, attr in WEAPON_ATTR_RULES:
            if any(k in name for k in keys):
                return attr
        return 'strength'
    return SLOT_REQ_ATTR.get(slot, 'strength')


def req_value(tier, quality, level=0):
    """属性需求数值: 等阶 + 品质加成 + 每级铸造 +1。"""
    return TIER_REQ.get(tier, 3) + QUALITY_REQ_BONUS.get(quality, 0) + FORGE_REQ_PER_LEVEL * level

# 商店价格随层数上涨 (前中期平缓, 深层快速上涨, 让高层金币始终有用途):
#   装备价 = 基础价 × (1 + PRICE_DEPTH_RATE × (层数 - PRICE_DEPTH_START)²) + PRICE_DEPTH_FLAT × 层数
# 例: 10 层约 1.05 倍, 15 层约 1.6 倍, 20 层约 2.4 倍, 23 层约 3.2 倍, 30 层约 5.8 倍
PRICE_DEPTH_START = 8
PRICE_DEPTH_RATE = 0.012
PRICE_DEPTH_FLAT = 4

# 各等阶/部位可出现的装备名称 (同名唯一; 名称越多, 商店/掉落的装备种类越丰富)
EQUIP_NAMES = {
    'silver': {
        'weapon': ['铁剑', '匕首', '短杖', '木杖', '短刀', '铁锄'],
        'helmet': ['皮帽', '铁盔', '布头巾'],
        'armor': ['布衣', '皮甲', '麻布长袍'],
        'pants': ['布裤', '皮护腿', '麻布短裤'],
        'shoes': ['草鞋', '皮靴', '布鞋'],
        'accessory': ['铜戒', '木项链', '石坠'],
    },
    'gold': {
        'weapon': ['精钢剑', '锋利战斧', '符文法杖', '象牙短杖', '淬毒匕首', '骑士长刀'],
        'helmet': ['精钢头盔', '猎手兜帽', '铁面盔'],
        'armor': ['锁子甲', '硬皮甲', '鳞片胸甲'],
        'pants': ['铁护腿', '猎人长裤', '锁甲护腿'],
        'shoes': ['铁靴', '轻便皮靴', '旅者长靴'],
        'accessory': ['银戒', '翡翠项链', '琥珀吊坠'],
    },
    'epic': {
        'weapon': ['暗影之刃', '雷霆战锤', '咒术权杖', '寒霜短杖', '幽影匕首', '裂地战斧'],
        'helmet': ['暗影头冠', '秘银头盔', '巫师尖帽'],
        'armor': ['暗影斗篷', '秘银胸甲', '符文长袍'],
        'pants': ['暗影绑腿', '秘银护腿', '法术长裤'],
        'shoes': ['暗影之靴', '秘银战靴', '风语便鞋'],
        'accessory': ['暗影吊坠', '秘银戒指', '星辰项链'],
    },
    'legendary': {
        'weapon': ['龙牙剑', '死神镰刀', '天陨法杖', '苍穹权杖', '炎狱战斧', '裂空匕首'],
        'helmet': ['龙鳞头盔', '王者之冠', '圣殿头冠'],
        'armor': ['龙鳞甲', '不朽战甲', '龙纹长袍'],
        'pants': ['龙鳞护腿', '王者护腿', '圣殿护腿'],
        'shoes': ['龙鳞战靴', '疾风之靴', '王者之靴'],
        'accessory': ['龙眼吊坠', '王者之戒', '圣龙勋章'],
    },
    'god': {
        'weapon': ['永恒之剑', '混沌之刃', '创世法杖', '审判战锤', '湮灭法杖', '弑神匕首'],
        'helmet': ['众神之冠', '永恒头冠', '创世面具'],
        'armor': ['神圣战袍', '创世铠甲', '永恒法袍'],
        'pants': ['永恒护腿', '创世战裙', '神圣护腿'],
        'shoes': ['虚空之靴', '神行战靴', '创世之靴'],
        'accessory': ['命运之环', '神格项链', '永恒印记'],
    },
    # 神器 (隐藏等阶): 不在常规商店/掉落池中 (商店隐藏商品 / 20 层以上 Boss / 副本掉落)
    'holy': {
        'weapon': ['圣光之剑', '圣裁之刃', '圣言法杖', '创世权杖', '圣域战锤', '圣祈匕首'],
        'helmet': ['圣光王冠', '圣域头冠'],
        'armor': ['圣光战甲', '天启圣袍'],
        'pants': ['圣光护腿', '圣域战裙'],
        'shoes': ['圣光战靴', '天行圣履'],
        'accessory': ['圣光圣徽', '永恒圣契'],
    },
}

# 各层商店出现各等阶装备的权重 (高层商店更强更贵)
# 套装: 每套 5 件 (武器/头盔/衣服/裤子/鞋子), 集齐 2 / 4 / 5 件获得额外加成
# bonus2 / bonus4 为属性加成, bonus5 为特殊效果 (effect5 为效果说明)
# 注: 回血/回蓝类数值 (hp_regen / mp_regen / hp_regen_pct / mp_on_kill_pct / lifesteal_*)
#     已按 REGEN_SCALE (0.2) 下调
SETS = {
    'flame': {
        'name': '炎龙', 'color': 'bright_red',
        'pieces': {'weapon': '炎龙之刃', 'helmet': '炎龙战盔', 'armor': '炎龙胸甲',
                   'pants': '炎龙护腿', 'shoes': '炎龙战靴'},
        'bonus2': {'atk_pct': 8},
        'bonus4': {'crit_mult': 16, 'crit': 4},
        'bonus5': {'burn_chance': 35},
        'effect5': '攻击附带灼烧: 35% 概率点燃目标 3 回合 (每回合 15% 攻击力)',
    },
    'rock': {
        'name': '磐石', 'color': 'yellow',
        'pieces': {'weapon': '磐石战锤', 'helmet': '磐石头盔', 'armor': '磐石胸甲',
                   'pants': '磐石护腿', 'shoes': '磐石战靴'},
        'bonus2': {'hp_pct': 12},
        'bonus4': {'dmg_reduce': 10, 'df_pct': 15},
        'bonus5': {'hp_regen_pct': 4 * REGEN_SCALE},
        'effect5': '不灭之躯: 每回合回复 0.8% 最大生命',
    },
    'gale': {
        'name': '疾风', 'color': 'bright_green',
        'pieces': {'weapon': '疾风之刃', 'helmet': '疾风兜帽', 'armor': '疾风轻甲',
                   'pants': '疾风长裤', 'shoes': '疾风战靴'},
        'bonus2': {'dodge': 8},
        'bonus4': {'atk_pct': 10, 'crit': 4},
        'bonus5': {'combo_chance': 30},
        'effect5': '连击: 30% 概率追加一次 50% 伤害的攻击',
    },
    'arcane': {
        'name': '奥术', 'color': 'bright_blue',
        'pieces': {'weapon': '奥术法杖', 'helmet': '奥术头冠', 'armor': '奥术长袍',
                   'pants': '奥术护腿', 'shoes': '奥术便鞋'},
        'bonus2': {'spell_pct': 15},
        'bonus4': {'mp_pct': 20, 'mp_regen': 2 * REGEN_SCALE},
        'bonus5': {'mp_on_kill_pct': 5 * REGEN_SCALE},
        'effect5': '魔力回响: 击杀怪物回复 1% 最大法力',
    },
    'night': {
        'name': '夜影', 'color': 'bright_magenta',
        'pieces': {'weapon': '夜影之刃', 'helmet': '夜影面具', 'armor': '夜影斗篷',
                   'pants': '夜影护腿', 'shoes': '夜影之靴'},
        'bonus2': {'crit': 6, 'lifesteal_hit': 3 * REGEN_SCALE},
        'bonus4': {'dodge': 10, 'execute': 20},
        'bonus5': {'revive_once': 1},
        'effect5': '暗影不灭: 每层首次受到致命伤害时复活并回复 30% 生命',
    },
}
# 套装部件名 -> 套装 id
SET_BY_NAME = {name: sid for sid, s in SETS.items() for name in s['pieces'].values()}
SET_PIECE_CHANCE = 0.28   # 生成装备时成为套装部件的概率

# 各层商店出现各等阶装备的权重 (高层商店更强更贵)
# 键为深度区间起点: 取 <= 当前层数的最大键
TIER_WEIGHTS = {
    1: {'silver': 1.0},
    2: {'silver': 1.0},
    3: {'silver': 0.5, 'gold': 1.0},
    4: {'silver': 0.3, 'gold': 1.0},
    5: {'gold': 0.8, 'epic': 1.0},
    6: {'gold': 0.6, 'epic': 1.0},
    7: {'gold': 0.4, 'epic': 0.8, 'legendary': 1.0},
    8: {'gold': 0.4, 'epic': 0.8, 'legendary': 1.0},
    9: {'epic': 0.8, 'legendary': 0.9, 'god': 1.0},
    10: {'epic': 0.7, 'legendary': 0.9, 'god': 1.0},
    12: {'epic': 0.6, 'legendary': 1.0, 'god': 0.8},
    15: {'epic': 0.4, 'legendary': 0.8, 'god': 1.0},
    18: {'epic': 0.3, 'legendary': 0.7, 'god': 1.0},
    21: {'legendary': 0.5, 'god': 1.0},
    24: {'legendary': 0.4, 'god': 1.0},
    27: {'legendary': 0.3, 'god': 1.0},
    30: {'legendary': 0.25, 'god': 1.0},
}
