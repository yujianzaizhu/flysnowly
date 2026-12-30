# -*- coding: utf-8 -*-
"""属性系统: 力量 / 敏捷 / 智力 与派生属性系数。

派生属性 = Σ 属性 × 系数 (不同职业系别采用不同比例系数):
    - 生命与力量强相关 (战士最明显), 法力与智力强相关 (法师最明显)
    - 防御与敏捷强相关、力量弱相关
    - 战士攻击与力量强相关; 游侠攻击与敏捷强相关; 法师攻击与力量、敏捷相关
    - 法伤 (法术强度) 与智力强相关
    - 暴击率主看敏捷 (法师也可由智力获得), 闪避主看敏捷
    - 命中率由主属性提供 (战士看力量, 游侠看敏捷, 法师看智力), 用于对抗怪物的闪避
"""

ATTRS = [
    ('strength', '力量'),
    ('dexterity', '敏捷'),
    ('intellect', '智力'),
]
ATTR_IDS = [a[0] for a in ATTRS]
ATTR_LABELS = dict(ATTRS)

# 派生属性: (id, 显示名)
DERIVED = [
    ('hp', '生命'),
    ('mp', '法力'),
    ('atk', '攻击'),
    ('magic', '法伤'),
    ('df', '防御'),
    ('crit', '暴击'),
    ('dodge', '闪避'),
    ('hit', '命中'),
]
DERIVED_LABELS = dict(DERIVED)

# 职业系别 -> 派生属性系数
# 基础等级 1 时属性为 (4, 4, 4), 各系别的初始数值大致为旧版的水平
ATTR_COEF = {
    'generic': {
        'hp':    {'strength': 8, 'dexterity': 1, 'intellect': 1},
        'mp':    {'strength': 1, 'dexterity': 1, 'intellect': 6},
        'atk':   {'strength': 1.2, 'dexterity': 1.0, 'intellect': 0.2},
        'magic': {'strength': 0.2, 'dexterity': 0.3, 'intellect': 1.2},
        'df':    {'strength': 0.3, 'dexterity': 0.5, 'intellect': 0.1},
        'crit':  {'strength': 0.0, 'dexterity': 0.3, 'intellect': 0.1},
        'dodge': {'strength': 0.0, 'dexterity': 0.5, 'intellect': 0.0},
        'hit':   {'strength': 0.15, 'dexterity': 0.35, 'intellect': 0.15},
    },
    'warrior': {
        'hp':    {'strength': 11, 'dexterity': 1, 'intellect': 1},
        'mp':    {'strength': 1, 'dexterity': 1, 'intellect': 4},
        'atk':   {'strength': 2.5, 'dexterity': 0.3, 'intellect': 0.0},
        'magic': {'strength': 0.1, 'dexterity': 0.1, 'intellect': 1.0},
        'df':    {'strength': 0.7, 'dexterity': 0.8, 'intellect': 0.1},
        'crit':  {'strength': 0.05, 'dexterity': 0.35, 'intellect': 0.0},
        'dodge': {'strength': 0.0, 'dexterity': 0.4, 'intellect': 0.0},
        'hit':   {'strength': 0.5, 'dexterity': 0.15, 'intellect': 0.0},
    },
    'ranger': {
        'hp':    {'strength': 8, 'dexterity': 2, 'intellect': 1},
        'mp':    {'strength': 1, 'dexterity': 2, 'intellect': 6},
        'atk':   {'strength': 0.4, 'dexterity': 2.0, 'intellect': 0.0},
        'magic': {'strength': 0.1, 'dexterity': 0.3, 'intellect': 1.1},
        'df':    {'strength': 0.2, 'dexterity': 1.1, 'intellect': 0.1},
        'crit':  {'strength': 0.0, 'dexterity': 0.45, 'intellect': 0.05},
        'dodge': {'strength': 0.0, 'dexterity': 0.6, 'intellect': 0.0},
        'hit':   {'strength': 0.1, 'dexterity': 0.55, 'intellect': 0.05},
    },
    'mage': {
        'hp':    {'strength': 6, 'dexterity': 1, 'intellect': 2.2},
        'mp':    {'strength': 1, 'dexterity': 1, 'intellect': 8},
        'atk':   {'strength': 0.6, 'dexterity': 0.6, 'intellect': 0.2},
        'magic': {'strength': 0.1, 'dexterity': 0.1, 'intellect': 2.05},
        'df':    {'strength': 0.2, 'dexterity': 0.7, 'intellect': 0.4},
        'crit':  {'strength': 0.0, 'dexterity': 0.2, 'intellect': 0.25},
        'dodge': {'strength': 0.0, 'dexterity': 0.6, 'intellect': 0.1},
        'hit':   {'strength': 0.0, 'dexterity': 0.15, 'intellect': 0.5},
    },
}

# 普通升级: 随机提升 2 项属性, 每项 +1~2 点
NORMAL_LEVEL_ATTR_PICKS = 2
NORMAL_LEVEL_ATTR_MIN = 1
NORMAL_LEVEL_ATTR_MAX = 2
# 转职后普通升级的属性点随机概率更偏向主属性 (按基础系别)
PRIMARY_ATTR = {'warrior': 'strength', 'ranger': 'dexterity', 'mage': 'intellect'}
PRIMARY_ATTR_WEIGHT = 5     # 主属性被抽中的权重
OTHER_ATTR_WEIGHT = 2       # 其他属性权重 (未转职时三者等权)
PRIMARY_ATTR_MAX_BONUS = 1  # 主属性加成额外 +0~1 点
# 关键等级 (转职): 全属性提升并回满状态
KEY_LEVEL_ATTR_GAIN = {'strength': 2, 'dexterity': 2, 'intellect': 2}
# 初始属性
START_ATTRS = {'strength': 4, 'dexterity': 4, 'intellect': 4}

# 转职赠送的视野加成 (所有职业 +50%, 法师 +100%)
PROMOTION_FOV_PCT = {'warrior': 50, 'ranger': 50, 'mage': 100, 'generic': 50}

# 基础攻击: 攻击距离与伤害类型 (与转职前相同: 战士 1 格近战)
BASIC_ATTACK = {
    'generic': {'range': 1, 'dmg_type': 'physical'},
    'warrior': {'range': 1, 'dmg_type': 'physical'},
    'ranger': {'range': 4, 'dmg_type': 'physical'},
    'mage': {'range': 3, 'dmg_type': 'magic'},
}


def coef(lineage):
    """该系别的属性系数表 (未知系别回退到 generic)。"""
    return ATTR_COEF.get(lineage) or ATTR_COEF['generic']


def derive(attrs, lineage='generic'):
    """按属性与系别系数计算派生属性 (未取整, 供 Player 属性使用)。

    attrs 为 {'strength': x, 'dexterity': y, 'intellect': z}。
    """
    table = coef(lineage)
    out = {}
    for key in table:
        row = table[key]
        out[key] = sum(attrs.get(a, 0) * row[a] for a in row)
    return out
