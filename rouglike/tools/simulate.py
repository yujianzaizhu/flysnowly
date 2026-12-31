# -*- coding: utf-8 -*-
"""平衡性模拟工具: 用脚本 Bot 自动游玩多局, 统计通关率与死亡深度分布。

用法:
    python tools/simulate.py [--seeds 200]

Bot 策略: 清光当前层的怪物 → 顺路逛商店购买/铸造升级 → 残血喝药 → 走楼梯下楼;
每回合优先施放可用的主动技能。用于快速验证数值改动对整体难度的影响。
"""

import argparse
import os
import sys
from collections import Counter, deque

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from game import Game  # noqa: E402
from game.config import MAP_H, MAP_W, MAX_DEPTH, STAIRS, WALL  # noqa: E402
from game.data.classes import CLASS_LINEAGE, CLASSES  # noqa: E402
from game.data.shop import BUFF_POTION_KEYS  # noqa: E402
from game.data.skills import SKILLS  # noqa: E402
from game.systems import capstone, equipment as equip_sys, progression, shop as shop_sys  # noqa: E402
from game.systems import skills as skill_sys  # noqa: E402

DIR_FROM_TO = {(0, -1): 'w', (0, 1): 's', (-1, 0): 'a', (1, 0): 'd'}
QUIT = '\x11'   # Ctrl+Q: 退出游戏 (q 现在只用于关闭面板)
USE_BUFF_POTIONS = True     # 交战中喝增益药剂
SHOP_FIRST = True           # 有闲钱时先逛商店再清怪
SHOP_REFRESH = True         # 商店里没有想买的时花金币刷新
POTION_HP_PCT = 55          # 生命低于该百分比时喝治疗药水


def bfs_step(game, targets):
    """从玩家位置 BFS 到目标集合, 返回第一步方向 (dx, dy)。"""
    p = game.player
    start = (p.x, p.y)
    if start in targets:
        return None
    prev = {start: None}
    q = deque([start])
    while q:
        cur = q.popleft()
        if cur in targets:
            step = cur
            while prev[step] != start:
                step = prev[step]
            return (step[0] - p.x, step[1] - p.y)
        x, y = cur
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            nx, ny = x + dx, y + dy
            if (nx, ny) in prev:
                continue
            if not (0 <= nx < MAP_W and 0 <= ny < MAP_H):
                continue
            if game.grid[ny][nx] == WALL:
                continue
            if (nx, ny) == game.merchant and (nx, ny) not in targets:
                continue
            prev[(nx, ny)] = cur
            q.append((nx, ny))
    return None


def skill_usable(game, sid, adj):
    p = game.player
    sk = SKILLS[sid]
    if sk['type'] != 'active':
        return False
    if p.skill_cooldowns.get(sid, 0) > 0:
        return False
    lvl = progression.skill_level(p, sid)
    eff = skill_sys.effective_skill(sid, lvl)
    if p.mp < eff.get('cost', 0):
        return False
    hp_cost = eff.get('hp_cost', 0)
    if hp_cost and p.hp - max(1, int(p.max_hp * hp_cost / 100)) <= 1:
        return False
    kind = eff.get('kind')
    if kind == 'empower':
        st = capstone.state(p, sid)
        return bool(adj) and st.get('divinity', 0) > 0 and not st.get('empowered')
    if kind == 'strike':
        return bool(adj)
    if kind == 'nearest':
        return game._nearest_visible(eff.get('range', 6) + p.mod('skill_range')) is not None
    if kind == 'nova':
        radius = eff.get('radius', 1)
        near = [m for m in game.monsters if max(abs(m.x - p.x), abs(m.y - p.y)) <= radius]
        return bool(near)
    if kind in ('volley', 'multi'):
        return any((m.x, m.y) in game.visible for m in game.monsters)
    if kind == 'buff':
        near = any(max(abs(m.x - p.x), abs(m.y - p.y)) <= 6 for m in game.monsters)
        if eff.get('consume_elements'):
            return near and bool(p.elementals)
        if eff.get('hp_cost') and p.hp * 100 <= p.max_hp * 55:
            return False          # 血祭类增益: 残血时不烧血
        keys = [b[0] for b in eff.get('buffs', ())]
        active_now = any(b['key'] in keys for b in p.buffs)
        return near and not active_now
    if kind == 'heal':
        return p.hp * 100 <= p.max_hp * 65 and p.hp < p.max_hp
    if kind == 'stealth':
        near = any(max(abs(m.x - p.x), abs(m.y - p.y)) <= 5 for m in game.monsters)
        return near and p.mod('stealth') <= 0
    if kind == 'summon':
        near = any((m.x, m.y) in game.visible for m in game.monsters)
        return near and len(p.elementals) < 3
    if kind == 'purify':
        if p.debuffs or p.dot_turns > 0 or getattr(game, 'hazards', None):
            return True
        return any(m.atk_buff_pct or m.enraged for m in game.monsters)
    return False


def bot_action(game, shop_done):
    p = game.player
    adj = [m for m in game.monsters if max(abs(m.x - p.x), abs(m.y - p.y)) == 1]
    orth = [m for m in adj if abs(m.x - p.x) + abs(m.y - p.y) == 1]
    if p.hp * 100 <= p.max_hp * POTION_HP_PCT and p.potions > 0 and p.hp < p.max_hp:
        return 'p'
    if p.mp * 100 <= p.max_mp * 25 and p.mana_potions > 0 and p.mp < p.max_mp:
        return 'm'
    # 战斗前/交战中喝增益药剂 (无状态时最多喝一瓶, 持续多回合)
    in_combat = bool(adj) or (p.attack_range > 1 and game._nearest_visible(p.attack_range) is not None)
    if USE_BUFF_POTIONS and in_combat and p.hp * 100 <= p.max_hp * 85 and not p.buffs:
        for cid in ('potion_guard', 'potion_dodge', 'potion_atk', 'potion_crit'):
            if p.bag_count(cid) > 0:
                return BUFF_POTION_KEYS[cid]
    actives = [(slot_key(i + 1), sid) for i, sid in enumerate(p.active_skills()) if sid]
    if adj:
        for key, sid in actives:
            if skill_usable(game, sid, adj):
                return key
    # 远程普通攻击 (~): 游侠 4 格 / 法师 3 格, 射程内有可见敌人时用 ~ 攻击
    if p.attack_range > 1 and game._nearest_visible(p.attack_range) is not None:
        for key, sid in actives:
            if skill_usable(game, sid, adj):
                return key
        return '~'
    if orth:
        target = min(orth, key=lambda m: m.hp)
        return DIR_FROM_TO[(target.x - p.x, target.y - p.y)]

    stairs = {(x, y) for y in range(MAP_H) for x in range(MAP_W) if game.grid[y][x] == STAIRS}

    # 残血无药: 逃向楼梯
    if p.hp * 100 <= p.max_hp * 30 and p.potions == 0 and stairs:
        if (p.x, p.y) in stairs:
            return '>'
        step = bfs_step(game, stairs)
        if step:
            return DIR_FROM_TO[step]

    for key, sid in actives:
        if skill_usable(game, sid, adj):
            return key

    # 有闲钱时先逛商店 (补药/换装备/买药剂), 再回地图清怪
    if SHOP_FIRST and game.merchant and game.depth not in shop_done and p.gold >= 60:
        step = bfs_step(game, {game.merchant})
        if step:
            return DIR_FROM_TO[step]

    if game.monsters:
        step = bfs_step(game, {(m.x, m.y) for m in game.monsters})
        if step:
            return DIR_FROM_TO[step]

    if game.merchant and game.depth not in shop_done:
        step = bfs_step(game, {game.merchant})
        if step:
            return DIR_FROM_TO[step]
    if game.depth >= MAX_DEPTH:
        return QUIT
    if (p.x, p.y) in stairs:
        return '>'
    step = bfs_step(game, stairs)
    if step is None:
        return QUIT
    return DIR_FROM_TO[step]


def slot_key(idx):
    """列表序号 -> 按键 ('1'..'9', 第 10 项为 '0')。"""
    return '0' if idx == 10 else str(idx)


def shop_buy_digit(game, ov):
    """选择下一件要购买的商品 (优先装备/技能, 其次药剂, 最后药水); 没有想买的返回 None。"""
    p = game.player
    owned = equip_sys.owned_names(p)
    cands = []
    for idx, item in enumerate(ov['stock'], 1):
        if item.get('sold') or p.gold < item['price']:
            continue
        if shop_sys.purchase_block_reason(p, item) is not None:
            continue
        kind = item['kind']
        if kind == 'equipment':
            new_item = item['item']
            if new_item['name'] in owned:
                continue
            if equip_sys.requirement_failure(p, new_item) is not None:
                continue
            cur = p.equipment.get(new_item['slot'])
            if cur is not None and equip_sys.item_score(new_item) <= equip_sys.item_score(cur):
                continue
            prio = 0
        elif kind == 'capstone_upgrade':
            prio = 1
        elif kind == 'skill':
            if item['sid'] in p.skills or progression.skill_slots_used(p) >= progression.skill_cap(p):
                continue
            prio = 1
        elif kind == 'skill_upgrade':
            if item['sid'] not in p.skills:
                continue
            if progression.skill_level(p, item['sid']) >= progression.max_skill_level(item['sid'], p):
                continue
            prio = 1
        elif kind == 'potion':
            if p.potions >= 5:
                continue
            prio = 0 if p.potions < 2 else 4
        elif kind == 'mana':
            if p.mana_potions >= 3:
                continue
            prio = 4 if p.mana_potions < 1 else 5
        elif kind == 'elixir':
            if p.gold < item['price'] + 30:
                continue
            prio = 2
        elif kind == 'buff_potion':
            cid = item.get('cid')
            if p.bag_count(cid) >= 3 or p.gold < item['price'] + 30:
                continue
            prio = 3
        elif kind == 'hidden_potion':
            if p.gold < item['price'] + 30:
                continue
            prio = 1
        else:
            prio = 6
        cands.append((prio, idx))
    if not cands:
        return None
    cands.sort()
    return slot_key(cands[0][1])


def forge_digit(game, options):
    """选择下一件要铸造升级的装备; 留 40 金币余量, 属性需求不足的跳过。"""
    p = game.player
    for idx, item in enumerate(options, 1):
        attr = equip_sys.req_attr_for(item['slot'], item['name'])
        need = equip_sys.req_value(item['tier'], item['quality'], item['level'] + 1)
        if p.attr(attr) < need:
            continue
        if p.gold >= shop_sys.forge_cost(item, game.depth) + 40:
            return slot_key(idx)
    return None


def compare_key(game, ov):
    """装备对比面板的选择: 更好就换上, 否则丢弃/不买; 属性不满足需求时取消/返回。"""
    new, old = ov['item'], ov['old']
    if equip_sys.requirement_failure(game.player, new) is not None:
        return 'q'                       # 属性不足: 放弃购买 / 丢弃 / 返回
    better = old is None or equip_sys.item_score(new) > equip_sys.item_score(old)
    if ov['source'] == 'bag':
        return '1' if better else 'x'
    if better:
        return '3' if old is not None else '1'
    return 'q'


def run_game(seed, max_steps=200000):
    game = Game(seed=seed)
    shop_done = set()
    forge_tried = set()
    steps = 0
    while game.status == 'running' and steps < max_steps:
        steps += 1
        ov = game.overlay
        if ov is not None:
            if ov['type'] == 'shop':
                digit = shop_buy_digit(game, ov)
                if digit:
                    game.step(digit)
                elif (SHOP_REFRESH and shop_sys.can_refresh(ov['refreshes'], game.depth)
                      and ov['refreshes'] < 8
                      and game.player.gold >= shop_sys.refresh_cost(game.depth, ov['refreshes']) + 120):
                    game.step('r')           # 有闲钱时刷新商品, 寻找更好的装备/技能
                elif id(ov) not in forge_tried and forge_digit(game, shop_sys.forge_options(game.player)):
                    forge_tried.add(id(ov))
                    game.step('u')
                else:
                    shop_done.add(game.depth)
                    game.step('q')
            elif ov['type'] == 'forge':
                digit = forge_digit(game, ov['options'])
                game.step(digit if digit else 'q')
            elif ov['type'] == 'compare':
                game.step(compare_key(game, ov))
            elif ov['type'] == 'replace':
                # 技能栏已满: 遗忘第一个可替换技能来学习新技能
                game.step('1')
            elif ov['type'] == 'fusion':
                game.step('q')
            elif ov['type'] == 'bag':
                game.step('q')
            elif ov['type'] == 'sell':
                game.step('q')
            elif ov['type'] == 'portal':
                game.step('2')               # 模拟 Bot 不进入副本 (保持主流程数据可比)
            elif ov['type'] == 'class':
                opts = ov['options']
                game.step(str((seed + ov['lvl']) % len(opts) + 1))
            elif ov['type'] == 'skill':
                game.step(str(game.rng.randint(1, len(ov['options']))))
            else:
                game.step('q')
            continue
        game.step(bot_action(game, shop_done))
    return game


def main(argv=None):
    parser = argparse.ArgumentParser(description='肉鸽地牢 平衡性模拟')
    parser.add_argument('--seeds', type=int, default=200, help='模拟局数 (按种子 0..N-1)')
    args = parser.parse_args(argv)

    stats = Counter()
    depths = Counter()
    classes = Counter()
    levels = []
    won_levels = []
    dead_levels = []
    tiers = Counter()
    lineage_wins = Counter()
    lineage_total = Counter()
    for seed in range(args.seeds):
        game = run_game(seed)
        stats[game.status] += 1
        depths[(game.status, game.depth)] += 1
        classes[game.player.cls or '-'] += 1
        levels.append(game.player.lvl)
        lineage = CLASS_LINEAGE.get(game.player.cls)
        if lineage:
            lineage_total[lineage] += 1
            if game.status == 'won':
                lineage_wins[lineage] += 1
        if game.status == 'won':
            won_levels.append(game.player.lvl)
        elif game.status == 'dead':
            dead_levels.append(game.player.lvl)
        for item in game.player.equipment.values():
            tiers[item['tier']] += 1
    print(stats)
    print('平均等级 (全部):', round(sum(levels) / len(levels), 2))
    if won_levels:
        print('通关平均等级: %.2f (范围 %d-%d)' % (sum(won_levels) / len(won_levels),
                                             min(won_levels), max(won_levels)))
    if dead_levels:
        print('死亡平均等级: %.2f (范围 %d-%d)' % (sum(dead_levels) / len(dead_levels),
                                              min(dead_levels), max(dead_levels)))
    print('深度分布:', dict(sorted(depths.items())))
    print('职业分布:', dict(classes))
    print('各系别通关率:')
    for lineage in ('warrior', 'mage', 'ranger'):
        total = lineage_total.get(lineage, 0)
        wins = lineage_wins.get(lineage, 0)
        rate = (100.0 * wins / total) if total else 0.0
        print('  %-8s %d/%d = %.1f%%' % (CLASSES[lineage]['name'], wins, total, rate))
    print('通关/死亡时装备等阶分布:', dict(tiers))


if __name__ == '__main__':
    main()
