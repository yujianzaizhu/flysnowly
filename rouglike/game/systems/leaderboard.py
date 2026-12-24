# -*- coding: utf-8 -*-
"""通关积分与本地排行榜: 积分计算、读写排行榜文件。

仅在通关 (击败魔王) 时记录, 失败不产生排行榜记录。
排行榜默认保存在用户目录 ~/.rouglike_leaderboard.json,
可用环境变量 ROUGLIKE_LEADERBOARD 指定路径 (便于测试/多存档)。
"""

import json
import os
import time

from ..config import LEADERBOARD_SIZE
from ..data.classes import CLASSES
from . import equipment as equip_sys

DEFAULT_NAME = '无名冒险者'
ENV_PATH = 'ROUGLIKE_LEADERBOARD'
MAX_ENTRIES = 50


def leaderboard_path(path=None):
    """排行榜文件路径: 显式路径 > 环境变量 > 用户目录默认文件。"""
    return path or os.environ.get(ENV_PATH) or os.path.join(os.path.expanduser('~'),
                                                           '.rouglike_leaderboard.json')


def compute_score(player, depth):
    """通关积分: 深度 / 等级 / 击杀 / 金币 / 装备评分 / 技能等级综合。"""
    score = depth * 120 + player.lvl * 90 + player.kills * 12 + player.gold // 2
    score += sum(equip_sys.item_score(item) for item in player.equipment.values()) * 2
    score += sum(player.skill_levels.values()) * 30
    return int(score)


def load_scores(path=None):
    """读取排行榜 (按积分从高到低); 文件不存在或损坏时返回空列表。"""
    try:
        with open(leaderboard_path(path), 'r', encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    entries = [dict(e) for e in data
               if isinstance(e, dict) and isinstance(e.get('score'), (int, float))]
    entries.sort(key=lambda e: e['score'], reverse=True)
    return entries[:MAX_ENTRIES]


def save_score(entry, path=None):
    """写入一条通关记录, 返回排序后的完整排行榜 (含刚写入的 entry 对象)。"""
    entries = load_scores(path) + [entry]
    entries.sort(key=lambda e: e['score'], reverse=True)
    entries = entries[:MAX_ENTRIES]
    try:
        with open(leaderboard_path(path), 'w', encoding='utf-8') as f:
            json.dump(entries, f, ensure_ascii=False, indent=2)
    except OSError:
        pass
    return entries


def make_entry(player, depth, name='', cls_name=None):
    """生成一条通关记录 (署名 + 成绩 + 积分)。"""
    if cls_name is None:
        cls_name = CLASSES[player.cls]['name'] if player.cls else '流浪者'
    return {
        'name': (name or '').strip() or DEFAULT_NAME,
        'score': compute_score(player, depth),
        'cls': cls_name,
        'lvl': player.lvl,
        'kills': player.kills,
        'gold': player.gold,
        'depth': depth,
        'date': time.strftime('%Y-%m-%d %H:%M'),
    }


def record_win(game, name='', path=None):
    """通关结算: 生成署名记录并写入排行榜。返回 (当前记录, 排行榜前 N 名)。"""
    p = game.player
    entry = make_entry(p, game.depth, name)
    board = save_score(entry, path)
    entry['rank'] = next((i for i, e in enumerate(board, 1) if e is entry), None)
    return entry, board[:LEADERBOARD_SIZE]
