# -*- coding: utf-8 -*-
"""等级成长、转职、技能学习与升级规则。"""

from ..config import (FUSED_BASE_CAP, HEART_LEVEL_STEP, MAX_SKILL_LEVELS, MAX_SKILLS,
                      PROMOTION_LEVELS, SKILL_OPTION_COUNT, SKILL_REROLL_BASE)
from ..data.attributes import (ATTR_IDS, ATTR_LABELS, KEY_LEVEL_ATTR_GAIN, NORMAL_LEVEL_ATTR_MAX,
                               NORMAL_LEVEL_ATTR_MIN, NORMAL_LEVEL_ATTR_PICKS, OTHER_ATTR_WEIGHT,
                               PRIMARY_ATTR, PRIMARY_ATTR_MAX_BONUS, PRIMARY_ATTR_WEIGHT)
from ..data.classes import BASE_CLASSES, CLASS_LINEAGE, CLASSES
from ..data.skills import HEART_BY_LINEAGE, SKILLS
from .skills import passive_mods

# 关键等级 (转职) 的属性奖励
KEY_LEVEL_GAINS = dict(KEY_LEVEL_ATTR_GAIN)


def promotion_options(player, lvl):
    """该等级可选择的转职列表 (5 级三选一, 之后的转职等级按当前职业分支)。"""
    if lvl == PROMOTION_LEVELS[0]:
        return list(BASE_CLASSES)
    if lvl in PROMOTION_LEVELS[1:] and player.cls:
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
    """普通升级: 随机提升 2 项属性 (力量/敏捷/智力) 并小回复, 返回提升描述文本。

    转职后, 属性点的随机概率更偏向该职业系别的主属性 (战士=力量, 游侠=敏捷, 法师=智力)。
    """
    primary = PRIMARY_ATTR.get(player.lineage()) if player.cls else None
    if primary:
        pool = list(ATTR_IDS)
        picked = []
        for _ in range(min(NORMAL_LEVEL_ATTR_PICKS, len(pool))):
            weights = [PRIMARY_ATTR_WEIGHT if a == primary else OTHER_ATTR_WEIGHT for a in pool]
            stat = rng.choices(pool, weights=weights)[0]
            pool.remove(stat)
            picked.append(stat)
    else:
        picked = rng.sample(ATTR_IDS, NORMAL_LEVEL_ATTR_PICKS)
    parts = []
    for stat in picked:
        v = rng.randint(NORMAL_LEVEL_ATTR_MIN, NORMAL_LEVEL_ATTR_MAX)
        if primary and stat == primary:
            v += rng.randint(0, PRIMARY_ATTR_MAX_BONUS)
        setattr(player, stat, getattr(player, stat) + v)
        parts.append(f'{ATTR_LABELS[stat]} +{v}')
    heal = min(max(1, player.max_hp // 4), player.max_hp - player.hp)
    player.hp += heal
    return ', '.join(parts)


def apply_attribute_gain(player, stat, value):
    """药剂/奖励: 提升基础属性, 或永久写入属性修正 (hp / max_mp)。"""
    if stat in ATTR_IDS:
        setattr(player, stat, getattr(player, stat) + value)
    else:
        player.mods[stat] = player.mods.get(stat, 0) + value
    player.hp = min(player.hp, player.max_hp)
    player.mp = min(player.mp, player.max_mp)
    return value


# ---------------- 技能 ----------------

def skill_level(player, sid):
    return player.skill_levels.get(sid, 1)


def skill_slots_used(player):
    """已占用的技能栏位数 (职业本命被动与三转自动获得的满层职业技能不占技能栏)。"""
    return sum(1 for sid in player.skills if SKILLS[sid].get('cat') not in ('heart', 'capstone'))


def skill_cap(player):
    """技能栏上限 = MAX_SKILLS + 技能上限加成 (奥术师的「奥术扩容」等)。"""
    return MAX_SKILLS + max(0, int(player.mod('skill_slots')))


_CLASS_SIDE_CATS = ('class', 'heart', 'capstone', 'hidden', 'fused')
SKILL_GROUP_TITLES = ('职业·主动', '职业·被动', '通用·主动', '通用·被动')


def skill_display_groups(player):
    """人物属性面板的技能分组 [(分组标题, [技能 id, ...]), ...] (空分组不返回)。

    职业技能 (专属/本命/满层/隐藏/融合) 与通用技能 (通用/种族) 各自按 主动 / 被动 分开;
    组内职业特色技能排最前, 其余保持学习顺序。
    """
    special = set(CLASSES.get(player.cls or '', {}).get('special', ()))
    buckets = {title: [] for title in SKILL_GROUP_TITLES}
    for sid in player.skills:
        sk = SKILLS.get(sid, {})
        offset = 0 if sk.get('cat', 'class') in _CLASS_SIDE_CATS else 2
        buckets[SKILL_GROUP_TITLES[offset + (0 if sk.get('type') == 'active' else 1)]].append(sid)
    out = []
    for title in SKILL_GROUP_TITLES:
        sids = buckets[title]
        if not sids:
            continue
        sids.sort(key=lambda sid: 0 if sid in special else 1)
        out.append((title, sids))
    return out


def ordered_skills(player):
    """人物属性面板的技能展示顺序 (分组展平)。"""
    return [sid for _title, sids in skill_display_groups(player) for sid in sids]


def heart_skill_for_class(class_id):
    """该职业所属系别的本命被动技能 id。"""
    return HEART_BY_LINEAGE.get(CLASS_LINEAGE.get(class_id))


def heart_skill(player):
    """玩家已拥有的职业本命被动技能 id (没有则返回 None)。"""
    for sid in player.skills:
        if SKILLS[sid].get('cat') == 'heart':
            return sid
    return None


def grant_heart_skill(player, class_id):
    """转职后自动获得本命被动 (不占技能栏); 返回 (sid, 技能) 或 (None, None)。"""
    sid = heart_skill_for_class(class_id)
    if not sid or sid in player.skills:
        return None, None
    learn_skill(player, sid)
    return sid, SKILLS[sid]


def capstone_skill_for_class(class_id):
    """三转职业自动获得的满层职业技能 id (非三阶职业返回 None)。"""
    return CLASSES.get(class_id, {}).get('grant')


def grant_capstone_skill(player, class_id):
    """三转后自动获得满层职业技能 (不占技能栏, 不可遗忘); 返回 (sid, 技能) 或 (None, None)。"""
    sid = capstone_skill_for_class(class_id)
    if not sid or sid in player.skills:
        return None, None
    learn_skill(player, sid)
    return sid, SKILLS[sid]


def upgrade_heart_skill(player):
    """每 HEART_LEVEL_STEP 级自动升 1 级本命被动; 返回 (技能, 新等级) 或 None。"""
    sid = heart_skill(player)
    if not sid:
        return None
    result, sk = upgrade_skill(player, sid)
    if result != 'upgraded':
        return None
    return sk, skill_level(player, sid)


def is_heart_level(lvl):
    """该等级是否触发本命被动自动升级 (5 级首次获得, 之后每 5 级 +1)。"""
    return lvl > PROMOTION_LEVELS[0] and lvl % HEART_LEVEL_STEP == 0


def max_skill_level(sid, player=None):
    """技能等级上限。融合技能的上限 = FUSED_BASE_CAP + 技能融合等级。"""
    cat = SKILLS[sid].get('cat', 'class')
    if cat == 'fused':
        fusion_lvl = 1
        if player is not None and 'skill_fusion' in player.skills:
            fusion_lvl = skill_level(player, 'skill_fusion')
        return FUSED_BASE_CAP + max(1, fusion_lvl)
    return MAX_SKILL_LEVELS.get(cat, 5)


def roll_skill_options(player, class_id, rng):
    """为指定职业抽取技能选项 (最多 SKILL_OPTION_COUNT 个未拥有的职业技能)。

    该职业的特色技能 (CLASSES[...]['special']) 必定出现在选项最前面, 其余名额从该职业的
    专属技能中随机补齐; 只有该职业的专属技能全部学会后才会用通用技能补位。
    """
    owned = set(player.skills)
    cls = CLASSES[class_id]
    pool = [sid for sid in cls['skills'] if sid not in owned]
    picks = [sid for sid in cls.get('special', ()) if sid in pool]
    rest = [sid for sid in pool if sid not in picks]
    rng.shuffle(rest)
    picks += rest[:max(0, SKILL_OPTION_COUNT - len(picks))]
    if not picks:
        extra = [sid for sid in SKILLS if sid not in owned and SKILLS[sid].get('cat') == 'generic']
        picks = rng.sample(extra, min(SKILL_OPTION_COUNT, len(extra)))
    return picks


def _apply_passive_delta(player, sid, old_level, new_level):
    old_mods = passive_mods(sid, old_level) if old_level > 0 else {}
    new_mods = passive_mods(sid, new_level) if new_level > 0 else {}
    for k in set(old_mods) | set(new_mods):
        player.mods[k] = player.mods.get(k, 0) - old_mods.get(k, 0) + new_mods.get(k, 0)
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
    if lvl >= max_skill_level(sid, player):
        return 'maxed', sk
    player.skill_levels[sid] = lvl + 1
    if sk['type'] == 'passive':
        _apply_passive_delta(player, sid, lvl, lvl + 1)
    return 'upgraded', sk


def forget_skill(player, sid):
    """遗忘 (替换) 一个技能: 移除技能并回退其被动加成; 职业本命被动与满层职业技能不可遗忘。"""
    if sid not in player.skills:
        return False
    sk = SKILLS[sid]
    if sk.get('cat') in ('heart', 'capstone'):
        return False
    lvl = skill_level(player, sid)
    if sk['type'] == 'passive':
        _apply_passive_delta(player, sid, lvl, 0)
    player.skills.remove(sid)
    player.skill_levels.pop(sid, None)
    player.skill_cooldowns.pop(sid, None)
    return True


def replaceable_skills(player):
    """可被替换 (遗忘) 的技能列表 (不含职业本命被动与满层职业技能)。"""
    return [sid for sid in player.skills if SKILLS[sid].get('cat') not in ('heart', 'capstone')]


def skill_reroll_cost(rerolls):
    """技能选项重新随机的费用 (逐次递增)。"""
    return SKILL_REROLL_BASE + 10 * rerolls
