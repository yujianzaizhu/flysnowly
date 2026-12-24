# -*- coding: utf-8 -*-
"""装备系统: 随机生成、穿戴/替换、铸造升级、价格与展示。"""

from ..data.equipment import (AFFIX_POOL, EQUIP_NAMES, FORGE_BASE_COST, FORGE_LEVEL_BONUS,
                              QUALITIES, QUALITY_INFO, SLOTS, SLOT_LABELS, SLOT_MAIN_STATS,
                              TIERS, TIER_WEIGHTS)
from ..data.skills import describe_mods

# 用于价值评估的权重 (Bot 与界面展示用)
_SCORE_WEIGHTS = {
    'atk': 10, 'atk_pct': 2, 'df': 6, 'hp_pct': 2, 'max_mp': 1, 'crit': 2, 'crit_mult': 1,
    'dodge': 2, 'dmg_reduce': 2, 'spell_pct': 2, 'lifesteal_kill': 2, 'mp_regen': 2,
    'thorns': 1, 'execute': 1, 'hp_regen': 3, 'lifesteal_hit': 2, 'mana_shield': 1,
}


def scale_mods(base_mods, mult):
    return {k: (max(1, int(round(v * mult))) if v > 0 else v) for k, v in base_mods.items()}


def recalc(item):
    """按强化等级重新计算装备属性 (每级 +25%)。"""
    recalc_factor = 1 + FORGE_LEVEL_BONUS * item['level']
    item['mods'] = scale_mods(item['base_mods'], recalc_factor)


def _pick_tier(rng, depth):
    weights = TIER_WEIGHTS.get(min(10, max(1, depth)), TIER_WEIGHTS[10])
    tiers = list(weights)
    return rng.choices(tiers, weights=[weights[t] for t in tiers])[0]


def _pick_quality(rng, tier):
    t = TIERS[tier]
    return QUALITIES[rng.randint(t['qmin'], t['qmax'])][0]


def generate_equipment(rng, depth, tier=None, slot=None, exclude_names=()):
    """按深度生成一件随机装备; 所有可选名称都被占用时返回 None。"""
    exclude = set(exclude_names)
    t = tier or _pick_tier(rng, depth)
    slots = [slot] if slot else [s[0] for s in SLOTS]
    cands = [(s, n) for s in slots for n in EQUIP_NAMES[t][s] if n not in exclude]
    if not cands:
        for tt in TIERS:
            cands = [(s, n) for s in slots for n in EQUIP_NAMES[tt][s] if n not in exclude]
            if cands:
                t = tt
                break
    if not cands:
        return None
    s, name = rng.choice(cands)
    return _build(rng, t, s, name)


def _build(rng, tier, slot, name):
    t = TIERS[tier]
    quality = _pick_quality(rng, tier)
    mult = t['power'] * QUALITY_INFO[quality]['mult']

    base_mods = {}
    main = SLOT_MAIN_STATS[slot]
    for k, v in main.items():
        base_mods[k] = max(1, int(round(v * mult)))

    pool = [k for k in AFFIX_POOL if k not in main]
    affix_count = min(t['affixes'], len(pool))
    for k in rng.sample(pool, affix_count):
        base_mods[k] = base_mods.get(k, 0) + max(1, int(round(AFFIX_POOL[k] * mult)))

    item = {
        'kind': 'equipment', 'name': name, 'slot': slot, 'tier': tier, 'quality': quality,
        'level': 0, 'max_level': t['max_level'], 'base_mods': base_mods, 'mods': {},
    }
    recalc(item)
    return item


def price_of(item, depth):
    """商店售价: 等阶/品质/强化等级/深度 越高越贵。"""
    t = TIERS[item['tier']]
    q = QUALITY_INFO[item['quality']]
    base = t['price'] * q['price_mult'] * (1 + FORGE_LEVEL_BONUS * item['level'])
    return int(base) + depth * 6


def full_name(item):
    """完整名称, 例如: 铁剑 [白银·卓越] / 龙牙剑 [传说·完美 +2]。"""
    tier = TIERS[item['tier']]['name']
    quality = QUALITY_INFO[item['quality']]['name']
    plus = f' +{item["level"]}' if item['level'] else ''
    return f"{item['name']} [{tier}·{quality}{plus}]"


def mods_text(item):
    return describe_mods(item['mods'])


def item_score(item):
    return sum(_SCORE_WEIGHTS.get(k, 1) * v for k, v in item['mods'].items())


def owned_names(player):
    return {it['name'] for it in player.equipment.values()}


def _add_mods(player, mods, sign=1):
    for k, v in mods.items():
        player.mods[k] = player.mods.get(k, 0) + sign * v


def equip_item(player, item):
    """穿戴装备到对应部位 (同部位最多一件, 更换时移除旧装备属性); 返回被替换的旧装备。"""
    slot = item['slot']
    old = player.equipment.get(slot)
    if old is not None:
        _add_mods(player, old['mods'], -1)
        player.hp = min(player.hp, player.max_hp)
        player.mp = min(player.mp, player.max_mp)
    player.equipment[slot] = item
    _add_mods(player, item['mods'], +1)
    return old


def can_forge(item):
    return item['tier'] in FORGE_BASE_COST and item['level'] < item['max_level']


def forge_cost(item, depth):
    return FORGE_BASE_COST.get(item['tier'], 0) * (item['level'] + 1) + depth * 8


def apply_forge(player, item):
    """强化已穿戴的装备 +1 级 (不检查金币, 由调用方校验); 返回是否成功。"""
    if not can_forge(item):
        return False
    old_mods = dict(item['mods'])
    item['level'] += 1
    recalc(item)
    for eq in player.equipment.values():
        if eq is item:
            _add_mods(player, old_mods, -1)
            player.hp = min(player.hp, player.max_hp)
            player.mp = min(player.mp, player.max_mp)
            _add_mods(player, item['mods'], +1)
            break
    return True


def forgeable_items(player):
    """当前可铸造升级的已穿戴装备列表 (史诗/传说/神器, 未满级)。"""
    return [player.equipment[slot] for slot, _ in SLOTS
            if slot in player.equipment and can_forge(player.equipment[slot])]
