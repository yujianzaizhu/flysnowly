# -*- coding: utf-8 -*-
"""副本 (dungeon instance) 生成: 副本守门人、两层副本关卡与副本怪物。

- 前三个副本 (亡灵古牢 / 灵魂之森 / 巨龙巢穴):
      第 1 层: 3 个小首领 + 层数×5 的各类兵 (种族 + 职业: 弓手/刺客/法师/骑兵/战士)
      第 2 层: 4 个首领 (分布在不同房间) + 每个首领带 层数/5 只高级怪 (精英)
- 遗失战场 (25 层):
      第 1 层: 10 个「堕落·泰坦」(满阶职业, 满级技能, 泰坦种族技能: 5 全抗性 + 5 神力增幅)
      第 2 层: 6 个「魔化·传奇」英雄 (每个三转满阶职业一名): 传奇之心 (10 全抗性 + 10 神力增幅)
              + 传奇职业技能 + 职业专属技能 + 满阶技能 + 6 项职业技能
副本怪物的经验与金币掉落减半; 第 2 层的楼梯是出口 (可提前离开副本)。
"""

from ..config import FLOOR, MAP_H, MAP_W, MAX_DEPTH, STAIRS
from ..data.dungeons import (DUNGEON_CLASS_LABELS, DUNGEON_CLASS_RANGE, DUNGEON_CLASS_SKILLS,
                             DUNGEON_CLASS_SYMBOLS, DUNGEON_CLASSES, DUNGEON_FLOORS,
                             DUNGEON_RACE_COLORS, DUNGEON_RACE_LABELS, DUNGEON_RACE_SKILLS,
                             DUNGEONS, FALLEN_FIELD, GATEKEEPERS, LEGEND_CAPSTONE_SKILLS,
                             LEGEND_CLASS_ACTIVES, LEGEND_CLASS_SKILLS_MAP, LEGEND_EXCLUSIVE_SKILLS,
                             LEGEND_HERO_NAMES, LEGEND_REVIVE_CLASSES, STEALTH_CLASSES,
                             TIER3_CLASS_LABELS, TIER3_CLASSES, TITAN_RACE_SKILLS)
from ..data.monsters import (BOSS_HIT_BASE, BOSS_HIT_DEPTH_STEP, GRUNT_PROFILES, MONSTER_HIT_BASE,
                             MONSTER_HIT_DEPTH_STEP, MONSTER_SKILL_MAX_LEVEL, boss_atk_mult,
                             boss_hp_mult, depth_atk, depth_gold, depth_hp, depth_xp,
                             monster_skill_level)
from .dungeon import (_apply_monster_skills, _apply_skill_enhancements, _generate_rooms,
                      _room_free_tile, apply_profile)
from .entities import Monster

TITAN_COUNT = 10           # 遗失战场第 1 层: 10 个堕落·泰坦
LEGEND_COUNT = 6           # 遗失战场第 2 层: 6 个魔化·传奇英雄 (每个满阶职业一名)
TROOPS_PER_DEPTH = 5       # 前三个副本第 1 层兵总数 = 层数 × 5
GUARDS_PER_DEPTH = 5       # 前三个副本第 2 层每个首领的高级怪数量 = 层数 / 5
DUNGEON_MOVE_MULT = 3      # 副本每层行动上限 = 普通层的 3 倍
DUNGEON_XP_GOLD_SCALE = 0.5   # 副本怪物的经验与金币掉落减半
TITAN_PATROL_RADIUS = 4    # 遗失战场第 1 层: 泰坦在出生点周围 4 格内随机游荡
LEGEND_PATROL_RADIUS = 6   # 遗失战场第 2 层: 传奇英雄在出生点周围 6 格内随机游荡


def make_gatekeeper(rng, depth, x, y):
    """副本守门人 (领主级): 击败后掉落对应副本的传送门; 非入口层返回 None。"""
    dungeon_id = DUNGEON_FLOORS.get(depth)
    if not dungeon_id:
        return None
    spec = GATEKEEPERS[dungeon_id]
    hp = max(1, int(round(depth_hp(depth) * boss_hp_mult(depth) * 0.7)))
    atk = max(1, int(round(depth_atk(depth) * boss_atk_mult(depth) * 0.9)))
    df = 2 + depth // 5
    xp = max(1, int(round(depth_xp(depth) * 3.0)))
    gold = max(1, int(round(depth_gold(depth) * 3.0)))
    m = Monster(x, y, spec['name'], spec['sym'], spec['color'], hp, hp, atk, df, xp, gold=gold,
                grade='lord', kind='gatekeeper', base_name=f'{DUNGEONS[dungeon_id]["name"]}守门人')
    m.skill_level = monster_skill_level(depth)
    m.attack_range = 1 + depth // 15
    m.hit = BOSS_HIT_BASE + depth // BOSS_HIT_DEPTH_STEP
    m.dungeon = dungeon_id
    _apply_monster_skills(m, spec.get('abilities', ()), depth)
    _apply_skill_enhancements(m, depth)
    apply_profile(m, spec.get('profile', 'balanced'))
    m.desc = (f'{DUNGEONS[dungeon_id]["name"]}的守门人: 击败后掉落通往【'
              f'{DUNGEONS[dungeon_id]["name"]}】的传送门')
    return m


def make_dungeon_monster(rng, dungeon_id, depth, x, y, race, cls, role='troop'):
    """副本兵 / 首领: 种族(亡灵/精灵/龙族) + 职业(弓手/刺客/法师/骑兵/战士)。

    role: troop 普通兵 / guard 高级怪(精英) / miniboss 第 1 层小首领 / boss 第 2 层首领
    """
    race_label = DUNGEON_RACE_LABELS.get(race, race)
    cls_label = DUNGEON_CLASS_LABELS.get(cls, cls)
    if role == 'troop':
        grade, hp_m, atk_m, df, xp_m, gold_m = 'normal', 0.85, 0.9, 0, 0.9, 0.9
        name, kind = f'{race_label}{cls_label}', 'dungeon_mob'
        sym = DUNGEON_CLASS_SYMBOLS.get(cls, 'u')
    elif role == 'guard':
        grade, hp_m, atk_m, df, xp_m, gold_m = 'elite', 1.3, 1.1, 1, 1.6, 1.6
        name, kind = f'{race_label}{cls_label}精锐', 'dungeon_mob'
        sym = DUNGEON_CLASS_SYMBOLS.get(cls, 'u')
    elif role == 'miniboss':
        grade = 'lord'
        hp_m, atk_m = boss_hp_mult(depth) * 0.45, boss_atk_mult(depth) * 0.85
        df, xp_m, gold_m = 2 + depth // 6, 3.0, 2.5
        name, kind = f'{race_label}{cls_label}首领', 'dungeon_boss'
        sym = DUNGEON_CLASS_SYMBOLS.get(cls, 'u').upper()
    else:   # boss
        grade = 'lord'
        hp_m, atk_m = boss_hp_mult(depth) * 0.7, boss_atk_mult(depth) * 0.95
        df, xp_m, gold_m = 2 + depth // 5, 5.0, 4.0
        name, kind = f'{race_label}{cls_label}统领', 'dungeon_boss'
        sym = DUNGEON_CLASS_SYMBOLS.get(cls, 'u').upper()
    hp = max(1, int(round(depth_hp(depth) * hp_m)))
    atk = max(1, int(round(depth_atk(depth) * atk_m)))
    # 副本的经验与金币掉落减半
    xp = max(1, int(round(depth_xp(depth) * xp_m * DUNGEON_XP_GOLD_SCALE)))
    gold = max(1, int(round(depth_gold(depth) * gold_m * DUNGEON_XP_GOLD_SCALE)))
    m = Monster(x, y, name, sym, DUNGEON_RACE_COLORS.get(race, 'white'), hp, hp, atk, max(0, df), xp,
                gold=gold, grade=grade, kind=kind, base_name=f'{race_label}{cls_label}')
    m.skill_level = monster_skill_level(depth)
    m.attack_range = max(1, DUNGEON_CLASS_RANGE.get(cls, 1) + depth // 15)
    m.hit = MONSTER_HIT_BASE + depth // MONSTER_HIT_DEPTH_STEP
    m.dungeon = dungeon_id
    m.legend_cls = cls
    m.stealth = cls in STEALTH_CLASSES
    _apply_monster_skills(m, (DUNGEON_RACE_SKILLS.get(race), DUNGEON_CLASS_SKILLS.get(cls)), depth)
    _apply_skill_enhancements(m, depth)
    m.species_skill = DUNGEON_CLASS_SKILLS.get(cls, '')
    m.race_skill = DUNGEON_RACE_SKILLS.get(race, '')
    if role in ('miniboss', 'boss'):
        apply_profile(m, rng.choice(GRUNT_PROFILES), 0.6)
        m.desc = f'{name}: 副本首领 ({race_label} + {cls_label})'
    return m


def make_titan(rng, depth, x, y, cls):
    """遗失战场第 1 层: 堕落·泰坦 — 满阶职业 + 满级技能 + 泰坦种族技能 (5 全抗性 + 5 神力增幅)。"""
    label = TIER3_CLASS_LABELS.get(cls, cls)
    hp = int(round(depth_hp(depth) * boss_hp_mult(depth) * 0.8))
    atk = int(round(depth_atk(depth) * boss_atk_mult(depth) * 0.9))
    df = 6 + depth // 4
    xp = max(1, int(round(depth_xp(depth) * 3.0 * DUNGEON_XP_GOLD_SCALE)))
    gold = max(1, int(round(depth_gold(depth) * 3.0 * DUNGEON_XP_GOLD_SCALE)))
    m = Monster(x, y, f'堕落·泰坦{label}', 'T', 'bright_magenta', hp, hp, atk, df, xp, gold=gold,
                grade='lord', kind='titan', base_name='堕落·泰坦')
    m.skill_level = MONSTER_SKILL_MAX_LEVEL
    m.attack_range = 2 + depth // 15
    m.hit = BOSS_HIT_BASE + depth // BOSS_HIT_DEPTH_STEP
    m.dungeon = FALLEN_FIELD
    m.legend_cls = cls
    m.home_x, m.home_y = x, y
    m.patrol_radius = TITAN_PATROL_RADIUS
    titan_skill = TITAN_RACE_SKILLS.get(cls, '')
    _apply_monster_skills(m, (titan_skill,) + tuple(LEGEND_CLASS_ACTIVES.get(cls, ())),
                          MONSTER_SKILL_MAX_LEVEL)
    _apply_skill_enhancements(m, MONSTER_SKILL_MAX_LEVEL)
    m.species_skill = titan_skill
    apply_profile(m, rng.choice(GRUNT_PROFILES), 0.6)
    m.desc = (f'堕落·泰坦{label}: 堕落满阶职业 (满级技能, 无职业专属技能与满阶技能); '
              f'泰坦种族技能【{label}】提供 5 点全抗性与 5 点神力增幅')
    return m


def make_legend(rng, depth, x, y, cls):
    """遗失战场第 2 层: 魔化·传奇英雄 — 满阶职业 + 传奇之心 + 传奇职业技能 + 职业专属 + 满阶技能。"""
    label = TIER3_CLASS_LABELS.get(cls, cls)
    hero = LEGEND_HERO_NAMES[TIER3_CLASSES.index(cls)] if cls in TIER3_CLASSES else '无名英雄'
    stat_depth = min(MAX_DEPTH, depth + 5)
    hp = int(round(depth_hp(stat_depth) * boss_hp_mult(stat_depth) * 1.05))
    atk = int(round(depth_atk(stat_depth) * boss_atk_mult(stat_depth) * 1.05))
    df = 8 + stat_depth // 4
    xp = max(1, int(round(depth_xp(stat_depth) * 3.5 * DUNGEON_XP_GOLD_SCALE)))
    gold = max(1, int(round(depth_gold(stat_depth) * 3.5 * DUNGEON_XP_GOLD_SCALE)))
    m = Monster(x, y, f'魔化·{hero}·{label}', 'L', 'bright_red', hp, hp, atk, df, xp, gold=gold,
                grade='lord', kind='legend', base_name='魔化·传奇英雄')
    m.skill_level = MONSTER_SKILL_MAX_LEVEL
    m.attack_range = 2 + stat_depth // 15
    m.hit = BOSS_HIT_BASE + stat_depth // BOSS_HIT_DEPTH_STEP
    m.dungeon = FALLEN_FIELD
    m.legend_cls = cls
    m.home_x, m.home_y = x, y
    m.patrol_radius = LEGEND_PATROL_RADIUS
    m.stealth = cls == 'shadow_dancer'
    m.revives = 1 if cls in LEGEND_REVIVE_CLASSES else 0
    skills = tuple(LEGEND_CLASS_ACTIVES.get(cls, ())) + (
        'legend_heart', LEGEND_CLASS_SKILLS_MAP.get(cls), LEGEND_EXCLUSIVE_SKILLS.get(cls),
        LEGEND_CAPSTONE_SKILLS.get(cls))
    _apply_monster_skills(m, skills, MONSTER_SKILL_MAX_LEVEL)
    _apply_skill_enhancements(m, MONSTER_SKILL_MAX_LEVEL)
    m.species_skill = LEGEND_CLASS_SKILLS_MAP.get(cls, '')
    m.race_skill = LEGEND_EXCLUSIVE_SKILLS.get(cls, '')
    apply_profile(m, 'final', 0.7)
    m.desc = (f'魔化·{hero}·{label}: 传奇英雄 (满阶职业, 满级技能, 拥有职业专属技能与满阶技能); '
              f'【传奇之心】提供 10 点全抗性与 10 点神力增幅, 并会施展多项职业技能')
    return m


def generate_dungeon_level(rng, dungeon_id, layer, depth):
    """生成副本的一层 (is_dungeon=True); 第 2 层的楼梯是副本出口。"""
    grid, rooms = _generate_rooms(rng)
    start = rooms[0].center()
    sx, sy = start
    blocked = {start}
    from .dungeon import Level
    level = Level(depth=depth, grid=grid, rooms=rooms, start=start, is_final=False,
                  is_dungeon=True, dungeon_id=dungeon_id, layer=layer)
    if layer == 1:
        stair_room = max(rooms[1:], key=lambda r: abs(r.center()[0] - sx) + abs(r.center()[1] - sy))
        stx, sty = _room_free_tile(stair_room, blocked)
        grid[sty][stx] = STAIRS
        level.stairs = (stx, sty)
        blocked.add((stx, sty))
    else:
        # 第 2 层的楼梯是出口: 放在出生房间内, 可随时提前离开副本
        stx, sty = _room_free_tile(rooms[0], blocked)
        grid[sty][stx] = STAIRS
        level.stairs = (stx, sty)
        blocked.add((stx, sty))
    if dungeon_id == FALLEN_FIELD:
        _populate_fallen_field(rng, level, layer, depth, blocked)
    else:
        _populate_dungeon(rng, level, dungeon_id, layer, depth, blocked)
    return level


def _place_in_room(rng, level, room, blocked):
    """在房间内随机找一个空闲地面格并标记占用; 没有则返回 None。"""
    cands = [(x, y) for y in range(room.y, room.y + room.h)
             for x in range(room.x, room.x + room.w)
             if 0 <= x < MAP_W and 0 <= y < MAP_H and level.grid[y][x] == FLOOR
             and (x, y) not in blocked]
    if not cands:
        return None
    pos = rng.choice(cands)
    blocked.add(pos)
    return pos


def _populate_dungeon(rng, level, dungeon_id, layer, depth, blocked):
    info = DUNGEONS[dungeon_id]
    race_pool = info.get('races') or ('undead',)
    rooms = list(level.rooms[1:])
    rng.shuffle(rooms)
    if layer == 1:
        classes = rng.sample(DUNGEON_CLASSES, min(3, len(DUNGEON_CLASSES)))
        for room, cls in zip(rooms[:3], classes):
            pos = _place_in_room(rng, level, room, blocked)
            if pos is None:
                continue
            level.monsters.append(make_dungeon_monster(
                rng, dungeon_id, depth, pos[0], pos[1], rng.choice(race_pool), cls, role='miniboss'))
        # 各类兵总数 = 层数 × 5 (种族 + 职业随机组合)
        total = depth * TROOPS_PER_DEPTH
        placed, attempts = 0, 0
        while placed < total and attempts < total * 60:
            attempts += 1
            room = rng.choice(level.rooms[1:])
            pos = _place_in_room(rng, level, room, blocked)
            if pos is None:
                continue
            if abs(pos[0] - level.start[0]) + abs(pos[1] - level.start[1]) < 6:
                blocked.discard(pos)
                continue
            level.monsters.append(make_dungeon_monster(
                rng, dungeon_id, depth, pos[0], pos[1], rng.choice(race_pool),
                rng.choice(DUNGEON_CLASSES), role='troop'))
            placed += 1
        level.dungeon_info = f'兵 {placed} 只 + 小首领 3 个'
    else:
        guards = max(1, depth // GUARDS_PER_DEPTH)
        for room in rooms[:4]:
            pos = _place_in_room(rng, level, room, blocked)
            if pos is None:
                continue
            cls = rng.choice(DUNGEON_CLASSES)
            level.monsters.append(make_dungeon_monster(
                rng, dungeon_id, depth, pos[0], pos[1], rng.choice(race_pool), cls, role='boss'))
            for _ in range(guards):
                gpos = _place_in_room(rng, level, room, blocked)
                if gpos is None:
                    break
                level.monsters.append(make_dungeon_monster(
                    rng, dungeon_id, depth, gpos[0], gpos[1], rng.choice(race_pool),
                    rng.choice(DUNGEON_CLASSES), role='guard'))
        level.dungeon_info = f'首领 4 个 (每个带 {guards} 只高级怪)'


def _populate_fallen_field(rng, level, layer, depth, blocked):
    rooms = list(level.rooms[1:])
    rng.shuffle(rooms)
    if layer == 1:
        for i in range(TITAN_COUNT):
            room = rooms[i % len(rooms)]
            pos = _place_in_room(rng, level, room, blocked)
            if pos is None:
                continue
            cls = rng.choice(TIER3_CLASSES)
            level.monsters.append(make_titan(rng, depth, pos[0], pos[1], cls))
        level.dungeon_info = f'堕落·泰坦 {TITAN_COUNT} 个'
    else:
        for i, cls in enumerate(TIER3_CLASSES[:LEGEND_COUNT]):
            room = rooms[i % len(rooms)]
            pos = _place_in_room(rng, level, room, blocked)
            if pos is None:
                continue
            level.monsters.append(make_legend(rng, depth, pos[0], pos[1], cls))
        level.dungeon_info = f'魔化·传奇英雄 {LEGEND_COUNT} 名 (每个满阶职业一名)'
