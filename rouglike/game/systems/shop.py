# -*- coding: utf-8 -*-
"""商店: 商品生成、购买、技能升级、装备铸造与刷新规则。

商品规则:
    - 每层商品数 = 4 + (层数-1)//3  (1 层 4 件, 4 层 5 件, 7 层 6 件, 10 层 7 件), 上限 10 件
    - 商品按「技能 → 药水/药剂 → 装备」的顺序排列
    - 第 1 层保证出售 1 个通用技能; 其他层: 小概率通用技能, 极小概率隐藏技能 (10 级后解锁)
    - 10 级后: 额外出售 1 个"技能升级"商品 (占用一个商品位)
    - 药水/药剂: 固定治疗药水, 层数越高额外种类越多 (法力/属性药剂/增益药剂), 其余为装备
    - 装备等阶与价格随层数提升; 装备属性在生成时随机浮动 (每次都不一样)
    - 隐藏商品: 每次生成库存按层数有概率出现 1 件隐藏商品 (30 层 2%):
      神器装备 (固定 5000 金币) / 隐藏技能 / 隐藏药剂, 标注 [隐藏]
    - 商店额外提供"铸造升级"选项 (u): 秘银 +1, 耀金 +3, 紫晶 +5, 神器 +7
    - 刷新商品 (r) 花金币重新生成整批库存, 每层最多刷新次数 = 层数 (1 层 1 次 ... 30 层 30 次)
    - 购买装备替换下旧装备时, 旧装备按其价值的一半折算金币返还
    - 购买装备受属性需求限制: 不满足时买下直接进背包 (背包满则折价卖出), 不自动穿上
    - 药水/药剂受背包限制: 每种占 1 格, 每格最多 POTION_STACK (10) 个
    - 地面捡到药水但背包放不下时, 自动按商店价的一半折价卖出 (potion_sell_value)
"""

from ..config import (BAG_CAPACITY, HIDDEN_SKILL_LEVEL, POTION_STACK, SHOP_REFRESH_BASE,
                      shop_hidden_chance, shop_refresh_limit)
from ..data.attributes import ATTR_LABELS
from ..data.equipment import ARTIFACT_MIN_DEPTH_HIGH, ARTIFACT_MIN_DEPTH_LOW
from ..data.shop import (BUFF_POTIONS, CONSUMABLES, ELIXIR_BY_TIER, ELIXIR_DROP_TIER_DEPTHS,
                         HIDDEN_POTIONS)
from ..data.skills import HIDDEN_SKILLS, SKILLS
from . import capstone
from . import equipment as equip_sys
from . import progression

GENERIC_SKILL_CHANCE = 0.20     # 其他层出现通用技能的概率
HIDDEN_SKILL_CHANCE = 0.04      # 10 级后出现隐藏技能的概率
CONSUMABLE_KINDS = ('potion', 'mana', 'elixir', 'buff_potion', 'hidden_potion')
# 商品排列顺序: 技能 → 药水/药剂 → 装备
KIND_ORDER = {'skill': 0, 'skill_upgrade': 0, 'capstone_upgrade': 0, 'potion': 1, 'mana': 1,
              'elixir': 1, 'buff_potion': 1, 'hidden_potion': 1, 'equipment': 2}


def stock_size(depth):
    """每层商店的商品数量: 1 层 4 件, 每 3 层 +1 件, 最多 10 件 (数字键 1-9 与 0)。"""
    return min(10, 4 + (depth - 1) // 3)


def refresh_cost(depth, refreshes):
    """刷新商品的价格 (同一商店内逐次递增)。"""
    return SHOP_REFRESH_BASE + depth * 2 + 8 * refreshes


def can_refresh(refreshes, depth=1):
    """该商店是否还能刷新 (每层最多刷新次数 = 层数, 1 层 1 次 ... 30 层 30 次)。"""
    return refreshes < shop_refresh_limit(depth)


def refresh_remaining(refreshes, depth=1):
    return max(0, shop_refresh_limit(depth) - refreshes)


def consumable_price(cid, depth):
    """消耗品售价 (随层数上涨): 红/蓝药水线性加价, 属性/增益药剂按层数成比例上涨。"""
    base = CONSUMABLES.get(cid, {}).get('price', 10)
    if cid in ('potion', 'mana'):
        return base + depth * 2
    return int(base * (1 + 0.08 * max(0, depth))) + depth * 2


def potion_price(kind, depth):
    """兼容旧接口: 药水/药剂售价。"""
    return consumable_price(kind, depth)


def potion_sell_value(kind, depth):
    """背包放不下时, 地面药水折价卖出的金币 (约为商店价格的一半)。"""
    return max(1, consumable_price(kind, depth) // 2)


def _new_skill_price(sk, depth):
    cat = sk.get('cat', 'class')
    base = {'generic': 32, 'hidden': 90, 'class': 50}.get(cat, 45)
    return int((base + depth * 5 + max(0, sk.get('cost', 0))) * (1 + 0.05 * max(0, depth)))


def skill_upgrade_cost(sid, level, depth):
    cat = SKILLS[sid].get('cat', 'class')
    base = {'generic': 35, 'class': 65, 'hidden': 100, 'race': 60}.get(cat, 50)
    return int((base * level + depth * 5) * (1 + 0.05 * max(0, depth)))


def _add_skill_item(stock, player, depth, rng, cat):
    """商店出售新技能 (技能栏已满也可以买, 购买时可选择遗忘一个已有技能)。"""
    if cat == 'hidden':
        if player.lvl < HIDDEN_SKILL_LEVEL or not player.cls:
            return False
        pool = [sid for sid, sk in HIDDEN_SKILLS.items()
                if sk.get('cls') == player.cls and sid not in player.skills]
    else:
        pool = [sid for sid, sk in SKILLS.items()
                if sk.get('cat') == 'generic' and sid not in player.skills]
    if not pool:
        return False
    sid = rng.choice(pool)
    sk = SKILLS[sid]
    stock.append({'kind': 'skill', 'sid': sid, 'name': f'技能·{sk["name"]}', 'desc': sk['desc'],
                  'price': _new_skill_price(sk, depth)})
    return True


def _add_upgrade_item(stock, player, depth, rng):
    cands = [sid for sid in player.skills
             if SKILLS[sid].get('cat') not in ('heart', 'capstone')
             and progression.skill_level(player, sid) < progression.max_skill_level(sid, player)]
    if not cands:
        return False
    sid = rng.choice(cands)
    sk = SKILLS[sid]
    lvl = progression.skill_level(player, sid)
    stock.append({'kind': 'skill_upgrade', 'sid': sid, 'name': f'升级·{sk["name"]}',
                  'desc': f'{sk["name"]} 升到 Lv.{lvl + 1}/{progression.max_skill_level(sid, player)}: {sk["desc"]}',
                  'price': skill_upgrade_cost(sid, lvl, depth)})
    return True


def _add_capstone_item(stock, player, depth):
    """满层职业技能升级商品: 满足熟练度 (充能次数/技能使用次数) 后花大量金币升级。"""
    for sid in capstone.owned_capstones(player):
        top = progression.max_skill_level(sid, player)
        if progression.skill_level(player, sid) >= top:
            continue
        lvl = progression.skill_level(player, sid)
        st = capstone.state(player, sid)
        need = capstone.upgrade_proficiency_need(player, sid)
        cost = capstone.upgrade_cost(player, sid, depth)
        label = '技能使用次数' if SKILLS[sid].get('capstone') == 'fusion' else '充能次数'
        stock.append({
            'kind': 'capstone_upgrade', 'sid': sid, 'name': f'满层职业技能·{SKILLS[sid]["name"]}',
            'desc': f'升到 Lv.{lvl + 1}/{top}: 需要熟练度 {need} 次{label} '
                    f'(当前 {st["proficiency"]}); 消耗大量金币',
            'price': cost, 'prof_need': need, 'depth': depth})
        return True
    return False


def _add_equipment_item(stock, player, depth, rng, tier=None, hidden=False, artifact_grade=None):
    used = equip_sys.owned_names(player) | {it['item']['name'] for it in stock
                                            if it['kind'] == 'equipment'}
    item = equip_sys.generate_equipment(rng, depth, tier=tier, exclude_names=used,
                                        artifact_grade=artifact_grade)
    if item is None:
        return False
    entry = {'kind': 'equipment', 'item': item, 'name': equip_sys.full_name(item),
             'desc': equip_sys.mods_text(item), 'req': equip_sys.req_text(item),
             'price': equip_sys.price_of(item, depth)}
    if hidden:
        entry['hidden'] = True
    stock.append(entry)
    return True


def consumable_item(cid, depth, hidden=False):
    """构造一件消耗品商品。"""
    info = CONSUMABLES[cid]
    entry = {'kind': info['kind'], 'cid': cid, 'name': info['name'], 'desc': info['desc'],
             'price': consumable_price(cid, depth)}
    if info['kind'] == 'elixir':
        entry['stat'] = info['stat']
        entry['value'] = info['value']
    if info['kind'] == 'hidden_potion':
        entry['stats'] = dict(info.get('stats', {}))
    if hidden:
        entry['hidden'] = True
    return entry


def drop_elixir_id(rng, depth):
    """必定掉落的永久属性药剂 id (按层数选档: 12 层以下低级, 22 层以下中级, 其余高级)。"""
    tier = 'low'
    for t, min_depth in ELIXIR_DROP_TIER_DEPTHS:
        if depth >= min_depth:
            tier = t
    return rng.choice(ELIXIR_BY_TIER[tier])['id']


def drop_consumable_item(cid, depth):
    """构造怪物掉落的消耗品 (地面物品的 payload)。"""
    info = CONSUMABLES[cid]
    payload = {'cid': cid, 'name': info['name']}
    if info['kind'] == 'elixir':
        payload['stat'] = info['stat']
        payload['value'] = info['value']
    if info['kind'] == 'hidden_potion':
        payload['stats'] = dict(info.get('stats', {}))
    return payload


def _shop_consumable_pool(depth):
    """商店可出现的非固定消耗品池: (cid, 权重)。"""
    pool = [('mana', 2.0)]
    for pid in BUFF_POTIONS:
        pool.append((pid, 1.0 + 0.08 * depth))
    tier = 'low' if depth < 12 else ('mid' if depth < 22 else 'high')
    for e in ELIXIR_BY_TIER[tier]:
        pool.append((e['id'], 0.8 + 0.03 * depth))
    return pool


def _roll_shop_consumable(rng, depth, exclude=()):
    pool = [(cid, w) for cid, w in _shop_consumable_pool(depth) if cid not in exclude]
    if not pool:
        return 'mana'
    cids = [c for c, _w in pool]
    weights = [w for _c, w in pool]
    return rng.choices(cids, weights=weights)[0]


def _add_hidden_item(stock, player, depth, rng):
    """隐藏商品 (概率随层数提升, 30 层 2%): 神器装备 / 隐藏技能 / 隐藏药剂。

    神器: 10 层及以上才会刷新 (10~19 层为低级神器, 20 层及以上为高级神器); 10 层前只可能是隐藏技能/药剂。
    """
    choices, weights = ['equipment', 'skill', 'potion'], [0.45, 0.35, 0.20]
    if depth < ARTIFACT_MIN_DEPTH_LOW:
        choices, weights = ['skill', 'potion'], [0.6, 0.4]
    kind = rng.choices(choices, weights=weights)[0]
    entry = None
    if kind == 'equipment':
        grade = 'high' if depth >= ARTIFACT_MIN_DEPTH_HIGH else 'low'
        if _add_equipment_item(stock, player, depth, rng, tier='holy', hidden=True,
                               artifact_grade=grade):
            entry = stock.pop()
    elif kind == 'skill':
        if player.lvl >= HIDDEN_SKILL_LEVEL and player.cls:
            if _add_skill_item(stock, player, depth, rng, 'hidden'):
                cand = stock.pop()
                if cand.get('sid') in HIDDEN_SKILLS:
                    cand['hidden'] = True
                    cand['name'] = f'隐藏技能·{SKILLS[cand["sid"]]["name"]}'
                    entry = cand
    if entry is None:
        cid = rng.choice(list(HIDDEN_POTIONS))
        entry = consumable_item(cid, depth, hidden=True)
    # 替换掉库存末尾的一件装备 (没有装备则直接放入), 保持商品数量不变
    if stock:
        stock[-1] = entry
    else:
        stock.append(entry)
    return True


def generate_stock(player, depth, rng):
    """生成一名商人当前出售的商品列表 (数量 = stock_size(depth))。"""
    n = stock_size(depth)
    stock = []

    # ---- 技能区 ----
    if depth == 1:
        _add_skill_item(stock, player, depth, rng, 'generic')
    elif player.lvl >= HIDDEN_SKILL_LEVEL and rng.random() < HIDDEN_SKILL_CHANCE:
        if not _add_skill_item(stock, player, depth, rng, 'hidden'):
            _add_skill_item(stock, player, depth, rng, 'generic')
    elif rng.random() < GENERIC_SKILL_CHANCE:
        _add_skill_item(stock, player, depth, rng, 'generic')

    if player.lvl >= HIDDEN_SKILL_LEVEL and len(stock) < n:
        _add_upgrade_item(stock, player, depth, rng)

    # 满层职业技能 (三转自动获得) 升级商品: 需要熟练度 + 大量金币
    if len(stock) < n and capstone.owned_capstones(player):
        _add_capstone_item(stock, player, depth)

    # ---- 药水/药剂区: 固定治疗药水 + 随层数增加的其他消耗品 ----
    stock.append(consumable_item('potion', depth))
    extra = 0
    if n >= 6:
        extra += 1
    if n >= 9:
        extra += 1
    used_cids = {'potion'}
    for _ in range(extra):
        if len(stock) >= n:
            break
        cid = _roll_shop_consumable(rng, depth, exclude=used_cids)
        used_cids.add(cid)
        stock.append(consumable_item(cid, depth))

    # ---- 装备区 ----
    while len(stock) < n:
        if not _add_equipment_item(stock, player, depth, rng):
            cid = _roll_shop_consumable(rng, depth, exclude=used_cids)
            used_cids.add(cid)
            stock.append(consumable_item(cid, depth))

    # ---- 隐藏商品 (概率随层数提升, 30 层 2%) ----
    if depth >= 3 and rng.random() < shop_hidden_chance(depth):
        _add_hidden_item(stock, player, depth, rng)

    # 排序: 技能 → 药水/药剂 → 装备 (同类保持生成顺序)
    stock = stock[:n]
    stock.sort(key=lambda it: KIND_ORDER.get(it['kind'], 3))
    return stock


def _consumable_stack_kind(item):
    """商品的药水/药剂堆叠 id (用于背包堆叠数量检查)。"""
    kind = item['kind']
    if kind in ('potion', 'mana'):
        return kind
    return item.get('cid') or kind


def purchase_block_reason(player, item):
    """返回不能购买该商品的原因; 可以购买时返回 None。"""
    if item.get('sold'):
        return '这件商品已经售出了。'
    if player.gold < item['price']:
        return f'金币不足! {item["name"]} 需要 {item["price"]} 金币。'
    kind = item['kind']
    if kind == 'equipment' and item['item']['name'] in equip_sys.owned_names(player):
        return '你已经拥有同名装备了 (装备唯一)。'
    if kind in ('potion', 'mana', 'buff_potion'):
        stack = _consumable_stack_kind(item)
        cur = player.bag_count(stack)
        if cur == 0 and player.bag_slots_used() >= BAG_CAPACITY:
            return '背包已满 (最多 10 格), 无法放入新的药剂。'
        if cur >= POTION_STACK:
            return f'{item["name"]} 已达上限 (每种药剂占 1 格, 每格最多 {POTION_STACK} 个)。'
    if kind == 'skill':
        if item['sid'] in player.skills:
            return '你已经学会了这个技能。'
        # 技能栏已满时允许购买, 购买过程会进入「替换技能」面板 (遗忘一个已有技能)
    if kind == 'skill_upgrade':
        if item['sid'] not in player.skills:
            return '你还未学会这个技能。'
        if SKILLS[item['sid']].get('cat') == 'heart':
            return '职业技能会随等级自动升级, 无需购买。'
        if SKILLS[item['sid']].get('cat') == 'capstone':
            return '满层职业技能需要熟练度, 请在对应的「满层职业技能」升级商品处升级。'
        if progression.skill_level(player, item['sid']) >= progression.max_skill_level(item['sid'], player):
            return '该技能已经满级。'
    if kind == 'capstone_upgrade':
        sid = item['sid']
        if sid not in player.skills:
            return '你还没有学会该技能。'
        if progression.skill_level(player, sid) >= progression.max_skill_level(sid, player):
            return '该技能已达等级上限。'
        st = capstone.state(player, sid)
        need = item.get('prof_need') or capstone.upgrade_proficiency_need(player, sid)
        if st['proficiency'] < need:
            return capstone.proficiency_reason(sid, need, st['proficiency'])
    return None


def _apply_consumable(player, item):
    """把消耗品效果应用到玩家身上; 返回提示文本。"""
    kind = item['kind']
    name = item['name']
    if kind in ('potion', 'mana'):
        player.bag_add(kind, 1)
        return f'你购买了 {name}!'
    if kind == 'elixir':
        progression.apply_attribute_gain(player, item['stat'], item['value'])
        return f'你喝下 {name}, {item["desc"]}!'
    if kind == 'buff_potion':
        player.bag_add(item.get('cid'), 1)
        return f'你购买了 {name} (已放入背包, 可在战斗中使用)!'
    if kind == 'hidden_potion':
        for stat, value in item.get('stats', {}).items():
            progression.apply_attribute_gain(player, stat, value)
        return f'你喝下 {name}, {item["desc"]}!'
    return f'你购买了 {name}!'


def buy(player, item):
    """扣除金币并应用商品效果, 标记已售出; 返回提示文本。"""
    kind = item['kind']
    if kind == 'capstone_upgrade':
        # 满层职业技能升级: 同时扣除熟练度与大量金币 (由 capstone.upgrade 校验与扣除)
        ok, msg = capstone.upgrade(player, item['sid'], item.get('depth', 0))
        if ok:
            item['sold'] = True
        return msg
    player.gold -= item['price']
    msg = _apply_consumable(player, item)
    if kind == 'equipment':
        fail = equip_sys.requirement_failure(player, item['item'])
        if fail is not None:
            # 属性不满足: 无法穿戴, 放入背包 (背包满时折算金币)
            if player.bag_add_item(item['item']):
                msg = f'{item["name"]} 无法装备 ({fail}), 已放入背包。'
            else:
                refund = equip_sys.sell_value(item['item'])
                player.gold += refund
                msg = f'{item["name"]} 无法装备 ({fail}) 且背包已满, 卖出回收 {refund} 金币。'
        else:
            old = equip_sys.equip_item(player, item['item'])
            msg = f'装备了 {item["name"]}!'
            if old is not None:
                refund = equip_sys.sell_value(old)
                player.gold += refund
                msg += f' (换下的 {equip_sys.full_name(old)} 卖出, 回收 {refund} 金币)'
    elif kind == 'skill':
        result, sk = progression.learn_skill(player, item['sid'])
        if result == 'learned':
            msg = f'学会了技能【{sk["name"]}】!'
        else:
            msg = f'【{sk["name"]}】升到 Lv.{progression.skill_level(player, item["sid"])}!'
    elif kind == 'skill_upgrade':
        progression.upgrade_skill(player, item['sid'])
        sk = SKILLS[item['sid']]
        lvl = progression.skill_level(player, item['sid'])
        msg = f'【{sk["name"]}】升到 Lv.{lvl}/{progression.max_skill_level(item["sid"])}!'
    item['sold'] = True
    return msg


def forge_options(player):
    """可铸造升级的已穿戴装备列表。"""
    return equip_sys.forgeable_items(player)


def forge_cost(item, depth):
    return equip_sys.forge_cost(item, depth)


def forge(player, item, depth):
    """在商店铸造升级装备; 返回 (成功?, 提示文本)。"""
    if not equip_sys.can_forge(item):
        return False, '这件装备无法继续铸造升级。'
    cost = forge_cost(item, depth)
    if player.gold < cost:
        return False, f'金币不足! 铸造升级需要 {cost} 金币。'
    # 强化会提高属性需求: 属性不足时无法继续强化
    attr = equip_sys.req_attr_for(item['slot'], item['name'])
    need = equip_sys.req_value(item['tier'], item['quality'], item['level'] + 1)
    have = player.attr(attr)
    if have < need:
        label = equip_sys.ATTR_LABELS.get(attr, attr)
        return False, f'{label}不足: 强化到 +{item["level"] + 1} 需要 {need} (当前 {have})。'
    player.gold -= cost
    equip_sys.apply_forge(player, item)
    return True, f'{equip_sys.full_name(item)} 铸造成功! (花费 {cost} 金币)'
