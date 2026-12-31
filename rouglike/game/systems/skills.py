# -*- coding: utf-8 -*-
"""技能规则: 目标选择、等级缩放、关键等级质变与效果描述。"""

from ..config import (SKILL_EVOLVE_COST_UP, SKILL_EVOLVE_LEVELS, SKILL_LEVEL_GROWTH,
                      STATUS_TURN_BONUS)
from ..data.classes import CLASSES, class_tier
from ..data.skills import (BOOL_BUFF_KEYS, DMG_LABELS, ELEMENT_LABELS, FLOAT_MODS, MOD_LABELS,
                           SKILL_CD_BASE, SKILLS, describe_mods, fused_parent_ids)

TARGET_LABELS = {
    'strike': '对相邻敌人',
    'nearest': '对射程内最近敌人',
    'nova': '对周围所有敌人',
    'volley': '对所有可见敌人',
    'multi': '对多个可见敌人',
    'buff': '自身增益',
    'heal': '自身治疗',
    'light': '照明',
    'purify': '净化',
    'summon': '召唤',
    'stealth': '潜行',
    'empower': '强化',
}
# 由 extra 文案描述、不在数值列表里重复显示的特殊字段
_HIDDEN_MOD_KEYS = {'see_monster_hp'}

# 技能可对怪物施加的临时减益 (字段 -> 显示名)
MONSTER_DEBUFF_LABELS = {
    'phys_res': '物理抗性', 'magic_res': '魔法抗性', 'elem_res': '元素抗性',
    'dodge': '闪避率', 'ranged_dodge': '远程闪避', 'crit_res': '暴击减免',
    'heal_res': '重伤', 'magic_reflect': '魔法反射',
    'phys_refract': '物理折射', 'magic_refract': '魔法折射',
}

# 伤害类技能 (会结算伤害); 其余为自身/辅助类技能
DAMAGE_KINDS = ('strike', 'nearest', 'nova', 'volley', 'multi')
SELF_KINDS = ('buff', 'heal', 'summon', 'stealth', 'light', 'purify', 'empower')

# 被动技能在关键等级获得的质变词条
PASSIVE_EVOLVE_MODS = {
    3: {'hit': 3},
    6: {'phys_pen': 3, 'magic_pen': 3},
    9: {'dmg_reduce': 4},
}
PASSIVE_EVOLVE_TEXT = {
    3: '新词条: 命中 +3%',
    6: '新词条: 物理/法术穿透 +3%',
    9: '新词条: 受到伤害 -4%',
}


def nearest_visible(player, monsters, visible, max_range):
    """范围内最近的可见怪物 (距离相同优先残血)。"""
    cands = [m for m in monsters
             if (m.x, m.y) in visible and max(abs(m.x - player.x), abs(m.y - player.y)) <= max_range]
    if not cands:
        return None
    return min(cands, key=lambda m: (max(abs(m.x - player.x), abs(m.y - player.y)), m.hp))


def select_targets(skill, player, monsters, visible, rng, range_bonus=0):
    """按技能类型选择目标, 返回 (目标列表, 错误信息)。

    错误信息为 None 表示可以施放; 自身/辅助类技能 (buff/heal/light/purify/summon/stealth)
    始终可施放。range_bonus 为技能射程加成 (如狂猎之心/求知之心的射程 +1)。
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
    # 自身/辅助类 (buff / heal / light / purify / summon / stealth / empower)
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


def debuff_turns(turns):
    """状态类减益的实际持续回合数 (基础回合 + STATUS_TURN_BONUS)。"""
    return turns + STATUS_TURN_BONUS


def scale_buffs(buffs, level):
    """增益效果: 数值随等级缩放, 持续回合延长 STATUS_TURN_BONUS。

    开关型状态 (物理免疫 / 潜行) 数值不缩放, 改为随技能等级缓慢延长持续回合。
    """
    out = []
    for k, v, turns in buffs:
        if k in BOOL_BUFF_KEYS:
            out.append((k, v, turns + max(0, level - 1) // 3))
        else:
            out.append((k, scale_int(v, level), turns + STATUS_TURN_BONUS))
    return out


def passive_mods(sid, level):
    """被动技能在该等级下提供的属性修正 (含关键等级质变的新词条)。"""
    sk = SKILLS.get(sid)
    if not sk or sk['type'] != 'passive':
        return {}
    out = {k: scale_value(k, v, level) for k, v in sk.get('mods', {}).items()}
    if sk.get('cat') == 'capstone':
        return out
    for milestone in SKILL_EVOLVE_LEVELS:
        if level >= milestone:
            for k, v in PASSIVE_EVOLVE_MODS.get(milestone, {}).items():
                out[k] = out.get(k, 0) + v
    return out


# ---------------- 关键等级质变与法力消耗 ----------------

def evolve_steps(level):
    """已达成的质变次数 (技能等级达到 3/6/9 各一次)。"""
    return sum(1 for m in SKILL_EVOLVE_LEVELS if level >= m)


# ---------------- 主动技能冷却 (低/高级/终级技能 cd 1/2/3, 满级后 -1) ----------------

def skill_owner_class(sid):
    """技能所属职业 id (无职业归属时返回 None)。"""
    sk = SKILLS.get(sid)
    if not sk:
        return None
    if sk.get('cls'):
        return sk['cls']
    for cid, cls in CLASSES.items():
        if sid in cls.get('skills', ()) or sid in cls.get('special', ()):
            return cid
    return None


def skill_tier(sid):
    """主动技能品阶: low 低级 (通用/基础职业) / high 高级 (二阶职业) / ultimate 终级 (三转/满层)。"""
    sk = SKILLS.get(sid)
    if not sk:
        return 'low'
    cat = sk.get('cat', 'class')
    if cat == 'capstone':
        return 'ultimate'
    if cat == 'fused':
        parents = fused_parent_ids(sid)
        return skill_tier(parents[0]) if parents else 'high'
    if cat in ('generic', 'race'):
        return 'low'
    owner = skill_owner_class(sid)
    tier = class_tier(owner) if owner else 1
    if tier >= 3:
        return 'ultimate'
    return 'high' if tier == 2 else 'low'


def skill_cooldown(sid, level, max_level=None):
    """主动技能的冷却回合数: 低级/高级/终级 = 1/2/3 回合, 满级后各 -1 回合 (被动返回 0)。"""
    sk = SKILLS.get(sid)
    if not sk or sk.get('type') != 'active':
        return 0
    base = SKILL_CD_BASE.get(skill_tier(sid), 1)
    if max_level is not None and level >= max_level:
        return max(0, base - 1)
    return base


def skill_cost(sid, level):
    """技能在当前等级的法力消耗: 每次质变后 +SKILL_EVOLVE_COST_UP。"""
    sk = SKILLS.get(sid)
    if not sk or sk.get('type') != 'active':
        return 0
    base = sk.get('cost', 0)
    if not base:
        return 0
    return base + SKILL_EVOLVE_COST_UP * evolve_steps(level)


def _extend_turns(eff, extra):
    if eff.get('buffs'):
        eff['buffs'] = [(k, v, t + extra) for k, v, t in eff['buffs']]
    for key in ('summon_turns', 'stealth_turns'):
        if eff.get(key):
            eff[key] += extra


def _apply_evolve_override(eff, milestone, override):
    """应用 data 中的自定义质变 (字段为增量, note 为说明)。"""
    for key, value in override.items():
        if key == 'note':
            continue
        if key == 'turns':
            _extend_turns(eff, value)
        elif key == 'buffs_add':
            eff['buffs'] = list(eff.get('buffs', [])) + [tuple(b) for b in value]
        elif key == 'mult':
            eff['mult'] = round(eff.get('mult', 1.0) + value, 3)
        elif key in ('hp_cost', 'drain', 'stun', 'range', 'radius', 'count', 'bonus', 'heal',
                     'heal_pct', 'hp_scale', 'stealth_turns', 'stealth_bonus', 'stealth_mult',
                     'summon_turns', 'summon_pct', 'summon_count', 'empower_pct', 'mp_refund'):
            eff[key] = eff.get(key, 0) + value
    return override.get('note') or '质变'


def _apply_generic_evolve(eff, sk, milestone):
    """通用质变规则; 返回本次质变的说明文本。"""
    kind = sk.get('kind')
    if kind in DAMAGE_KINDS:
        if milestone == 3:
            if kind == 'nearest':
                eff['range'] = eff.get('range', 1) + 1
                return '射程 +1'
            if kind == 'nova':
                eff['radius'] = eff.get('radius', 1) + 1
                return '半径 +1'
            if kind == 'multi':
                eff['count'] = eff.get('count', 3) + 1
                return '目标 +1'
            eff['mult'] = eff.get('mult', 1.0) * 1.1
            return '基础伤害 +10%'
        if milestone == 6:
            eff['drain'] = eff.get('drain', 0) + 12
            if eff.get('debuff'):
                dk, dv, dt = eff['debuff']
                eff['debuff'] = (dk, dv + 6, dt + 1)
                return '新词条: 减益加深 (+6, +1 回合) + 吸血 +12%'
            key = 'magic_res' if sk.get('dmg_type') == 'magic' else 'phys_res'
            eff['debuff'] = (key, 8, 3)
            return '新词条: 破甲 (目标抗性 -8, 3 回合) + 吸血 +12%'
        eff['stun'] = max(eff.get('stun', 0), 1)
        eff['buffs'] = list(eff.get('buffs', [])) + [('skill_crit', 10, 2 + STATUS_TURN_BONUS)]
        return '新词条: 眩晕 1 回合 + 施放后技能暴击 +10%'
    if kind == 'buff':
        if milestone in (3, 6):
            _extend_turns(eff, 2)
            return '增益持续 +2 回合'
        eff['buffs'] = list(eff.get('buffs', [])) + [('skill_crit', 10, 2 + STATUS_TURN_BONUS)]
        return '新词条: 施放后技能暴击 +10%'
    if kind == 'heal':
        if milestone in (3, 6):
            eff['heal_pct'] = eff.get('heal_pct', 0) + 15
            return '治疗量 +15%'
        eff['buffs'] = list(eff.get('buffs', [])) + [('dmg_reduce', 20, 3 + STATUS_TURN_BONUS)]
        return '新词条: 治疗同时获得受伤减免 +20%'
    if kind == 'summon':
        if milestone == 3:
            eff['summon_turns'] = eff.get('summon_turns', 3) + 2
            return '元素体持续 +2 回合'
        if milestone == 6:
            eff['summon_pct'] = eff.get('summon_pct', 30) + 10
            return '元素体伤害 +10%'
        eff['summon_count'] = eff.get('summon_count', 1) + 1
        return '额外召唤 1 个元素体'
    if kind == 'stealth':
        if milestone == 6:
            eff['stealth_bonus'] = eff.get('stealth_bonus', 0) + 50
            return '潜行增伤 +50%'
        eff['stealth_turns'] = eff.get('stealth_turns', 2) + 1
        return '潜行持续 +1 回合'
    # light / purify / empower: 每次质变回复法力并强化效果
    refund = {3: 6, 6: 10, 9: 14}.get(milestone, 0)
    eff['mp_refund'] = eff.get('mp_refund', 0) + refund
    return f'施放后回复 {refund} 点法力'


def _apply_evolve(eff, sk, milestone):
    override = (sk.get('evolve') or {}).get(milestone)
    if override:
        text = _apply_evolve_override(eff, milestone, override)
    else:
        text = _apply_generic_evolve(eff, sk, milestone)
    eff.setdefault('evolve_notes', []).append(f'Lv.{milestone} 质变: {text}')


def evolution_notes(sid, level):
    """技能已达成的质变 [(等级, 说明), ...] (说明不含 'Lv.N 质变: ' 前缀)。"""
    sk = SKILLS.get(sid)
    if not sk:
        return []
    out = []
    for milestone in SKILL_EVOLVE_LEVELS:
        if level < milestone:
            break
        if sk['type'] == 'passive':
            if sk.get('cat') == 'capstone':
                continue
            out.append((milestone, PASSIVE_EVOLVE_TEXT.get(milestone, '')))
        else:
            probe = {'type': 'active', 'kind': sk.get('kind'), 'dmg_type': sk.get('dmg_type'),
                     'mult': sk.get('mult', 1.0), 'buffs': list(scale_buffs(sk.get('buffs', ()), level)),
                     'debuff': sk.get('debuff'), 'evolve_notes': []}
            _apply_evolve(probe, sk, milestone)
            prefix = f'Lv.{milestone} 质变: '
            note = probe['evolve_notes'][-1]
            out.append((milestone, note[len(prefix):] if note.startswith(prefix) else note))
    return out


def evolutions(sid, level):
    """技能已达成的质变列表 [(等级, 'Lv.N 质变: 说明'), ...]。"""
    return [(m, f'Lv.{m} 质变: {note}') for m, note in evolution_notes(sid, level)]


def effective_skill(sid, level):
    """技能在当前等级下的最终数值 (已含等级缩放与关键等级质变, 供施放与描述使用)。"""
    sk = SKILLS.get(sid)
    if not sk:
        return {}
    lvl = max(1, int(level))
    if sk['type'] == 'passive':
        return sk
    eff = dict(sk)
    eff['cost'] = skill_cost(sid, lvl)
    if sk.get('mult'):
        eff['mult'] = scale_mult(sk['mult'], lvl)
    if sk.get('bonus'):
        eff['bonus'] = scale_int(sk['bonus'], lvl)
    if sk.get('heal_pct'):
        eff['heal_pct'] = scale_int(sk['heal_pct'], lvl)
    if sk.get('heal'):
        eff['heal'] = scale_int(sk['heal'], lvl)
    if sk.get('dot'):
        eff['dot'] = scale_dot(sk['dot'], lvl)
    if sk.get('debuff'):
        key, value, turns = sk['debuff']
        eff['debuff'] = (key, scale_int(value, lvl), debuff_turns(turns))
    eff['buffs'] = scale_buffs(sk.get('buffs', ()), lvl)
    if sk.get('stealth_turns'):
        eff['stealth_turns'] = sk['stealth_turns'] + max(0, lvl - 1) // 3
    eff['evolve_notes'] = []
    for milestone in SKILL_EVOLVE_LEVELS:
        if lvl < milestone:
            break
        _apply_evolve(eff, sk, milestone)
    return eff


def skill_type_label(sk):
    """技能类型标签 (用于界面显示): 真实 / 法术·火 / 物理 / 被动 / 辅助 等。"""
    if sk['type'] != 'active':
        return '被动'
    if sk.get('kind') in SELF_KINDS and not sk.get('mult'):
        return '辅助'
    dmg = sk.get('dmg_type', 'physical')
    label = DMG_LABELS.get(dmg, dmg)
    element = ELEMENT_LABELS.get(sk.get('element'))
    if element:
        label += f'·{element}'
    return label


def describe_skill(sid, level=1, range_bonus=0, with_evolve=True):
    """技能在当前等级下的效果描述 (数值随等级与关键等级质变换算)。

    with_evolve=False 时不拼接质变说明 (调用方自行把质变单独成行显示)。
    """
    sk = SKILLS.get(sid)
    if not sk:
        return ''
    if sk['type'] == 'passive':
        mods = passive_mods(sid, level)
        parts = [describe_mods({k: v}) for k, v in mods.items()
                 if v and k not in _HIDDEN_MOD_KEYS]
        if sk.get('extra'):
            parts.append(sk['extra'])
        if with_evolve:
            for _m, text in evolutions(sid, level):
                parts.append(text)
        return ', '.join(p for p in parts if p) or sk.get('desc', '')

    eff = effective_skill(sid, level)
    parts = []
    if eff.get('mult'):
        parts.append(f'伤害 {int(round(eff["mult"] * 100))}%')
    if eff.get('bonus'):
        parts.append(f'额外 +{eff["bonus"]}')
    if eff.get('hp_cost'):
        parts.append(f'消耗 {eff["hp_cost"]}% 最大生命')
    if eff.get('hp_scale'):
        parts.append(f'附加 消耗生命×{int(round(eff["hp_scale"] * 100))}% 伤害')
    if eff.get('hits', 1) > 1:
        parts.append(f'{eff["hits"]} 段攻击')
    if eff.get('def_scale'):
        parts.append(f'附加 {int(round(eff["def_scale"] * 100))}% 防御伤害')
    if eff.get('heal_pct'):
        parts.append(f'回复 {eff["heal_pct"]}% 最大生命')
    if eff.get('heal'):
        parts.append(f'回复 {eff["heal"]} 点生命')
    if eff.get('drain'):
        parts.append(f'吸血 {eff["drain"]}%')
    if eff.get('stun'):
        parts.append(f'眩晕 {eff["stun"]} 回合')
    if eff.get('dot'):
        turns, dmg = eff['dot']
        parts.append(f'持续伤害 {turns} 回合 (每回合 {dmg})')
    if eff.get('debuff'):
        key, value, turns = eff['debuff']
        label = MONSTER_DEBUFF_LABELS.get(key, key)
        parts.append(f'使目标{label} -{value} ({turns} 回合)')
    for k, v, turns in eff.get('buffs', ()):
        if k in BOOL_BUFF_KEYS:
            label = '物理免疫' if k == 'phys_immune' else MOD_LABELS.get(k, k)
            parts.append(f'{label} {turns} 回合')
        else:
            parts.append(f'{MOD_LABELS.get(k, k)} +{v} {turns} 回合')
    kind = eff.get('kind')
    if kind in ('light', 'purify') and sk.get('desc'):
        parts.insert(0, sk['desc'])
    if eff.get('range'):
        parts.append(f'射程 {eff["range"] + range_bonus}')
    if kind == 'nova':
        parts.append(f'半径 {eff.get("radius", 1)} 格')
    if kind == 'multi':
        parts.append(f'最多 {eff.get("count", 3)} 个目标')
    if kind == 'summon':
        parts.append(f'元素体 {eff.get("summon_count", 1)} 个, 持续 {eff.get("summon_turns", 3)} 回合, '
                     f'每回合 {eff.get("summon_pct", 30)}% 法伤')
    if kind == 'stealth':
        parts.append(f'潜行 {eff.get("stealth_turns", 2)} 回合, 首次攻击 +'
                     f'{100 + eff.get("stealth_bonus", 0)}% 伤害')
    if kind == 'empower':
        parts.append(f'消耗 1 点神力, 下一击 +{eff.get("empower_pct", 50)}% 伤害')
    if eff.get('mp_refund'):
        parts.append(f'回复 {eff["mp_refund"]} 法力')
    if with_evolve:
        for note in eff.get('evolve_notes', ()):
            parts.append(note)
    target = TARGET_LABELS.get(kind)
    dmg_label = skill_type_label(sk)
    prefix = f'[{dmg_label}] ' + (f'{target}: ' if target else '')
    return prefix + ', '.join(parts) if parts else sk.get('desc', '')
