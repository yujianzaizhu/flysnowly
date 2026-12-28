# -*- coding: utf-8 -*-
"""技能规则: 目标选择与等级效果缩放。"""

from ..config import SKILL_LEVEL_GROWTH
from ..data.skills import DMG_LABELS, ELEMENT_LABELS, FLOAT_MODS, MOD_LABELS, SKILLS, describe_mods

TARGET_LABELS = {
    'strike': '对相邻敌人',
    'nearest': '对射程内最近敌人',
    'nova': '对周围所有敌人',
    'volley': '对所有可见敌人',
    'multi': '对多个可见敌人',
    'buff': '自身增益',
    'heal': '自身治疗',
}
# 由 extra 文案描述、不在数值列表里重复显示的特殊字段
_HIDDEN_MOD_KEYS = {'see_monster_hp'}


def nearest_visible(player, monsters, visible, max_range):
    """范围内最近的可见怪物 (距离相同优先残血)。"""
    cands = [m for m in monsters
             if (m.x, m.y) in visible and max(abs(m.x - player.x), abs(m.y - player.y)) <= max_range]
    if not cands:
        return None
    return min(cands, key=lambda m: (max(abs(m.x - player.x), abs(m.y - player.y)), m.hp))


def select_targets(skill, player, monsters, visible, rng, range_bonus=0):
    """按技能类型选择目标, 返回 (目标列表, 错误信息)。

    错误信息为 None 表示可以施放; buff / heal 类技能始终可施放。
    range_bonus 为技能射程加成 (如狂猎之心/求知之心的射程 +1)。
    """
    kind = skill['kind']
    name = skill['name']
    if kind == 'strike':
        adj = [m for m in monsters if max(abs(m.x - player.x), abs(m.y - player.y)) == 1]
        if not adj:
            return [], f'【{name}】需要相邻的敌人!'
        return [min(adj, key=lambda m: m.hp)], None
    if kind == 'nearest':
        m = nearest_visible(player, monsters, visible, skill.get('range', 6) + range_bonus)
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


def scale_value(key, value, level):
    """按技能等级缩放 (小数型修正保留小数, 避免 0.2 被取整成 1)。"""
    if not value:
        return 0
    if key in FLOAT_MODS:
        return max(0.1, round(value * level_factor(level), 2))
    return scale_int(value, level)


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
    return {k: scale_value(k, v, level) for k, v in sk['mods'].items()}


def skill_type_label(sk):
    """技能类型标签 (用于界面显示): 真实 / 法术·火 / 物理 / 被动 等。"""
    if sk['type'] != 'active':
        return '被动'
    dmg = sk.get('dmg_type', 'physical')
    label = DMG_LABELS.get(dmg, dmg)
    element = ELEMENT_LABELS.get(sk.get('element'))
    if element:
        label += f'·{element}'
    return label


def describe_skill(sid, level=1, range_bonus=0):
    """技能在当前等级下的效果描述 (数值随等级换算)。"""
    sk = SKILLS.get(sid)
    if not sk:
        return ''
    if sk['type'] == 'passive':
        mods = passive_mods(sid, level)
        parts = [describe_mods({k: v}) for k, v in mods.items()
                 if v and k not in _HIDDEN_MOD_KEYS]
        if sk.get('extra'):
            parts.append(sk['extra'])
        return ', '.join(parts) or sk.get('desc', '')

    parts = []
    if sk.get('mult'):
        parts.append(f'伤害 {int(round(scale_mult(sk["mult"], level) * 100))}%')
    if sk.get('bonus'):
        parts.append(f'额外 +{scale_int(sk["bonus"], level)}')
    if sk.get('hits', 1) > 1:
        parts.append(f'{sk["hits"]} 段攻击')
    if sk.get('def_scale'):
        parts.append(f'附加 {sk["def_scale"] * 100}% 防御伤害')
    if sk.get('heal_pct'):
        parts.append(f'回复 {scale_int(sk["heal_pct"], level)}% 最大生命')
    if sk.get('heal'):
        parts.append(f'回复 {scale_int(sk["heal"], level)} 点生命')
    if sk.get('drain'):
        parts.append(f'吸血 {sk["drain"]}%')
    if sk.get('stun'):
        parts.append(f'眩晕 {sk["stun"]} 回合')
    if sk.get('dot'):
        turns, dmg = scale_dot(sk['dot'], level)
        parts.append(f'持续伤害 {turns} 回合 (每回合 {dmg})')
    for k, v, turns in scale_buffs(sk.get('buffs', ()), level):
        parts.append(f'{MOD_LABELS.get(k, k)} +{v}% {turns} 回合')
    kind = sk.get('kind')
    if sk.get('range'):
        parts.append(f'射程 {sk["range"] + range_bonus}')
    if kind == 'nova':
        parts.append(f'半径 {sk.get("radius", 1)} 格')
    if kind == 'multi':
        parts.append(f'最多 {sk.get("count", 3)} 个目标')
    target = TARGET_LABELS.get(kind)
    dmg_label = skill_type_label(sk)
    prefix = f'[{dmg_label}] ' + (f'{target}: ' if target else '')
    return prefix + ', '.join(parts) if parts else sk.get('desc', '')
