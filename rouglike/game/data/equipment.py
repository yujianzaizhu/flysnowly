# -*- coding: utf-8 -*-
"""装备数据表: 部位、等阶、品质、主属性与词缀池。

规则:
    - 6 个部位, 每个部位最多装备 1 件装备。
    - 等阶 (白银/黄金/史诗/传说/神器) 决定: 可出现的品质范围、附加词缀条数、可强化等级上限。
    - 品质 (普通/优良/卓越/完美/绝世) 决定数值倍率。
    - 史诗最多强化 +1, 传说最多 +3, 神器最多 +5 (在商店铸造升级)。
    - 同名装备唯一, 玩家只能拥有 1 件。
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
TIERS = {
    'silver': {'name': '白银', 'color': 'white', 'qmin': 0, 'qmax': 2, 'affixes': 1, 'power': 1.15,
               'max_level': 0, 'price': 28},
    'gold': {'name': '黄金', 'color': 'yellow', 'qmin': 0, 'qmax': 2, 'affixes': 2, 'power': 1.7,
             'max_level': 0, 'price': 85},
    'epic': {'name': '史诗', 'color': 'bright_magenta', 'qmin': 1, 'qmax': 3, 'affixes': 3, 'power': 2.5,
             'max_level': 1, 'price': 200},
    'legendary': {'name': '传说', 'color': 'bright_yellow', 'qmin': 1, 'qmax': 3, 'affixes': 4, 'power': 3.5,
                  'max_level': 3, 'price': 420},
    'god': {'name': '神器', 'color': 'bright_red', 'qmin': 2, 'qmax': 4, 'affixes': 5, 'power': 5.0,
            'max_level': 5, 'price': 850},
}

# 铸造升级 (史诗/传说/神器可升级, 每级属性 +25%)
FORGE_LEVEL_BONUS = 0.25
FORGE_BASE_COST = {'epic': 110, 'legendary': 200, 'god': 380}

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
AFFIX_POOL = {
    'atk': 1, 'df': 1, 'hp_pct': 3, 'max_mp': 5, 'crit': 3, 'crit_mult': 8,
    'dodge': 2, 'dmg_reduce': 3, 'spell_pct': 4, 'lifesteal_kill': 3,
    'mp_regen': 1, 'atk_pct': 3, 'thorns': 5, 'execute': 8, 'hp_regen': 1,
    'lifesteal_hit': 2, 'mana_shield': 3,
}

# 各等阶/部位可出现的装备名称 (同名唯一)
EQUIP_NAMES = {
    'silver': {
        'weapon': ['铁剑', '匕首', '短杖'],
        'helmet': ['皮帽', '铁盔'],
        'armor': ['布衣', '皮甲'],
        'pants': ['布裤', '皮护腿'],
        'shoes': ['草鞋', '皮靴'],
        'accessory': ['铜戒', '木项链'],
    },
    'gold': {
        'weapon': ['精钢剑', '锋利战斧', '符文法杖'],
        'helmet': ['精钢头盔', '猎手兜帽'],
        'armor': ['锁子甲', '硬皮甲'],
        'pants': ['铁护腿', '猎人长裤'],
        'shoes': ['铁靴', '轻便皮靴'],
        'accessory': ['银戒', '翡翠项链'],
    },
    'epic': {
        'weapon': ['暗影之刃', '雷霆战锤', '咒术权杖'],
        'helmet': ['暗影头冠', '秘银头盔'],
        'armor': ['暗影斗篷', '秘银胸甲'],
        'pants': ['暗影绑腿', '秘银护腿'],
        'shoes': ['暗影之靴', '秘银战靴'],
        'accessory': ['暗影吊坠', '秘银戒指'],
    },
    'legendary': {
        'weapon': ['龙牙剑', '死神镰刀', '天陨法杖'],
        'helmet': ['龙鳞头盔', '王者之冠'],
        'armor': ['龙鳞甲', '不朽战甲'],
        'pants': ['龙鳞护腿', '王者护腿'],
        'shoes': ['龙鳞战靴', '疾风之靴'],
        'accessory': ['龙眼吊坠', '王者之戒'],
    },
    'god': {
        'weapon': ['永恒之剑', '混沌之刃', '创世法杖'],
        'helmet': ['众神之冠', '永恒头冠'],
        'armor': ['神圣战袍', '创世铠甲'],
        'pants': ['永恒护腿', '创世战裙'],
        'shoes': ['虚空之靴', '神行战靴'],
        'accessory': ['命运之环', '神格项链'],
    },
}

# 各层商店出现各等阶装备的权重 (高层商店更强更贵)
TIER_WEIGHTS = {
    1: {'silver': 1.0},
    2: {'silver': 1.0},
    3: {'silver': 0.5, 'gold': 1.0},
    4: {'silver': 0.5, 'gold': 1.0},
    5: {'gold': 0.8, 'epic': 1.0},
    6: {'gold': 0.8, 'epic': 1.0},
    7: {'gold': 0.4, 'epic': 0.8, 'legendary': 1.0},
    8: {'gold': 0.4, 'epic': 0.8, 'legendary': 1.0},
    9: {'epic': 0.8, 'legendary': 0.9, 'god': 1.0},
    10: {'epic': 0.8, 'legendary': 0.9, 'god': 1.0},
}
