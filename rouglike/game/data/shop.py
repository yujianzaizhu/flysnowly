# -*- coding: utf-8 -*-
"""商店消耗品数据表 (装备定义见 data/equipment.py)。

消耗品分四类:
    - 治疗 / 法力药水 (即时回复): 'potion' / 'mana'
    - 永久属性药剂 (低级 / 中级 / 高级): 力量 / 敏捷 / 智力 / 生命 / 法力上限
    - 增益药剂 (临时状态, 持续 POTION_BUFF_TURNS 回合): 闪避 / 暴击 / 狂暴 / 铁壁
    - 隐藏药剂 (商店极小概率出现): 神恩药剂 (永久全属性与生命/法力提升)
"""

from ..config import POTION_BUFF_TURNS

# ---------------- 永久属性药剂: 低级 / 中级 / 高级 ----------------

ELIXIR_TIERS = [
    ('low', '低级', 1, 1.0),
    ('mid', '中级', 2, 2.2),
    ('high', '高级', 3, 4.6),
]
# (加成字段, 显示名, 低级数值, 低级基础价格)
ELIXIR_BASES = [
    ('strength', '力量', 1, 44),
    ('dexterity', '敏捷', 1, 44),
    ('intellect', '智力', 1, 44),
    ('hp', '生命', 12, 30),
    ('max_mp', '法力', 10, 26),
]

ELIXIR_STAT_LABELS = {
    'hp': '生命',
    'strength': '力量',
    'dexterity': '敏捷',
    'intellect': '智力',
    'max_mp': '法力',
}

ELIXIRS = []
for _tier, _tier_label, _mult, _price_mult in ELIXIR_TIERS:
    for _stat, _label, _base_val, _base_price in ELIXIR_BASES:
        _value = _base_val * _mult
        ELIXIRS.append({
            'id': f'elixir_{_tier}_{_stat}', 'kind': 'elixir',
            'name': f'{_tier_label}{_label}药剂', 'tier': _tier, 'tier_label': _tier_label,
            'stat': _stat, 'value': _value,
            'price': int(round(_base_price * _price_mult)),
            'desc': f'永久 {_label} +{_value}',
        })
ELIXIR_BY_ID = {e['id']: e for e in ELIXIRS}
ELIXIR_BY_TIER = {t: [e for e in ELIXIRS if e['tier'] == t] for t, _l, _m, _p in ELIXIR_TIERS}

# ---------------- 增益药剂 (临时状态) ----------------

BUFF_POTIONS = {
    'potion_dodge': {'name': '闪避药剂', 'kind': 'buff_potion', 'mods': {'dodge': 20},
                     'turns': POTION_BUFF_TURNS, 'price': 55,
                     'desc': f'闪避率 +20%, 持续 {POTION_BUFF_TURNS} 回合'},
    'potion_crit': {'name': '暴击药剂', 'kind': 'buff_potion', 'mods': {'crit': 12, 'crit_mult': 20},
                    'turns': POTION_BUFF_TURNS, 'price': 62,
                    'desc': f'暴击率 +12%, 暴击伤害 +20%, 持续 {POTION_BUFF_TURNS} 回合'},
    'potion_atk': {'name': '狂暴药剂', 'kind': 'buff_potion', 'mods': {'atk_pct': 20},
                   'turns': POTION_BUFF_TURNS, 'price': 56,
                   'desc': f'攻击 +20%, 持续 {POTION_BUFF_TURNS} 回合'},
    'potion_guard': {'name': '铁壁药剂', 'kind': 'buff_potion', 'mods': {'dmg_reduce': 20},
                     'turns': POTION_BUFF_TURNS, 'price': 56,
                     'desc': f'受到伤害 -20%, 持续 {POTION_BUFF_TURNS} 回合'},
}
BUFF_POTION_KEYS = {'potion_dodge': 'g', 'potion_crit': 'f', 'potion_atk': 't',
                    'potion_guard': 'v'}

# ---------------- 隐藏药剂 (商店极小概率出现) ----------------

HIDDEN_POTIONS = {
    'potion_divine': {
        'name': '神恩药剂', 'kind': 'hidden_potion', 'price': 600, 'hidden': True,
        'stats': {'strength': 2, 'dexterity': 2, 'intellect': 2, 'hp': 20, 'max_mp': 20},
        'desc': '永久 全属性 +2, 生命 +20, 法力 +20 (隐藏药剂)',
    },
}

# ---------------- 消耗品总表: id -> 定义 (含基础药水) ----------------

CONSUMABLES = {
    'potion': {'name': '治疗药水', 'kind': 'potion', 'price': 12, 'desc': '恢复 50% 最大生命',
               'icon': '!'},
    'mana': {'name': '法力药水', 'kind': 'mana', 'price': 10, 'desc': '恢复 60% 最大法力',
             'icon': '?'},
}
for _e in ELIXIRS:
    CONSUMABLES[_e['id']] = {
        'name': _e['name'], 'kind': 'elixir', 'price': _e['price'], 'desc': _e['desc'],
        'stat': _e['stat'], 'value': _e['value'], 'icon': '!',
    }
for _pid, _p in BUFF_POTIONS.items():
    CONSUMABLES[_pid] = dict(_p, icon='!')
for _pid, _p in HIDDEN_POTIONS.items():
    CONSUMABLES[_pid] = dict(_p, icon='!')

CONSUMABLE_LABELS = {cid: info['name'] for cid, info in CONSUMABLES.items()}

# ---------------- 怪物掉落消耗品 ----------------
# 头领及以上的怪物在低层仍会掉落红/蓝药水; 深层改为掉落属性药剂 (低级/中级/高级) 与增益药剂
DIRECT_POTION_MAX_DEPTH = 7
ELIXIR_DROP_TIER_DEPTHS = (('low', 8), ('mid', 12), ('high', 22))


def drop_consumable_id(rng, depth):
    """头领及以上怪物掉落的消耗品 id (深层不再掉红/蓝药水)。"""
    if depth <= DIRECT_POTION_MAX_DEPTH:
        return 'potion' if rng.random() < 0.65 else 'mana'
    if rng.random() < 0.55:
        tier = 'low'
        for t, min_depth in ELIXIR_DROP_TIER_DEPTHS:
            if depth >= min_depth:
                tier = t
        return rng.choice(ELIXIR_BY_TIER[tier])['id']
    return rng.choice(list(BUFF_POTIONS))
