# -*- coding: utf-8 -*-
"""地牢关卡生成。

生成过程只依赖 (rng, depth, owned_names), 返回 Level 数据对象,
不依赖 Game 状态, 便于单元测试以及后续扩展新的关卡主题。

内容:
    - 每层: 地形 + 出生点 + 楼梯/Boss + 商人 + 怪物 + 物品
    - 怪物难度随层数指数成长 (GROWTH_*), 并随机带等阶 (精英/头领)
    - 每 3 层 (3/6/9) 出现道中 boss (领主级)
    - 3 层以上地图概率出现隐藏 boss (领主级)
    - 第 10 层为最终 boss 魔王
"""

from dataclasses import dataclass, field

from ..config import MAP_W, MAP_H, MAX_DEPTH, WALL, FLOOR, STAIRS
from ..data.monsters import (BOSS_BASE_RANGE, DEATHRATTLE_CHANCE, DEATHRATTLE_MIN_DEPTH,
                             DEEP_ABILITIES, DEEP_ABILITY_CHANCE, DEEP_ABILITY_MIN_DEPTH,
                             FINAL_BOSS, GRADES, GROWTH_ATK, GROWTH_GOLD, GROWTH_HP, GROWTH_XP,
                             HIDDEN_BOSS, HIDDEN_BOSS_CHANCE, MID_BOSSES, MONSTER_DEATHRATTLES,
                             MONSTER_SKILLS, REVIVE_LORD_DEPTH, REVIVE_MIN_DEPTH, REVIVE_SPECIES,
                             SPECIES_DEATHRATTLE, TEMPLATE_BY_NAME, grade_chances, pick_template,
                             species_range)
from ..systems import equipment as equip_sys
from .entities import Item, Monster
from .geometry import Room

ITEM_KINDS = ('potion', 'mana', 'gold', 'equip')
ITEM_WEIGHTS = (32, 12, 26, 30)
MIN_MONSTER_START_DIST = 7
PLACEMENT_ATTEMPTS = 800

# 每层普通怪物数量: 起始 5 只, 每层 +2 (层数步进 + 每 1 层额外 +1), 上限 20 只
# 例: 1 层 7 只, 5 层 15 只, 8 层起 20 只 (最终层固定 8 只)
MONSTER_BASE = 5
MONSTER_DEPTH_STEP = 1
MONSTER_EXTRA_EVERY = 1
MONSTER_MAX = 20
MONSTER_FINAL = 8


def monster_count(depth, is_final=False):
    """该层普通怪物数量 (随层数提升, 有上限)。"""
    if is_final:
        return MONSTER_FINAL
    return min(MONSTER_MAX, MONSTER_BASE + MONSTER_DEPTH_STEP * depth + depth // MONSTER_EXTRA_EVERY)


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
    mid_boss: Monster = None
    hidden_boss: Monster = None


def generate_level(rng, depth, owned_names=()):
    """生成一层完整的地牢。"""
    grid, rooms = _generate_rooms(rng)
    start = rooms[0].center()
    sx, sy = start
    blocked = {start}

    is_final = depth >= MAX_DEPTH
    level = Level(depth=depth, grid=grid, rooms=rooms, start=start, is_final=is_final)

    # 楼梯 / 最终 Boss 位于离出生点最远的房间
    stair_room = max(rooms[1:], key=lambda r: abs(r.center()[0] - sx) + abs(r.center()[1] - sy))
    stx, sty = stair_room.center()
    if is_final:
        level.monsters.append(make_boss(rng, FINAL_BOSS, depth, stx, sty, 'final_boss'))
    else:
        grid[sty][stx] = STAIRS
        level.stairs = (stx, sty)
    blocked.add((stx, sty))

    # 地牢商人
    cand_rooms = [r for r in rooms if r is not rooms[0] and r is not stair_room] or [stair_room]
    level.merchant = _room_free_tile(rng.choice(cand_rooms), blocked)
    blocked.add(level.merchant)

    # 道中 boss (每 3 层)
    if depth in MID_BOSSES:
        mx, my = _room_free_tile(stair_room, blocked)
        level.mid_boss = make_boss(rng, MID_BOSSES[depth], depth, mx, my, 'midboss')
        level.monsters.append(level.mid_boss)
        blocked.add((mx, my))

    # 隐藏 boss (3 层以上概率出现)
    if 4 <= depth < MAX_DEPTH and rng.random() < HIDDEN_BOSS_CHANCE:
        hidden_rooms = [r for r in rooms if r is not rooms[0] and r is not stair_room] or [stair_room]
        hx, hy = _room_free_tile(rng.choice(hidden_rooms), blocked)
        level.hidden_boss = make_boss(rng, HIDDEN_BOSS, depth, hx, hy, 'hidden_boss')
        level.monsters.append(level.hidden_boss)
        blocked.add((hx, hy))

    # 普通怪物 (按层数随机等阶)
    count = monster_count(depth, is_final)
    elite_p, head_p = grade_chances(depth)
    placed, attempts = 0, 0
    while placed < count and attempts < PLACEMENT_ATTEMPTS:
        attempts += 1
        x = rng.randint(1, MAP_W - 2)
        y = rng.randint(1, MAP_H - 2)
        if grid[y][x] == WALL or (x, y) in blocked:
            continue
        if abs(x - sx) + abs(y - sy) < MIN_MONSTER_START_DIST:
            continue
        r = rng.random()
        if r < head_p:
            grade = 'head'
        elif r < head_p + elite_p:
            grade = 'elite'
        else:
            grade = 'normal'
        level.monsters.append(make_monster(rng, pick_template(rng, depth), depth, x, y, grade))
        blocked.add((x, y))
        placed += 1

    # 地面物品 (含装备掉落)
    owned = set(owned_names)
    attempts = 0
    for _ in range(rng.randint(3, 5)):
        kind = rng.choices(ITEM_KINDS, weights=ITEM_WEIGHTS)[0]
        while attempts < PLACEMENT_ATTEMPTS:
            attempts += 1
            x = rng.randint(1, MAP_W - 2)
            y = rng.randint(1, MAP_H - 2)
            if grid[y][x] == WALL or (x, y) in blocked:
                continue
            if kind == 'equip':
                item = equip_sys.generate_equipment(rng, depth, exclude_names=owned)
                if item is None:
                    kind = 'gold'
                else:
                    owned.add(item['name'])
                    blocked.add((x, y))
                    level.items.append(Item(x, y, 'equip', 0, payload=item))
                    break
            blocked.add((x, y))
            level.items.append(Item(x, y, kind, item_value(rng, kind, depth)))
            break

    return level


def make_monster(rng, tpl, depth, x, y, grade='normal'):
    """按深度指数缩放模板属性, 应用等阶倍率与怪物技能。"""
    name, sym, color, hp, atk, df, xp, min_depth, species_skill, race_skill, drop_skill = tpl
    over = max(0, depth - min_depth)
    hp = int(hp * (GROWTH_HP ** over))
    atk = int(atk * (GROWTH_ATK ** over))
    xp_val = int(xp * (GROWTH_XP ** over))
    gold = int((xp_val * 1.1 + rng.randint(0, 5)) * (GROWTH_GOLD ** over))

    g = GRADES[grade]
    hp = max(1, int(hp * g['hp']))
    atk = max(1, int(atk * g['atk']))
    df += g['df']
    xp_val = max(1, int(xp_val * g['xp']))
    gold = max(1, int(gold * g['gold']))

    m = Monster(x, y, g['name'] + name, sym, color, hp, hp, atk, df, xp_val, gold=gold,
                grade=grade, base_name=name, species_skill=species_skill,
                race_skill=race_skill, drop_skill=drop_skill)
    _apply_monster_skills(m, (species_skill, race_skill))
    m.attack_range = species_range(name, depth)
    _apply_depth_traits(m, rng, depth, name, grade)
    return m


def _apply_depth_traits(m, rng, depth, species, grade):
    """按层数追加机制: 深层技能 / 多条命 / 亡语。"""
    if depth >= DEEP_ABILITY_MIN_DEPTH and rng.random() < DEEP_ABILITY_CHANCE:
        pool = [sid for sid in DEEP_ABILITIES if all(a['id'] != sid for a in m.abilities)]
        if pool:
            sid = rng.choice(pool)
            m.abilities.append({'id': sid, **MONSTER_SKILLS[sid]})
    revives = 0
    if depth >= REVIVE_MIN_DEPTH:
        revives += REVIVE_SPECIES.get(species, 0)
        if depth >= REVIVE_LORD_DEPTH and grade == 'lord':
            revives += 1
    m.revives = revives
    if depth >= DEATHRATTLE_MIN_DEPTH and rng.random() < DEATHRATTLE_CHANCE:
        dr = SPECIES_DEATHRATTLE.get(species) or rng.choice(list(MONSTER_DEATHRATTLES))
        m.deathrattle = dr


def make_boss(rng, spec, depth, x, y, kind):
    """根据 Boss 配置创建领主级 Boss (属性按其基准层指数缩放)。"""
    over = max(0, depth - spec.get('base_depth', depth))
    hp = int(spec['hp'] * (GROWTH_HP ** over))
    atk = int(spec['atk'] * (GROWTH_ATK ** over))
    xp = int(spec['xp'] * (GROWTH_XP ** over))
    gold = int(spec['gold'] * (GROWTH_GOLD ** over))

    m = Monster(x, y, spec['name'], spec['sym'], spec['color'], hp, hp, atk, spec['df'], xp,
                gold=gold, grade='lord', kind=kind, base_name=spec['name'],
                is_boss=(kind == 'final_boss'), drop_skill=spec.get('drop_skill', ''))
    m.desc = spec.get('desc', '')
    m.attack_range = BOSS_BASE_RANGE + depth // 4
    passive = spec.get('passive', {})
    m.dodge += passive.get('dodge', 0)
    m.crit += passive.get('crit', 0)
    m.lifesteal += passive.get('lifesteal', 0)
    m.regen += passive.get('regen', 0)
    m.dmg_reduce += passive.get('dmg_reduce', 0)
    m.df += passive.get('df', 0)
    if passive.get('atk_pct'):
        m.atk = int(m.atk * (1 + passive['atk_pct'] / 100))
    for aid in spec.get('abilities', ()):
        ab = MONSTER_SKILLS.get(aid)
        if ab and ab['type'] == 'active':
            m.abilities.append({'id': aid, **ab})
    enr = spec.get('enrage')
    if enr:
        m.enrage_pct, m.enrage_atk_pct = enr
    m.summons = [dict(s, done=False) for s in spec.get('summons', ())]
    m.deathrattle = spec.get('deathrattle', '')
    if depth >= REVIVE_LORD_DEPTH and kind == 'midboss':
        m.revives = 1
    return m


def spawn_summon(rng, template_name, depth, x, y):
    """Boss 召唤的小怪 (普通等阶)。"""
    return make_monster(rng, TEMPLATE_BY_NAME[template_name], depth, x, y, 'normal')


def _apply_monster_skills(m, skill_ids):
    for sid in skill_ids:
        sk = MONSTER_SKILLS.get(sid)
        if not sk:
            continue
        if sk['type'] == 'passive':
            m.dodge += sk.get('dodge', 0)
            m.crit += sk.get('crit', 0)
            m.lifesteal += sk.get('lifesteal', 0)
            m.regen += sk.get('regen', 0)
            m.dmg_reduce += sk.get('dmg_reduce', 0)
            m.df += sk.get('df', 0)
            if sk.get('atk_pct'):
                m.atk = int(m.atk * (1 + sk['atk_pct'] / 100))
        else:
            m.abilities.append({'id': sid, **sk})


def item_value(rng, kind, depth):
    if kind == 'gold':
        return int((rng.randint(8, 14) + depth * 4) * (1.15 ** (depth - 1)))
    return 0


def _generate_rooms(rng):
    while True:
        grid = [[WALL] * MAP_W for _ in range(MAP_H)]
        rooms = []
        target = rng.randint(8, 11)
        for _ in range(800):
            if len(rooms) >= target:
                break
            w = rng.randint(6, 12)
            h = rng.randint(3, 6)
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
    """房间内离中心最近的空闲格。"""
    cx, cy = room.center()
    if (cx, cy) not in blocked:
        return cx, cy
    tiles = [(xx, yy) for yy in range(room.y, room.y + room.h)
             for xx in range(room.x, room.x + room.w) if (xx, yy) not in blocked]
    if not tiles:
        return cx, cy
    tiles.sort(key=lambda p: (abs(p[0] - cx) + abs(p[1] - cy), p[1], p[0]))
    return tiles[0]
