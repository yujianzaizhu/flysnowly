# -*- coding: utf-8 -*-
"""等级成长、转职、技能学习与升级规则。"""

from ..config import MAX_SKILL_LEVELS, PROMOTION_LEVELS, SKILL_REROLL_BASE
from ..data.classes import BASE_CLASSES, CLASSES
from ..data.skills import SKILLS
from .skills import passive_mods

# 关键等级 (转职) 的属性奖励
KEY_LEVEL_GAINS = {'base_max_hp': 24, 'base_atk': 5, 'base_df': 2, 'base_max_mp': 8}


def promotion_options(player, lvl):
    """该等级可选择的转职列表 (5 级三选一, 10/15 级按当前职业分支)。"""
    if lvl == 5:
        return list(BASE_CLASSES)
    if lvl in (10, 15) and player.cls:
        return list(CLASSES[player.cls].get('next', []))
    return []


def can_promote(player, lvl):
    return lvl in PROMOTION_LEVELS and bool(promotion_options(player, lvl))


def apply_key_level_up(player):
    """关键等级: 全属性提升并回满状态。"""
    for stat, gain in KEY_LEVEL_GAINS.items():
        setattr(player, stat, getattr(player, stat) + gain)
    player.hp = player.max_hp
    player.mp = player.max_mp


def apply_normal_level_up(player, rng):
    """普通升级: 随机两项属性提升并小回复, 返回提升描述文本。"""
    picked = rng.sample(['hp', 'atk', 'df', 'mp'], 2)
    parts = []
    for stat in picked:
        if stat == 'hp':
            v = rng.randint(10, 16)
            player.base_max_hp += v
            parts.append(f'生命 +{v}')
        elif stat == 'atk':
            v = rng.randint(2, 3)
            player.base_atk += v
            parts.append(f'攻击 +{v}')
        elif stat == 'df':
            player.base_df += 1
            parts.append('防御 +1')
        else:
            v = rng.randint(4, 7)
            player.base_max_mp += v
            parts.append(f'法力 +{v}')
    heal = min(max(1, player.max_hp // 4), player.max_hp - player.hp)
    player.hp += heal
    return ', '.join(parts)


# ---------------- 技能 ----------------

def skill_level(player, sid):
    return player.skill_levels.get(sid, 1)


def max_skill_level(sid):
    cat = SKILLS[sid].get('cat', 'class')
    return MAX_SKILL_LEVELS.get(cat, 5)


def roll_skill_options(player, class_id, rng):
    """为指定职业随机抽取 3 个未拥有的专属技能选项。"""
    pool = [sid for sid in CLASSES[class_id]['skills'] if sid not in player.skills]
    if len(pool) < 3:
        extra = [sid for sid in SKILLS if sid not in player.skills and sid not in pool
                 and SKILLS[sid].get('cat') in ('class', 'generic')]
        pool += extra
    return rng.sample(pool, min(3, len(pool)))


def _apply_passive_delta(player, sid, old_level, new_level):
    old_mods = passive_mods(sid, old_level) if old_level > 0 else {}
    new_mods = passive_mods(sid, new_level)
    for k in new_mods:
        player.mods[k] = player.mods.get(k, 0) - old_mods.get(k, 0) + new_mods[k]
    player.hp = min(player.hp, player.max_hp)
    player.mp = min(player.mp, player.max_mp)


def learn_skill(player, sid):
    """学习新技能 (等级 1); 已拥有则升级。

    返回 ('learned' | 'upgraded' | 'maxed', skill)。
    """
    sk = SKILLS[sid]
    if sid in player.skills:
        return upgrade_skill(player, sid)
    player.skills.append(sid)
    player.skill_levels[sid] = 1
    if sk['type'] == 'passive':
        _apply_passive_delta(player, sid, 0, 1)
    return 'learned', sk


def upgrade_skill(player, sid):
    """技能等级 +1 (不超过该分类上限)。返回 ('upgraded' | 'maxed', skill)。"""
    sk = SKILLS[sid]
    lvl = skill_level(player, sid)
    if lvl >= max_skill_level(sid):
        return 'maxed', sk
    player.skill_levels[sid] = lvl + 1
    if sk['type'] == 'passive':
        _apply_passive_delta(player, sid, lvl, lvl + 1)
    return 'upgraded', sk


def skill_reroll_cost(rerolls):
    """技能选项重新随机的费用 (逐次递增)。"""
    return SKILL_REROLL_BASE + 10 * rerolls
