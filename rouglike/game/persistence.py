# -*- coding: utf-8 -*-
"""存档系统: 把关卡/角色/怪物/物品/RNG 状态序列化为 JSON, 支持继续游戏。

存档文件默认位于用户目录 ~/.rouglike_save.json, 可用环境变量 ROUGLIKE_SAVE
或传入 path 指定路径。
"""

import dataclasses
import json
import os
import random
from collections import deque

from .config import HAZARD, HAZARD_TURNS, LOG_LINES, floor_move_limit
from .core.entities import Item, Monster, Player
from .data.skills import ensure_fused_skill, new_mods

SAVE_VERSION = 5   # 5: 二级/三级职业特色技能、技能质变、三转满层职业技能(复活/技能融合/猎杀); 旧存档不再兼容
ENV_PATH = 'ROUGLIKE_SAVE'


def save_path(path=None):
    """存档文件路径: 显式路径 > 环境变量 > 用户目录默认文件。"""
    return path or os.environ.get(ENV_PATH) or os.path.join(os.path.expanduser('~'),
                                                           '.rouglike_save.json')


def has_save(path=None):
    return os.path.exists(save_path(path))


def clear_save(path=None):
    """删除存档 (死亡 / 通关 / 开始新游戏时调用)。"""
    try:
        os.remove(save_path(path))
    except OSError:
        pass


def _rng_to_json(state):
    version, internal, gauss = state
    return {'version': version, 'internal': list(internal), 'gauss': gauss}


def _rng_from_json(data):
    return (data['version'], tuple(data['internal']), data['gauss'])


def save_game(game, path=None):
    """保存当前进度; 有覆盖面板打开或已结束(死亡/胜利)时返回 False。"""
    if game.overlay is not None:
        return False
    if game.status not in ('running', 'quit'):
        return False
    data = {
        'version': SAVE_VERSION,
        'depth': game.depth,
        'status': game.status,
        'grid': [''.join(row) for row in game.grid],
        'explored': [list(pos) for pos in sorted(game.explored)],
        'merchant': list(game.merchant) if game.merchant else None,
        'merchant_seen': bool(game.merchant_seen),
        'floor_turns': int(getattr(game, 'floor_turns', 0)),
        'floor_limit': int(getattr(game, 'floor_limit', 0)),
        'cleared_announced': bool(getattr(game, 'cleared_announced', False)),
        'hazards': [[x, y, turns] for (x, y), turns in sorted(getattr(game, 'hazards', {}).items())],
        'shop': game.shop,
        'dungeon': getattr(game, 'dungeon', None),
        'messages': [list(m) for m in game.messages],
        'player': dataclasses.asdict(game.player),
        'monsters': [dataclasses.asdict(m) for m in game.monsters],
        'items': [{'x': it.x, 'y': it.y, 'kind': it.kind, 'value': it.value,
                   'payload': it.payload} for it in game.items],
        'rng': _rng_to_json(game.rng.getstate()),
    }
    path = save_path(path)
    tmp = path + '.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def load_game(path=None):
    """读取存档并还原为 Game 对象; 没有存档或文件损坏时返回 None。"""
    try:
        with open(save_path(path), 'r', encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get('version') != SAVE_VERSION:
        return None
    try:
        return _build_game(data)
    except (KeyError, TypeError, ValueError):
        return None


def _construct(cls, raw):
    names = {f.name for f in dataclasses.fields(cls)}
    return cls(**{k: v for k, v in raw.items() if k in names})


def _build_player(raw):
    p = _construct(Player, raw)
    # __post_init__ 会把 hp/mp/exp_next 重置为满值/默认值, 这里恢复存档里的实际数值
    for key in ('hp', 'mp', 'exp_next'):
        if key in raw:
            setattr(p, key, raw[key])
    for key, default in new_mods().items():
        p.mods.setdefault(key, default)
    # 融合技能是运行时动态注册的: 读档时按 id 重建技能定义
    for sid in list(p.skills):
        if sid.startswith('fused_'):
            ensure_fused_skill(sid)
    from .systems import capstone
    from .systems import equipment as equip_sys
    capstone.refresh_hunt_mods(p)
    equip_sys.normalize_artifacts(p)      # 旧存档神器: 按品质校正全抗性/神力增幅点数
    return p


def _build_game(data):
    from .game import Game
    game = Game.__new__(Game)
    game.rng = random.Random()
    game.rng.setstate(_rng_from_json(data['rng']))
    game.player = _build_player(data['player'])
    game.messages = deque((tuple(m) for m in data.get('messages', [])), maxlen=LOG_LINES)
    status = data.get('status', 'running')
    game.status = 'running' if status == 'quit' else status
    game.depth = int(data.get('depth', 1))
    game.grid = [list(row) for row in data['grid']]
    game.explored = {(int(x), int(y)) for x, y in data.get('explored', [])}
    game.visible = set()
    merchant = data.get('merchant')
    game.merchant = tuple(merchant) if merchant else None
    game.merchant_seen = bool(data.get('merchant_seen'))
    game.floor_turns = int(data.get('floor_turns', 0))
    game.floor_limit = int(data.get('floor_limit') or floor_move_limit(game.depth))
    game.cleared_announced = bool(data.get('cleared_announced', False))
    raw_hazards = data.get('hazards')
    if raw_hazards is not None:
        game.hazards = {(int(x), int(y)): int(turns) for x, y, turns in raw_hazards
                        if int(turns) > 0}
    else:
        # 旧存档没有地形倒计时: 地图上的酸液按完整时长重新计时
        game.hazards = {(x, y): HAZARD_TURNS
                        for y, row in enumerate(game.grid)
                        for x, tile in enumerate(row) if tile == HAZARD}
    game.shop = data.get('shop')
    game.dungeon = data.get('dungeon')
    game.monsters = [_construct(Monster, m) for m in data.get('monsters', [])]
    game.items = [Item(int(it['x']), int(it['y']), it['kind'], int(it.get('value', 0)),
                       payload=it.get('payload')) for it in data.get('items', [])]
    from .systems import equipment as equip_sys
    equip_sys.remove_legacy_mana_shield(game.player, game.items, game.shop)
    game.overlay = None
    game.overlay_queue = deque()
    game._fresh_cooldowns = set()
    game.death_cause = ''
    game.update_fov()
    return game
