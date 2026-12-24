# -*- coding: utf-8 -*-
"""商店: 商品生成、购买、技能升级、装备铸造与刷新规则。

商品规则:
    - 每层商品数 = 4 + (层数-1)//3  (1 层 4 件, 4 层 5 件, 7 层 6 件, 10 层 7 件)
    - 第 1 层保证出售 1 个通用技能; 其他层: 小概率通用技能, 极小概率隐藏技能 (10 级后解锁)
    - 10 级后: 额外出售 1 个"技能升级"商品 (占用一个商品位)
    - 其余商品为装备 (等阶与价格随层数提升) 以及药水 / 属性药剂
    - 商店额外提供"铸造升级"选项 (u): 史诗最多 +1, 传说最多 +3, 神器最多 +5
    - 刷新商品 (r) 花金币重新生成整批库存
    - 购买装备替换下旧装备时, 旧装备按其价值的一半折算金币返还
    - 药水受背包限制: 每种药水占 1 格, 每格最多 POTION_STACK (10) 个
"""

from ..config import BAG_CAPACITY, HIDDEN_SKILL_LEVEL, MAX_SKILLS, POTION_STACK, SHOP_REFRESH_BASE
from ..data.shop import ELIXIRS, ELIXIR_STAT_LABELS
from ..data.skills import SKILLS
from . import equipment as equip_sys
from . import progression

GENERIC_SKILL_CHANCE = 0.20     # 其他层出现通用技能的概率
HIDDEN_SKILL_CHANCE = 0.04      # 10 级后出现隐藏技能的概率


def stock_size(depth):
    """每层商店的商品数量: 1 层 4 件, 每 3 层 +1 件。"""
    return 4 + (depth - 1) // 3


def refresh_cost(depth, refreshes):
    """刷新商品的价格 (同一商店内逐次递增)。"""
    return SHOP_REFRESH_BASE + depth * 2 + 8 * refreshes


def _new_skill_price(sk, depth):
    cat = sk.get('cat', 'class')
    base = {'generic': 32, 'hidden': 90, 'class': 50}.get(cat, 45)
    return base + depth * 5 + max(0, sk.get('cost', 0))


def skill_upgrade_cost(sid, level, depth):
    cat = SKILLS[sid].get('cat', 'class')
    base = {'generic': 35, 'class': 65, 'hidden': 100, 'race': 60}.get(cat, 50)
    return base * level + depth * 5


def _add_skill_item(stock, player, depth, rng, cat):
    if progression.skill_slots_used(player) >= MAX_SKILLS:
        return False
    if cat == 'hidden':
        if player.lvl < HIDDEN_SKILL_LEVEL or not player.cls:
            return False
        pool = [sid for sid, sk in SKILLS.items()
                if sk.get('cat') == 'hidden' and sk.get('cls') == player.cls and sid not in player.skills]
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
             if SKILLS[sid].get('cat') != 'heart'
             and progression.skill_level(player, sid) < progression.max_skill_level(sid)]
    if not cands:
        return False
    sid = rng.choice(cands)
    sk = SKILLS[sid]
    lvl = progression.skill_level(player, sid)
    stock.append({'kind': 'skill_upgrade', 'sid': sid, 'name': f'升级·{sk["name"]}',
                  'desc': f'{sk["name"]} 升到 Lv.{lvl + 1}/{progression.max_skill_level(sid)}: {sk["desc"]}',
                  'price': skill_upgrade_cost(sid, lvl, depth)})
    return True


def _add_equipment_item(stock, player, depth, rng):
    used = equip_sys.owned_names(player) | {it['item']['name'] for it in stock if it['kind'] == 'equipment'}
    item = equip_sys.generate_equipment(rng, depth, exclude_names=used)
    if item is None:
        return False
    stock.append({'kind': 'equipment', 'item': item, 'name': equip_sys.full_name(item),
                  'desc': equip_sys.mods_text(item), 'price': equip_sys.price_of(item, depth)})
    return True


def _add_potion(stock, depth):
    stock.append({'kind': 'potion', 'name': '治疗药水', 'desc': '恢复 50% 最大生命', 'price': 12 + depth * 2})


def generate_stock(player, depth, rng):
    """生成一名商人当前出售的商品列表 (数量 = stock_size(depth))。"""
    n = stock_size(depth)
    stock = []

    # 技能: 第 1 层必出通用技能; 其他层小概率通用技能 / 极小概率隐藏技能
    if depth == 1:
        _add_skill_item(stock, player, depth, rng, 'generic')
    elif player.lvl >= HIDDEN_SKILL_LEVEL and rng.random() < HIDDEN_SKILL_CHANCE:
        if not _add_skill_item(stock, player, depth, rng, 'hidden'):
            _add_skill_item(stock, player, depth, rng, 'generic')
    elif rng.random() < GENERIC_SKILL_CHANCE:
        _add_skill_item(stock, player, depth, rng, 'generic')

    # 10 级后: 技能升级商品 (占一个商品位)
    if player.lvl >= HIDDEN_SKILL_LEVEL and len(stock) < n:
        _add_upgrade_item(stock, player, depth, rng)

    # 固定的治疗药水
    _add_potion(stock, depth)

    # 其余位置: 装备为主, 少量法力药水 / 属性药剂
    while len(stock) < n:
        roll = rng.random()
        if roll < 0.72:
            if not _add_equipment_item(stock, player, depth, rng):
                break
        elif roll < 0.84:
            stock.append({'kind': 'mana', 'name': '法力药水', 'desc': '恢复 60% 最大法力',
                          'price': 10 + depth * 2})
        else:
            ename, stat, val, price = rng.choice(ELIXIRS)
            label = ELIXIR_STAT_LABELS[stat]
            stock.append({'kind': 'elixir', 'name': ename, 'desc': f'永久 {label} +{val}',
                          'price': price + depth * 2, 'stat': stat, 'value': val})
    return stock[:n]


def purchase_block_reason(player, item):
    """返回不能购买该商品的原因; 可以购买时返回 None。"""
    if item.get('sold'):
        return '这件商品已经售出了。'
    if player.gold < item['price']:
        return f'金币不足! {item["name"]} 需要 {item["price"]} 金币。'
    kind = item['kind']
    if kind == 'equipment' and item['item']['name'] in equip_sys.owned_names(player):
        return '你已经拥有同名装备了 (装备唯一)。'
    if kind in ('potion', 'mana'):
        stack = 'potion' if kind == 'potion' else 'mana'
        cur = player.bag_count(stack)
        if cur == 0 and player.bag_slots_used() >= BAG_CAPACITY:
            return '背包已满 (最多 10 格), 无法放入新的药水。'
        if cur >= POTION_STACK:
            return f'{item["name"]} 已达上限 (每种药水占 1 格, 每格最多 {POTION_STACK} 个)。'
    if kind == 'skill':
        if item['sid'] in player.skills:
            return '你已经学会了这个技能。'
        if progression.skill_slots_used(player) >= MAX_SKILLS:
            return f'技能栏已满 (最多 {MAX_SKILLS} 个技能)。'
    if kind == 'skill_upgrade':
        if item['sid'] not in player.skills:
            return '你还未学会这个技能。'
        if SKILLS[item['sid']].get('cat') == 'heart':
            return '职业技能会随等级自动升级, 无需购买。'
        if progression.skill_level(player, item['sid']) >= progression.max_skill_level(item['sid']):
            return '该技能已经满级。'
    return None


def buy(player, item):
    """扣除金币并应用商品效果, 标记已售出; 返回提示文本。"""
    player.gold -= item['price']
    kind = item['kind']
    msg = f'你购买了 {item["name"]}!'
    if kind == 'potion':
        player.bag_add('potion', 1)
    elif kind == 'mana':
        player.bag_add('mana', 1)
    elif kind == 'equipment':
        old = equip_sys.equip_item(player, item['item'])
        msg = f'装备了 {item["name"]}!'
        if old is not None:
            refund = equip_sys.sell_value(old)
            player.gold += refund
            msg += f' (换下的 {equip_sys.full_name(old)} 卖出, 回收 {refund} 金币)'
    elif kind == 'elixir':
        setattr(player, item['stat'], getattr(player, item['stat']) + item['value'])
        if item['stat'] == 'base_max_hp':
            player.hp += item['value']
        elif item['stat'] == 'base_max_mp':
            player.mp += item['value']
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
    player.gold -= cost
    equip_sys.apply_forge(player, item)
    return True, f'{equip_sys.full_name(item)} 铸造成功! (花费 {cost} 金币)'
