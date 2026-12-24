# -*- coding: utf-8 -*-
"""等级成长、转职与技能学习规则。"""

from ..config import PROMOTION_LEVELS, SKILL_REROLL_BASE
from ..data.classes import BASE_CLASSES, CLASSES
from ..data.skills import SKILLS

# 关键等级 (转职) 的属性奖励
KEY_LEVEL_GAINS = {'base_max_hp': 15, 'base_atk': 3, 'base_df': 1, 'base_max_mp': 6}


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
            v = rng.randint(8, 14)
            player.base_max_hp += v
            parts.append(f'生命 +{v}')
        elif stat == 'atk':
            v = rng.randint(1, 2)
            player.base_atk += v
            parts.append(f'攻击 +{v}')
        elif stat == 'df':
            player.base_df += 1
            parts.append('防御 +1')
        else:
            v = rng.randint(3, 6)
            player.base_max_mp += v
            parts.append(f'法力 +{v}')
    heal = min(max(1, player.max_hp // 4), player.max_hp - player.hp)
    player.hp += heal
    return ', '.join(parts)


def roll_skill_options(player, class_id, rng):
    """为指定职业随机抽取 3 个未拥有的技能选项。"""
    pool = [sid for sid in CLASSES[class_id]['skills'] if sid not in player.skills]
    if len(pool) < 3:
        extra = [sid for sid in SKILLS if sid not in player.skills and sid not in pool]
        pool += extra
    return rng.sample(pool, min(3, len(pool)))


def learn_skill(player, sid):
    """学习技能并累计被动加成; 返回技能定义。"""
    player.skills.append(sid)
    sk = SKILLS[sid]
    if sk['type'] == 'passive':
        for mk, mv in sk['mods'].items():
            player.mods[mk] = player.mods.get(mk, 0) + mv
        player.hp = min(player.hp, player.max_hp)
        player.mp = min(player.mp, player.max_mp)
    return sk


def skill_reroll_cost(rerolls):
    """技能选项重新随机的费用 (逐次递增)。"""
    return SKILL_REROLL_BASE + 10 * rerolls
