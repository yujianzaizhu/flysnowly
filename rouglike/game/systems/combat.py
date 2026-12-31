# -*- coding: utf-8 -*-
"""战斗数值计算 (纯函数, 不依赖 Game 状态)。

伤害类型:
    physical 物理: 受目标防御、物理抗性 (phys_res)、物理折射 (phys_refract) 影响
    magic    法术: 受目标魔法抗性 (magic_res)、元素抗性 (elem_res, 仅元素法术)、
                   魔法折射 (magic_refract) 影响; 伤害基数来自法伤
    true     真实: 无视防御与一切抗性/折射
暴击: 暴击伤害 (150% + 暴伤加成) 会被目标的暴击伤害减免 (crit_res) 削减;
      暴击率上限 CRIT_CHANCE_CAP (60%), 技能暴击加成只有普通攻击的一半 (由调用方传入)。
"""

from ..config import CRIT_CHANCE_CAP


def roll_dodge(dodge_pct, rng):
    """闪避判定: 闪避率上限 60%, 必定消耗一次 randint(1, 100)。"""
    return rng.randint(1, 100) <= min(60, dodge_pct)


def roll_hit(attack, target_df, rng, mult=1.0, bonus=0.0, dmg_type='physical',
             resist=0, elem_res=0, elemental=False, refract=0, distance=1,
             execute=0, target_low=False, crit=0, crit_mult=0, crit_res=0, armor_pen=0):
    """单次伤害结算 (玩家 → 怪物), 返回 (伤害, 是否暴击)。

    distance 为玩家与目标的距离 (格); 折射只在 distance > 1 时生效。
    armor_pen 为护甲穿透 (%): 按比例无视目标防御 (上限 90%)。
    """
    base = attack * mult + bonus
    if execute > 0 and target_low:
        base *= 1 + execute / 100
    is_crit = rng.randint(1, 100) <= min(CRIT_CHANCE_CAP, crit) if crit > 0 else False
    if is_crit:
        extra = (50 + crit_mult) * (100 - min(80, crit_res)) / 100
        base *= 1 + extra / 100
    dmg = int(base * (0.9 + rng.random() * 0.2))
    if dmg_type != 'true':
        eff_df = target_df * (100 - min(90, armor_pen)) / 100 if armor_pen else target_df
        dmg = max(1, dmg - int(eff_df))
        pct = min(90, resist)
        if elemental:
            pct = min(90, pct + elem_res)
        if refract and distance > 1:
            pct = min(90, pct + refract * (distance - 1))
        if pct > 0:
            dmg = max(1, int(dmg * (100 - pct) / 100))
    return max(1, dmg), is_crit


def monster_damage(atk, df, rng, dmg_reduce=0, mana_shield=0, mp=0, mult=1.0, all_res=0):
    """怪物攻击的伤害结算 (mult 为技能倍率)。

    返回 (最终伤害, 消耗法力, 魔力护盾吸收量)。
    减伤上限 75%; 全抗性 (神器) 先按百分比降低伤害; 魔力护盾按 2 点法力抵消 1 点伤害。
    """
    raw = int(atk * mult) + rng.randint(0, 2)
    dmg = max(1, raw - df)
    reduce_pct = min(75, dmg_reduce)
    if reduce_pct > 0:
        dmg = max(1, int(dmg * (100 - reduce_pct) / 100))
    if all_res > 0:
        dmg = max(1, int(dmg * (100 - min(90, all_res)) / 100))
    absorbed = 0
    mp_spent = 0
    if mana_shield > 0 and mp > 0:
        absorbed = min(dmg * mana_shield // 100, mp // 2)
        if absorbed > 0:
            mp_spent = absorbed * 2
            dmg -= absorbed
    return dmg, mp_spent, absorbed


def thorns_damage(atk, thorns_pct, target_df):
    """荆棘反弹伤害。"""
    return max(1, int(atk * thorns_pct / 100) - target_df)


def apply_heal_res(amount, heal_res):
    """重伤: 目标的 heal_res 削减攻击者的吸血/回复量。"""
    if amount <= 0:
        return 0
    if heal_res <= 0:
        return amount
    return max(1, int(amount * (100 - min(90, heal_res)) / 100))
