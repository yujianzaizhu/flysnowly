# -*- coding: utf-8 -*-
"""战斗数值计算 (纯函数, 不依赖 Game 状态)。

与原先的单文件实现保持一致的计算顺序与随机数消耗,
确保相同随机种子下的战斗结果可复现。
"""


def roll_dodge(dodge_pct, rng):
    """闪避判定: 闪避率上限 60%, 必定消耗一次 randint(1, 100)。"""
    return rng.randint(1, 100) <= min(60, dodge_pct)


def roll_hit(atk, target_df, rng, mult=1.0, bonus=0.0, spell_pct=0, execute=0,
             target_low=False, crit=0, crit_mult=0):
    """计算一次物理/法术攻击的伤害, 返回 (伤害, 是否暴击)。"""
    base = atk * mult + bonus
    if spell_pct:
        base *= 1 + spell_pct / 100
    if execute > 0 and target_low:
        base *= 1 + execute / 100
    is_crit = rng.randint(1, 100) <= min(80, crit)
    if is_crit:
        base *= 1 + (50 + crit_mult) / 100
    dmg = max(1, int(base * (0.9 + rng.random() * 0.2)) - target_df)
    return dmg, is_crit


def monster_damage(atk, df, rng, dmg_reduce=0, mana_shield=0, mp=0, mult=1.0):
    """怪物攻击的伤害结算 (mult 为技能倍率)。

    返回 (最终伤害, 消耗法力, 魔力护盾吸收量)。
    减伤上限 75%; 魔力护盾按 2 点法力抵消 1 点伤害。
    """
    raw = int(atk * mult) + rng.randint(0, 2)
    dmg = max(1, raw - df)
    reduce_pct = min(75, dmg_reduce)
    if reduce_pct > 0:
        dmg = max(1, int(dmg * (100 - reduce_pct) / 100))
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
