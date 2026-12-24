# -*- coding: utf-8 -*-
"""平衡性模拟工具: 用脚本 Bot 自动游玩多局, 统计通关率与死亡深度分布。

用法:
    python tools/simulate.py [--seeds 200]

Bot 策略: 清光当前层的怪物 → 顺路逛商店购买 → 残血喝药 → 走楼梯下楼;
每回合优先施放可用的主动技能。用于快速验证数值改动对整体难度的影响。
"""

import argparse
import os
import sys
from collections import Counter, deque

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from game import Game  # noqa: E402
from game.config import MAP_H, MAP_W, MAX_DEPTH, MAX_SKILLS, SHOP_SKILL_SLOTS, STAIRS, WALL  # noqa: E402
from game.data.skills import SKILLS  # noqa: E402

DIR_FROM_TO = {(0, -1): 'w', (0, 1): 's', (-1, 0): 'a', (1, 0): 'd'}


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
        return game._nearest_visible(sk.get('range', 6)) is not None
    if kind == 'nova':
        near = [m for m in game.monsters if max(abs(m.x - p.x), abs(m.y - p.y)) <= sk.get('radius', 1)]
        return bool(near) or bool(sk.get('buffs'))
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
        return 'q'
    if (p.x, p.y) in stairs:
        return '>'
    step = bfs_step(game, stairs)
    if step is None:
        return 'q'
    return DIR_FROM_TO[step]


def shop_action(game, ov):
    p = game.player
    for idx, item in enumerate(ov['stock'], 1):
        if item.get('sold') or p.gold < item['price']:
            continue
        kind = item['kind']
        if kind == 'skill' and (item['sid'] in p.skills or len(p.skills) >= MAX_SKILLS
                                or p.bought_skills >= SHOP_SKILL_SLOTS):
            continue
        if kind == 'potion' and p.potions >= 3:
            continue
        if kind == 'mana' and p.mana_potions >= 2:
            continue
        return str(idx)
    return 'q'


def run_game(seed, max_steps=40000):
    game = Game(seed=seed)
    shop_done = set()
    steps = 0
    while game.status == 'running' and steps < max_steps:
        steps += 1
        if game.overlay is not None:
            ov = game.overlay
            if ov['type'] == 'shop':
                key = shop_action(game, ov)
                if key == 'q':
                    shop_done.add(game.depth)
                game.step(key)
            elif ov['type'] == 'class':
                opts = ov['options']
                game.step(str((seed + ov['lvl']) % len(opts) + 1))
            else:
                game.step('1')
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
    for seed in range(args.seeds):
        game = run_game(seed)
        stats[game.status] += 1
        depths[(game.status, game.depth)] += 1
        classes[game.player.cls or '-'] += 1
        levels.append(game.player.lvl)
    print(stats)
    print('平均等级:', round(sum(levels) / len(levels), 2))
    print('深度分布:', dict(sorted(depths.items())))
    print('职业分布:', dict(classes))


if __name__ == '__main__':
    main()
