# -*- coding: utf-8 -*-
"""商店: 商品生成、购买与刷新规则。"""

from ..config import MAX_SKILLS, SHOP_REFRESH_BASE, SHOP_SKILL_SLOTS
from ..data.shop import ELIXIRS, ELIXIR_STAT_LABELS, WEAPONS
from ..data.skills import SKILLS, describe_mods
from .progression import learn_skill


def refresh_cost(depth, refreshes):
    """刷新商品的价格 (同一商店内逐次递增)。"""
    return SHOP_REFRESH_BASE + depth * 2 + 8 * refreshes


def generate_stock(player, depth, rng):
    """生成一名商人当前出售的商品列表 (最多 4 件)。

    商品字典字段: kind, name, desc, price, 以及按类型附加的 payload (mods/sid/stat/value)。
    """
    stock = []
    used_weapons = set()
    used_skills = set()

    def add_skill():
        if player.bought_skills >= SHOP_SKILL_SLOTS:
            return False
        cands = [sid for sid in SKILLS if sid not in player.skills and sid not in used_skills]
        if not cands:
            return False
        sid = rng.choice(cands)
        sk = SKILLS[sid]
        used_skills.add(sid)
        price = (55 if sk['type'] == 'active' else 45) + depth * 8
        stock.append({'kind': 'skill', 'sid': sid, 'name': f'技能·{sk["name"]}', 'desc': sk['desc'], 'price': price})
        return True

    def add_weapon():
        cands = [w for w in WEAPONS if w[3] <= depth <= w[3] + 3 and w[0] not in used_weapons]
        if not cands:
            cands = [w for w in WEAPONS if w[0] not in used_weapons]
        if not cands:
            return False
        wname, mods, price, _ = rng.choice(cands)
        used_weapons.add(wname)
        stock.append({'kind': 'weapon', 'name': wname, 'desc': describe_mods(mods), 'mods': dict(mods), 'price': price})
        return True

    add_skill()
    add_weapon()
    stock.append({'kind': 'potion', 'name': '治疗药水', 'desc': '恢复 50% 最大生命', 'price': 12 + depth * 2})

    if rng.random() < 0.75:
        choice = rng.choice(['mana', 'elixir', 'weapon', 'skill', 'potion'])
        ok = False
        if choice == 'mana':
            stock.append({'kind': 'mana', 'name': '法力药水', 'desc': '恢复 60% 最大法力', 'price': 10 + depth * 2})
            ok = True
        elif choice == 'elixir':
            ename, stat, val, price = rng.choice(ELIXIRS)
            label = ELIXIR_STAT_LABELS[stat]
            stock.append({'kind': 'elixir', 'name': ename, 'desc': f'永久 {label} +{val}',
                          'price': price + depth * 2, 'stat': stat, 'value': val})
            ok = True
        elif choice == 'weapon':
            ok = add_weapon()
        elif choice == 'skill':
            ok = add_skill()
        else:
            stock.append({'kind': 'potion', 'name': '治疗药水', 'desc': '恢复 50% 最大生命', 'price': 12 + depth * 2})
            ok = True
        if not ok and rng.random() < 0.5:
            stock.append({'kind': 'mana', 'name': '法力药水', 'desc': '恢复 60% 最大法力', 'price': 10 + depth * 2})
    return stock


def purchase_block_reason(player, item):
    """返回不能购买该商品的原因; 可以购买时返回 None。"""
    if item.get('sold'):
        return '这件商品已经售出了。'
    if item['kind'] == 'skill' and item['sid'] in player.skills:
        return '你已经学会了这个技能。'
    if player.gold < item['price']:
        return f'金币不足! {item["name"]} 需要 {item["price"]} 金币。'
    if item['kind'] == 'skill' and (len(player.skills) >= MAX_SKILLS
                                    or player.bought_skills >= SHOP_SKILL_SLOTS):
        return '技能栏已满 (转职技能 3 个 + 商店技能 2 个)。'
    return None


def buy(player, item):
    """扣除金币并应用商品效果, 标记为已售出。"""
    player.gold -= item['price']
    kind = item['kind']
    if kind == 'potion':
        player.potions += 1
    elif kind == 'mana':
        player.mana_potions += 1
    elif kind == 'weapon':
        for mk, mv in item['mods'].items():
            player.mods[mk] = player.mods.get(mk, 0) + mv
        player.hp = min(player.hp, player.max_hp)
        player.mp = min(player.mp, player.max_mp)
    elif kind == 'elixir':
        setattr(player, item['stat'], getattr(player, item['stat']) + item['value'])
        if item['stat'] == 'base_max_hp':
            player.hp += item['value']
        elif item['stat'] == 'base_max_mp':
            player.mp += item['value']
    elif kind == 'skill':
        player.bought_skills += 1
        learn_skill(player, item['sid'])
    item['sold'] = True
