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
from game.config import MAP_H, MAP_W, MAX_DEPTH, MAX_SKILLS, STAIRS, WALL  # noqa: E402
from game.data.classes import CLASS_LINEAGE, CLASSES  # noqa: E402
from game.data.skills import SKILLS  # noqa: E402
from game.systems import equipment as equip_sys, progression, shop as shop_sys  # noqa: E402

DIR_FROM_TO = {(0, -1): 'w', (0, 1): 's', (-1, 0): 'a', (1, 0): 'd'}
QUIT = '\x11'   # Ctrl+Q: 退出游戏 (q 现在只用于关闭面板)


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
    if p.mp < sk['cost']:
        return False
    kind = sk['kind']
    if kind == 'strike':
        return bool(adj)
    if kind == 'nearest':
        return game._nearest_visible(sk.get('range', 6) + p.mod('skill_range')) is not None
    if kind == 'nova':
        near = [m for m in game.monsters if max(abs(m.x - p.x), abs(m.y - p.y)) <= sk.get('radius', 1)]
        return bool(near)
    if kind in ('volley', 'multi'):
        return any((m.x, m.y) in game.visible for m in game.monsters)
    if kind == 'buff':
        near = any(max(abs(m.x - p.x), abs(m.y - p.y)) <= 6 for m in game.monsters)
        active = any(b['key'] == sk['buffs'][0][0] for b in p.buffs)
        return near and not active
    if kind == 'heal':
        return p.hp * 100 <= p.max_hp * 65 and p.hp < p.max_hp
    return False


def bot_action(game, shop_done):
    p = game.player
    adj = [m for m in game.monsters if max(abs(m.x - p.x), abs(m.y - p.y)) == 1]
    orth = [m for m in adj if abs(m.x - p.x) + abs(m.y - p.y) == 1]
    if p.hp * 100 <= p.max_hp * 55 and p.potions > 0 and p.hp < p.max_hp:
        return 'p'
    if p.mp * 100 <= p.max_mp * 25 and p.mana_potions > 0 and p.mp < p.max_mp:
        return 'm'
    actives = p.active_skills()
    if adj:
        for sid in actives:
            if skill_usable(game, sid, adj):
                return str(actives.index(sid) + 1)
    # 远程普通攻击 (~): 游侠 4 格 / 法师 3 格, 射程内有可见敌人时用 ~ 攻击
    if p.attack_range > 1 and game._nearest_visible(p.attack_range) is not None:
        for sid in actives:
            if skill_usable(game, sid, adj):
                return str(actives.index(sid) + 1)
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

    for sid in actives:
        if skill_usable(game, sid, adj):
            return str(actives.index(sid) + 1)

    if game.monsters:
        step = bfs_step(game, {(m.x, m.y) for m in game.monsters})
        if step:
            return DIR_FROM_TO[step]

    # 清空怪物后: 先逛商店, 再下楼
    if game.merchant and game.depth not in shop_done and p.gold >= 30:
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


def shop_buy_digit(game, ov):
    """选择下一件要购买的商品; 没有想买的返回 None。"""
    p = game.player
    owned = equip_sys.owned_names(p)
    for idx, item in enumerate(ov['stock'], 1):
        if item.get('sold') or p.gold < item['price']:
            continue
        kind = item['kind']
        if kind == 'equipment':
            new_item = item['item']
            if new_item['name'] in owned:
                continue
            cur = p.equipment.get(new_item['slot'])
            if cur is not None and equip_sys.item_score(new_item) <= equip_sys.item_score(cur):
                continue
        elif kind == 'skill':
            if item['sid'] in p.skills or progression.skill_slots_used(p) >= MAX_SKILLS:
                continue
        elif kind == 'skill_upgrade':
            if item['sid'] not in p.skills:
                continue
            if progression.skill_level(p, item['sid']) >= progression.max_skill_level(item['sid']):
                continue
        elif kind == 'potion':
            if p.potions >= 3:
                continue
        elif kind == 'mana':
            if p.mana_potions >= 2:
                continue
        elif kind == 'elixir':
            if p.gold < item['price'] + 60:
                continue
        return str(idx)
    return None


def forge_digit(game, options):
    """选择下一件要铸造升级的装备; 留 40 金币余量, 没有则返回 None。"""
    p = game.player
    for idx, item in enumerate(options, 1):
        if p.gold >= shop_sys.forge_cost(item, game.depth) + 40:
            return str(idx)
    return None


def compare_key(game, ov):
    """装备对比面板的选择: 更好就换上, 否则丢弃/不买; 背包里的较差装备直接丢弃。"""
    new, old = ov['item'], ov['old']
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
            elif ov['type'] == 'bag':
                game.step('q')
            elif ov['type'] == 'sell':
                game.step('q')
            elif ov['type'] == 'class':
                opts = ov['options']
                game.step(str((seed + ov['lvl']) % len(opts) + 1))
            elif ov['type'] == 'skill':
                game.step('1')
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
