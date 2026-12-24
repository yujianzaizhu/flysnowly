# -*- coding: utf-8 -*-
"""地牢关卡生成。

生成过程只依赖 (rng, depth), 返回 Level 数据对象,
不依赖 Game 状态, 便于单元测试以及后续扩展新的关卡主题。
"""

from dataclasses import dataclass, field

from ..config import MAP_W, MAP_H, MAX_DEPTH, WALL, FLOOR, STAIRS
from ..data.monsters import BOSS_TEMPLATE, DEPTH_SCALE, pick_template
from .entities import Item, Monster
from .geometry import Room

ITEM_KINDS = ('potion', 'mana', 'gold', 'sword', 'armor')
ITEM_WEIGHTS = (35, 15, 25, 13, 12)
MIN_MONSTER_START_DIST = 7
PLACEMENT_ATTEMPTS = 800


@dataclass
class Level:
    depth: int
    grid: list
    rooms: list
    start: tuple
    stairs: tuple = None
    merchant: tuple = None
    monsters: list = field(default_factory=list)
    items: list = field(default_factory=list)
    is_final: bool = False


def generate_level(rng, depth):
    """生成一层完整的地牢: 地形 + 出生点 + 楼梯/Boss + 商人 + 怪物 + 物品。"""
    grid, rooms = _generate_rooms(rng)
    start = rooms[0].center()
    sx, sy = start
    blocked = {start}

    is_final = depth >= MAX_DEPTH
    level = Level(depth=depth, grid=grid, rooms=rooms, start=start, is_final=is_final)

    # 楼梯 / Boss 位于离出生点最远的房间
    stair_room = max(rooms[1:], key=lambda r: abs(r.center()[0] - sx) + abs(r.center()[1] - sy))
    stx, sty = stair_room.center()
    if is_final:
        level.monsters.append(make_monster(rng, BOSS_TEMPLATE, depth, stx, sty, boss=True))
    else:
        grid[sty][stx] = STAIRS
        level.stairs = (stx, sty)
    blocked.add((stx, sty))

    # 地牢商人
    cand_rooms = [r for r in rooms if r is not rooms[0] and r is not stair_room] or [stair_room]
    level.merchant = _room_free_tile(rng.choice(cand_rooms), blocked)
    blocked.add(level.merchant)

    # 怪物
    count = 8 if is_final else min(14, 3 + depth)
    placed, attempts = 0, 0
    while placed < count and attempts < PLACEMENT_ATTEMPTS:
        attempts += 1
        x = rng.randint(1, MAP_W - 2)
        y = rng.randint(1, MAP_H - 2)
        if grid[y][x] == WALL or (x, y) in blocked:
            continue
        if abs(x - sx) + abs(y - sy) < MIN_MONSTER_START_DIST:
            continue
        level.monsters.append(make_monster(rng, pick_template(rng, depth), depth, x, y))
        blocked.add((x, y))
        placed += 1

    # 地面物品
    attempts = 0
    for _ in range(rng.randint(3, 5)):
        kind = rng.choices(ITEM_KINDS, weights=ITEM_WEIGHTS)[0]
        while attempts < PLACEMENT_ATTEMPTS:
            attempts += 1
            x = rng.randint(1, MAP_W - 2)
            y = rng.randint(1, MAP_H - 2)
            if grid[y][x] == WALL or (x, y) in blocked:
                continue
            blocked.add((x, y))
            level.items.append(Item(x, y, kind, item_value(rng, kind, depth)))
            break

    return level


def make_monster(rng, tpl, depth, x, y, boss=False):
    """按深度缩放模板属性并创建怪物实体。"""
    name, sym, color, hp, atk, df, xp, min_depth = tpl
    scale = 1 + DEPTH_SCALE * max(0, depth - min_depth)
    hp = int(hp * scale)
    atk = int(atk * scale)
    gold = 240 if boss else xp + rng.randint(0, 4)
    return Monster(x, y, name, sym, color, hp, hp, atk, df, xp, gold=gold, is_boss=boss)


def item_value(rng, kind, depth):
    if kind == 'gold':
        return rng.randint(6, 12) + depth * 5
    if kind == 'sword':
        return rng.randint(1, 2) + depth // 3
    if kind == 'armor':
        return 1
    return 0


def _generate_rooms(rng):
    while True:
        grid = [[WALL] * MAP_W for _ in range(MAP_H)]
        rooms = []
        target = rng.randint(5, 7)
        for _ in range(400):
            if len(rooms) >= target:
                break
            w = rng.randint(5, 10)
            h = rng.randint(3, 5)
            x = rng.randint(1, MAP_W - w - 2)
            y = rng.randint(1, MAP_H - h - 2)
            room = Room(x, y, w, h)
            if any(room.intersects(r) for r in rooms):
                continue
            for yy in range(y, y + h):
                for xx in range(x, x + w):
                    grid[yy][xx] = FLOOR
            if rooms:
                _carve_corridor(grid, rooms[-1].center(), room.center())
            rooms.append(room)
        if len(rooms) >= 2:
            return grid, rooms


def _carve_corridor(grid, start, end):
    x1, y1 = start
    x2, y2 = end
    for x in range(min(x1, x2), max(x1, x2) + 1):
        grid[y1][x] = FLOOR
    for y in range(min(y1, y2), max(y1, y2) + 1):
        grid[y][x2] = FLOOR


def _room_free_tile(room, blocked):
    cx, cy = room.center()
    if (cx, cy) not in blocked:
        return cx, cy
    for yy in range(room.y, room.y + room.h):
        for xx in range(room.x, room.x + room.w):
            if (xx, yy) not in blocked:
                return xx, yy
    return cx, cy
