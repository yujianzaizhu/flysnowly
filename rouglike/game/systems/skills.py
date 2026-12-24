# -*- coding: utf-8 -*-
"""技能规则: 目标选择与等级效果缩放。"""

from ..config import SKILL_LEVEL_GROWTH
from ..data.skills import SKILLS


def nearest_visible(player, monsters, visible, max_range):
    """范围内最近的可见怪物 (距离相同优先残血)。"""
    cands = [m for m in monsters
             if (m.x, m.y) in visible and max(abs(m.x - player.x), abs(m.y - player.y)) <= max_range]
    if not cands:
        return None
    return min(cands, key=lambda m: (max(abs(m.x - player.x), abs(m.y - player.y)), m.hp))


def select_targets(skill, player, monsters, visible, rng):
    """按技能类型选择目标, 返回 (目标列表, 错误信息)。

    错误信息为 None 表示可以施放; buff / heal 类技能始终可施放。
    """
    kind = skill['kind']
    name = skill['name']
    if kind == 'strike':
        adj = [m for m in monsters if max(abs(m.x - player.x), abs(m.y - player.y)) == 1]
        if not adj:
            return [], f'【{name}】需要相邻的敌人!'
        return [min(adj, key=lambda m: m.hp)], None
    if kind == 'nearest':
        m = nearest_visible(player, monsters, visible, skill.get('range', 6))
        if m is None:
            return [], f'【{name}】范围内没有敌人!'
        return [m], None
    if kind == 'nova':
        radius = skill.get('radius', 1)
        targets = [m for m in monsters if max(abs(m.x - player.x), abs(m.y - player.y)) <= radius]
        if not targets and not skill.get('buffs'):
            return [], f'【{name}】范围内没有敌人!'
        return targets, None
    if kind == 'volley':
        targets = [m for m in monsters if (m.x, m.y) in visible]
        if not targets and not skill.get('buffs'):
            return [], f'【{name}】视野内没有敌人!'
        return targets, None
    if kind == 'multi':
        vis = [m for m in monsters if (m.x, m.y) in visible]
        if not vis:
            return [], f'【{name}】视野内没有敌人!'
        count = skill.get('count', 3)
        return (vis if len(vis) <= count else rng.sample(vis, count)), None
    # buff / heal
    return [], None


# ---------------- 技能等级缩放 ----------------

def level_factor(level):
    """技能等级倍率: 1 级为 1.0, 每升 1 级效果 +15%。"""
    return 1 + SKILL_LEVEL_GROWTH * max(0, level - 1)


def scale_int(value, level):
    if not value:
        return 0
    return max(1, int(round(value * level_factor(level))))


def scale_mult(mult, level):
    return mult * level_factor(level)


def scale_dot(dot, level):
    turns, dmg = dot
    return (turns, scale_int(dmg, level))


def scale_buffs(buffs, level):
    return [(k, scale_int(v, level), turns) for k, v, turns in buffs]


def passive_mods(sid, level):
    """被动技能在该等级下提供的属性修正。"""
    sk = SKILLS.get(sid)
    if not sk or sk['type'] != 'passive':
        return {}
    return {k: scale_int(v, level) for k, v in sk['mods'].items()}

