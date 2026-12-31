# -*- coding: utf-8 -*-
"""装备系统: 随机生成、穿戴/替换、铸造升级、价格与展示。"""

from ..data.attributes import ATTR_LABELS
from ..data.equipment import (AFFIX_POOL, AFFIX_ROLL_RANGE, ATTR_AFFIX_SCALE, ATTR_MOD_KEYS,
                              EQUIP_NAMES, FORGE_BASE_COST, FORGE_LEVEL_BONUS, ITEM_ROLL_RANGE,
                              PCT_AFFIX_GROWTH, PRICE_DEPTH_FLAT, PRICE_DEPTH_RATE,
                              PRICE_DEPTH_START, QUALITIES, QUALITY_INFO, SETS, SET_BY_NAME,
                              SET_PIECE_CHANCE, SLOTS, SLOT_LABELS, SLOT_MAIN_STATS, TIERS,
                              TIER_WEIGHTS, req_attr_for, req_value)
from ..data.skills import FLOAT_MODS, MOD_LABELS, PCT_MODS, describe_mods, fmt_num

# 用于价值评估的权重 (Bot 与界面展示用)
_SCORE_WEIGHTS = {
    'atk': 10, 'atk_pct': 3, 'df': 6, 'df_pct': 2, 'hp_pct': 5, 'max_mp': 1, 'mp_pct': 1,
    'crit': 3, 'crit_mult': 1.2, 'dodge': 3, 'dmg_reduce': 4, 'spell_pct': 3,
    'lifesteal_kill': 2, 'mp_regen': 2, 'thorns': 1, 'execute': 1, 'hp_regen': 3,
    'lifesteal_hit': 2, 'strength': 12, 'dexterity': 12, 'intellect': 12,
    'magic': 8, 'hp': 1, 'skill_crit': 3, 'hit': 8,
}
# 小数型词缀 (回血/回蓝类): 缩放后保留 2 位小数, 不强制取整为 1
_SMALL_MOD_KEYS = FLOAT_MODS
# 百分比类词缀: 成长被 PCT_AFFIX_GROWTH 压平, 避免高层装备把百分比堆到几百
_PCT_AFFIX_KEYS = PCT_MODS


def _apply_scale(key, value, factor):
    if key in _SMALL_MOD_KEYS:
        return max(0.01, round(value * factor, 2))
    return max(1, int(round(value * factor)))


def _affix_factor(key, mult):
    """词缀缩放系数: 百分比词缀只取倍率的一部分增长, 属性词缀减半, 其余线性。"""
    if key in _PCT_AFFIX_KEYS:
        return 1 + (mult - 1) * PCT_AFFIX_GROWTH
    if key in ATTR_MOD_KEYS:
        return mult * ATTR_AFFIX_SCALE
    return mult


def scale_mods(base_mods, mult):
    return {k: (_apply_scale(k, v, mult) if v > 0 else v) for k, v in base_mods.items()}


def recalc(item):
    """按强化等级重新计算装备属性 (每级 +25%) 与属性需求。"""
    recalc_factor = 1 + FORGE_LEVEL_BONUS * item['level']
    item['mods'] = scale_mods(item['base_mods'], recalc_factor)
    attr = req_attr_for(item['slot'], item['name'])
    item['req'] = {attr: req_value(item['tier'], item['quality'], item['level'])}


def req_of(item):
    """装备的属性需求 {属性名: 数值}。"""
    if not item:
        return {}
    return item.get('req', {})


def req_text(item):
    """属性需求文本, 例如 '力量 12'。"""
    return ', '.join(f'{ATTR_LABELS.get(a, a)} {v}' for a, v in req_of(item).items())


def requirement_failure(player, item):
    """穿戴该装备的属性条件; 满足返回 None, 否则返回不足说明。"""
    for attr, need in req_of(item).items():
        have = player.attr(attr)
        if have < need:
            return f'{ATTR_LABELS.get(attr, attr)}不足: 需要 {need} (当前 {have})'
    return None


def can_equip(player, item):
    return requirement_failure(player, item) is None


def _pick_tier(rng, depth):
    keys = sorted(TIER_WEIGHTS)
    band = max(k for k in keys if k <= max(1, depth))
    weights = TIER_WEIGHTS[band]
    tiers = list(weights)
    return rng.choices(tiers, weights=[weights[t] for t in tiers])[0]


def _pick_quality(rng, tier):
    t = TIERS[tier]
    return QUALITIES[rng.randint(t['qmin'], t['qmax'])][0]


def generate_equipment(rng, depth, tier=None, slot=None, exclude_names=()):
    """按深度生成一件随机装备; 所有可选名称都被占用时返回 None。

    小概率生成套装部件 (名字属于某个套装, 穿戴 2/4/5 件触发套装效果)。
    """
    exclude = set(exclude_names)
    t = tier or _pick_tier(rng, depth)
    slots = [slot] if slot else [s[0] for s in SLOTS]
    if rng.random() < SET_PIECE_CHANCE:
        set_cands = [(sid, sl, name) for sid, s in SETS.items()
                     for sl, name in s['pieces'].items() if sl in slots and name not in exclude]
        if set_cands:
            sid, sl, name = rng.choice(set_cands)
            return _build(rng, t, sl, name, set_id=sid)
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
    return _build(rng, t, s, name, set_id=SET_BY_NAME.get(name))


def _build(rng, tier, slot, name, set_id=None):
    t = TIERS[tier]
    quality = _pick_quality(rng, tier)
    # 随机浮动: 同一等阶/品质的装备每次生成时数值都不同
    roll = rng.uniform(*ITEM_ROLL_RANGE)
    mult = t['power'] * QUALITY_INFO[quality]['mult'] * roll

    base_mods = {}
    main = SLOT_MAIN_STATS[slot]
    for k, v in main.items():
        base_mods[k] = _apply_scale(k, v, _affix_factor(k, mult))

    pool = [k for k in AFFIX_POOL if k not in main]
    affix_count = min(t['affixes'], len(pool))
    for k in rng.sample(pool, affix_count):
        affix_mult = mult * rng.uniform(*AFFIX_ROLL_RANGE)
        base_mods[k] = base_mods.get(k, 0) + _apply_scale(k, AFFIX_POOL[k],
                                                          _affix_factor(k, affix_mult))

    item = {
        'kind': 'equipment', 'name': name, 'slot': slot, 'tier': tier, 'quality': quality,
        'level': 0, 'max_level': t['max_level'], 'base_mods': base_mods, 'mods': {},
    }
    if set_id:
        item['set'] = set_id
    recalc(item)
    return item


def price_of(item, depth):
    """商店售价: 等阶/品质/强化等级 越高越贵, 且随层数明显上涨 (高层金币有处可花)。"""
    t = TIERS[item['tier']]
    q = QUALITY_INFO[item['quality']]
    base = t['price'] * q['price_mult'] * (1 + FORGE_LEVEL_BONUS * item['level'])
    depth = max(0, depth)
    over = max(0, depth - PRICE_DEPTH_START)
    return int(base * (1 + PRICE_DEPTH_RATE * over * over)) + PRICE_DEPTH_FLAT * depth


def sell_value(item):
    """装备回收价: 装备价值的一半 (不含层数加价)。"""
    return max(1, price_of(item, 0) // 2)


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
    """玩家已拥有的装备名 (含背包中的装备, 同名唯一)。"""
    names = {it['name'] for it in player.equipment.values()}
    names |= {it['name'] for it in player.bag_items}
    return names


# ---------------- 套装 ----------------

def set_of(item):
    """装备所属套装 id (非套装部件返回 None)。"""
    if not item:
        return None
    return item.get('set') or SET_BY_NAME.get(item.get('name', ''))


def _merge_mods(dst, src):
    for k, v in src.items():
        dst[k] = dst.get(k, 0) + v


def compute_set_mods(player):
    """按当前已穿戴装备计算套装加成: 返回 (加成 mods, {套装 id: 件数})。"""
    counts = {}
    for item in player.equipment.values():
        sid = set_of(item)
        if sid:
            counts[sid] = counts.get(sid, 0) + 1
    mods = {}
    for sid, n in counts.items():
        s = SETS.get(sid)
        if not s:
            continue
        if n >= 2:
            _merge_mods(mods, s['bonus2'])
        if n >= 4:
            _merge_mods(mods, s['bonus4'])
        if n >= 5:
            _merge_mods(mods, s['bonus5'])
    return mods, counts


def refresh_set_bonus(player):
    """装备变动后刷新套装加成 (差值写回 player.mods)。"""
    new_mods, counts = compute_set_mods(player)
    old = player.set_mods
    for k in set(old) | set(new_mods):
        player.mods[k] = player.mods.get(k, 0) - old.get(k, 0) + new_mods.get(k, 0)
    player.set_mods = new_mods
    player.set_counts = counts
    player.hp = min(player.hp, player.max_hp)
    player.mp = min(player.mp, player.max_mp)


def set_summary_lines(player):
    """角色面板中的套装进度与加成说明: 返回 [(文本, 颜色), ...]。"""
    out = []
    for sid, n in sorted(player.set_counts.items(), key=lambda kv: (-kv[1], kv[0])):
        s = SETS.get(sid)
        if not s:
            continue
        active = []
        if n >= 2:
            active.append('2件 ' + describe_mods(s['bonus2']))
        if n >= 4:
            active.append('4件 ' + describe_mods(s['bonus4']))
        if n >= 5:
            active.append('5件 ' + s['effect5'])
        if active:
            text = f'{s["name"]}套 {n}/5: ' + '; '.join(active)
        else:
            text = f'{s["name"]}套 {n}/5 (凑齐 2 件: {describe_mods(s["bonus2"])})'
        out.append((text, s['color']))
    return out


def compare_mods(new_item, old_item):
    """新装备相对当前装备的属性差值 (仅非 0 项)。"""
    new_mods = (new_item or {}).get('mods', {})
    old_mods = (old_item or {}).get('mods', {})
    diff = {}
    for k in list(new_mods) + [k for k in old_mods if k not in new_mods]:
        d = new_mods.get(k, 0) - old_mods.get(k, 0)
        if d:
            diff[k] = d
    return diff


def compare_text(new_item, old_item):
    """新装备相对当前装备的对比文本 (攻击 +4, 防御 -2 ...)。"""
    diff = compare_mods(new_item, old_item)
    if not diff:
        return '属性无变化'
    parts = []
    for k, d in diff.items():
        label = MOD_LABELS.get(k, k)
        sign = '+' if d > 0 else '-'
        text = fmt_num(abs(d))
        parts.append(f'{label} {sign}{text}%' if k in PCT_MODS else f'{label} {sign}{text}')
    return ', '.join(parts)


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
    refresh_set_bonus(player)
    return old


def strip_affix(item, key):
    """从单件装备的 mods / base_mods 中移除一条词缀; 返回该装备 mods 上移除的数值。"""
    if not isinstance(item, dict):
        return 0
    removed = (item.get('mods') or {}).pop(key, 0) or 0
    base = item.get('base_mods')
    if isinstance(base, dict):
        base.pop(key, None)
    return removed


def remove_legacy_mana_shield(player, floor_items=(), shop=None):
    """兼容旧存档: 装备词缀不再提供「魔力护盾」(现仅法师技能提供)。

    从玩家已穿戴/背包/地面/商店里的旧装备中剔除 mana_shield 词缀,
    并把已穿戴部分占用的加成从 player.mods 扣回 (技能提供的部分保留)。
    """
    removed = sum(strip_affix(item, 'mana_shield') for item in player.equipment.values())
    if removed:
        player.mods['mana_shield'] = max(0, player.mods.get('mana_shield', 0) - removed)
    for item in player.bag_items:
        strip_affix(item, 'mana_shield')
    for it in floor_items:
        strip_affix(getattr(it, 'payload', it), 'mana_shield')
    for entry in (shop or {}).get('stock') or []:
        if isinstance(entry, dict) and entry.get('kind') == 'equipment' and entry.get('item'):
            if strip_affix(entry['item'], 'mana_shield'):
                entry['desc'] = mods_text(entry['item'])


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
