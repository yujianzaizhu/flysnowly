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
from ..data.monsters import (BOSS_BASE_RANGE, BOSS_HIT_BASE, BOSS_HIT_DEPTH_STEP,
                             DEATHRATTLE_CHANCE, DEATHRATTLE_MIN_DEPTH, DEEP_ABILITIES,
                             DEEP_ABILITY_CHANCE, DEEP_ABILITY_MIN_DEPTH, FINAL_BOSS, GRADES,
                             GRUNT_PROFILES, HIDDEN_BOSS, HIDDEN_BOSS_CHANCE,
                             HIDDEN_BOSS_PROFILES, MID_BOSSES, MONSTER_DEATHRATTLES,
                             MONSTER_HIT_BASE, MONSTER_HIT_DEPTH_STEP, MONSTER_HIT_MAX,
                             MONSTER_SKILLS, RESIST_CHANCE, RESIST_MIN_DEPTH, RESIST_SCALE,
                             REVIVE_LORD_DEPTH, REVIVE_MIN_DEPTH, REVIVE_SPECIES,
                             SPECIES_DEATHRATTLE, TEMPLATE_BY_NAME, depth_atk, depth_gold,
                             depth_hp, depth_xp, grade_chances, lord_grade_chance,
                             monster_skill_enhancements, monster_skill_level, pick_template,
                             profile_values, scale_monster_active, scale_monster_passive,
                             species_range)
from ..systems import equipment as equip_sys
from .entities import Item, Monster
from .geometry import Room

# 怪物被动技能可以叠加的数值字段 (与 data.monsters.scale_monster_passive 一致)


def apply_profile(m, profile_id, scale=1.0):
    """把抗性档案 (可弱化) 叠加到怪物身上。"""
    for key, value in profile_values(profile_id, scale).items():
        if key == 'atk_pct':
            m.atk = int(m.atk * (1 + value / 100))
        else:
            setattr(m, key, getattr(m, key, 0) + value)
    if not m.profile:
        m.profile = profile_id
    return m

ITEM_KINDS = ('potion', 'mana', 'gold', 'equip')
ITEM_WEIGHTS = (32, 12, 26, 30)
MIN_MONSTER_START_DIST = 7
PLACEMENT_ATTEMPTS = 800

# 每层普通怪物数量: 起始 5 只, 每层 +2 (层数步进 + 每 1 层额外 +1), 上限 20 只
# 例: 1 层 7 只, 5 层 15 只, 8 层起 20 只 (最终层固定 8 只)
MONSTER_BASE = 5
MONSTER_DEPTH_STEP = 1
MONSTER_EXTRA_EVERY = 1
MONSTER_MAX = 24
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
    gatekeeper: Monster = None
    # 副本层 (is_dungeon=True): dungeon_id 为副本 id, layer 为 1/2
    is_dungeon: bool = False
    dungeon_id: str = ''
    layer: int = 0
    dungeon_info: str = ''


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

    # 普通怪物 (按层数随机等阶: 普通 / 精英 / 头领 / 领主)
    count = monster_count(depth, is_final)
    elite_p, head_p = grade_chances(depth)
    lord_p = lord_grade_chance(depth)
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
        if r < lord_p:
            grade = 'lord'
        elif r < lord_p + head_p:
            grade = 'head'
        elif r < lord_p + head_p + elite_p:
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
    """按深度曲线缩放模板属性, 应用等阶倍率与怪物技能。"""
    name, sym, color, hp, atk, df, xp, min_depth, species_skill, race_skill, drop_skill = tpl
    hp = int(round(hp * depth_hp(depth) / depth_hp(min_depth)))
    atk = int(round(atk * depth_atk(depth) / depth_atk(min_depth)))
    xp_val = int(round(xp * depth_xp(depth) / depth_xp(min_depth)))
    gold = int(round(depth_gold(depth) * rng.uniform(0.9, 1.15)))

    g = GRADES[grade]
    hp = max(1, int(hp * g['hp']))
    atk = max(1, int(atk * g['atk']))
    df += g['df']
    xp_val = max(1, int(xp_val * g['xp']))
    gold = max(1, int(gold * g['gold']))

    m = Monster(x, y, g['name'] + name, sym, color, hp, hp, atk, df, xp_val, gold=gold,
                grade=grade, base_name=name, species_skill=species_skill,
                race_skill=race_skill, drop_skill=drop_skill)
    m.skill_level = monster_skill_level(depth)
    _apply_monster_skills(m, (species_skill, race_skill), depth)
    _apply_skill_enhancements(m, depth)
    m.attack_range = species_range(name, depth)
    m.hit = min(MONSTER_HIT_MAX, MONSTER_HIT_BASE + depth // MONSTER_HIT_DEPTH_STEP)
    _apply_depth_traits(m, rng, depth, name, grade)
    return m


def _apply_depth_traits(m, rng, depth, species, grade):
    """按层数追加机制: 深层技能 / 多条命 / 亡语 / 深层抗性。"""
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
    if depth >= RESIST_MIN_DEPTH and rng.random() < RESIST_CHANCE:
        apply_profile(m, rng.choice(GRUNT_PROFILES), RESIST_SCALE)


def make_boss(rng, spec, depth, x, y, kind):
    """根据 Boss 配置创建领主级 Boss (属性按深度曲线缩放), 并套用抗性档案。"""
    base_depth = spec.get('base_depth', depth)
    hp = int(round(spec['hp'] * depth_hp(depth) / depth_hp(base_depth)))
    atk = int(round(spec['atk'] * depth_atk(depth) / depth_atk(base_depth)))
    xp = int(round(spec['xp'] * depth_xp(depth) / depth_xp(base_depth)))
    gold = int(round(spec['gold'] * depth_gold(depth) / depth_gold(base_depth)))

    m = Monster(x, y, spec['name'], spec['sym'], spec['color'], hp, hp, atk, spec['df'], xp,
                gold=gold, grade='lord', kind=kind, base_name=spec['name'],
                is_boss=(kind == 'final_boss'), drop_skill=spec.get('drop_skill', ''))
    m.skill_level = monster_skill_level(depth)
    m.desc = spec.get('desc', '')
    m.attack_range = BOSS_BASE_RANGE + depth // 5
    m.hit = BOSS_HIT_BASE + depth // BOSS_HIT_DEPTH_STEP
    passive = spec.get('passive', {})
    for key, value in passive.items():
        if key == 'atk_pct':
            m.atk = int(m.atk * (1 + value / 100))
        elif key == 'attack_range':
            m.attack_range += value
        else:
            setattr(m, key, getattr(m, key, 0) + value)
    for aid in spec.get('abilities', ()):
        ab = MONSTER_SKILLS.get(aid)
        if not ab:
            continue
        if ab['type'] == 'active':
            scaled = scale_monster_active(aid, depth) or ab
            m.abilities.append({'id': aid, **scaled})
        else:
            # 被动技能 (如 魔王之心): 直接叠加到怪物属性
            _apply_monster_skills(m, (aid,), depth)
    enr = spec.get('enrage')
    if enr:
        m.enrage_pct, m.enrage_atk_pct = enr
    m.summons = [dict(s, done=False) for s in spec.get('summons', ())]
    m.deathrattle = spec.get('deathrattle', '')
    if depth >= REVIVE_LORD_DEPTH and kind == 'midboss':
        m.revives = 1
    profile = spec.get('profile')
    if not profile and kind == 'hidden_boss':
        profile = rng.choice(HIDDEN_BOSS_PROFILES)
    if profile:
        apply_profile(m, profile)
    _apply_skill_enhancements(m, depth)
    return m


def spawn_summon(rng, template_name, depth, x, y):
    """Boss 召唤的小怪 (普通等阶)。"""
    return make_monster(rng, TEMPLATE_BY_NAME[template_name], depth, x, y, 'normal')


def _apply_monster_skills(m, skill_ids, depth):
    """套用怪物技能: 被动按技能等级 (Lv.1~Lv.30) 缩放后叠加, 主动按等级缩放数值。

    被动技能也会记入 m.abilities (没有 kind, 怪物行动时会被跳过), 以便图鉴与界面展示。
    """
    lvl = monster_skill_level(depth)
    for sid in skill_ids:
        sk = MONSTER_SKILLS.get(sid)
        if not sk:
            continue
        if sk['type'] == 'passive':
            for key, value in scale_monster_passive(sid, lvl).items():
                if key == 'atk_pct':
                    m.atk = int(m.atk * (1 + value / 100))
                elif key == 'attack_range':
                    m.attack_range += value
                else:
                    setattr(m, key, getattr(m, key, 0) + value)
            m.abilities.append({'id': sid, **sk})
        else:
            scaled = scale_monster_active(sid, lvl) or sk
            m.abilities.append({'id': sid, **scaled})


def _apply_skill_enhancements(m, depth):
    """每 10 级一层额外增强: Lv10 暴击伤害减免, Lv20 技能伤害减免, Lv30 全伤害减免。"""
    mods, _notes = monster_skill_enhancements(monster_skill_level(depth))
    for key, value in mods.items():
        if key == 'skill_res':
            m.skill_res += value
        else:
            setattr(m, key, getattr(m, key, 0) + value)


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
