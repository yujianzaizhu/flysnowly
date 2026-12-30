# -*- coding: utf-8 -*-
"""三转自动获得的满层职业技能专属机制: 复活 / 技能融合 / 猎杀。

- 复活 (战士系 战神/神罚骑士): 每次击杀获得充能; 充能满时随机获得属性点;
  复活本身有很长的冷却 (随技能等级降低), 冷却结束后受到致命伤害会自动复活。
- 技能融合 (法师系 大贤者/元素之主): 每次升级「技能融合」后可融合 1 对技能
  (1 个职业技能 + 1 个非职业技能) 成为更强的融合技能; 融合技能等级上限 = 10 + 技能融合等级,
  融合后的等级以职业技能 (主技能) 等级为准;
  每个技能只能融合一次, 融合后的技能不能再次融合, 「技能融合」本身不能融合。
- 猎杀 (游侠系 箭神/影舞者): 每次暴击或击杀累计充能, 充能满获得 1 点「狂猎神力」;
  神力上限随技能等级提升 (Lv.1 20, 最高 100); 每点神力提高命中、闪避、暴击伤害、
  护甲/物理穿透、真实伤害加成与技能闪避; 主动使用消耗 1 点神力, 对下一击进行强力增幅。

熟练度: 战士/游侠 = 充能次数, 法师 = 技能使用次数; 满足熟练度后在商店花大量金币升级。
"""

from ..config import (CAPSTONE_GOLD_DEPTH, CAPSTONE_GOLD_PER_LEVEL, CAPSTONE_PROF_PER_LEVEL)
from ..data.attributes import ATTR_IDS, ATTR_LABELS
from ..data.skills import SKILLS, build_fused_skill, is_fused_skill
from . import progression
from . import skills as skill_sys

# 每点「狂猎神力」提供的加成 (百分比/点数, 随猎杀技能等级增幅); 神力上限随等级提升, 最高 100
HUNT_DIVINITY_MODS = {'hit': 0.25, 'dodge': 0.2, 'crit_mult': 0.5, 'armor_pen': 0.15,
                      'phys_pen': 0.15, 'true_dmg_pct': 0.2, 'skill_dodge': 0.15}
HUNT_DIVINITY_CAP_BASE = 20     # 猎杀 Lv.1 时的神力上限
HUNT_DIVINITY_CAP_STEP = 20     # 每升 1 级上限 +20
HUNT_DIVINITY_CAP_MAX = 100     # 神力上限最高 100
HUNT_LEVEL_SCALE = 0.25
HUNT_BONUS_LABELS = (('hit', '命中'), ('dodge', '闪避'), ('crit_mult', '暴伤'),
                     ('armor_pen', '护甲穿透'), ('phys_pen', '物理穿透'),
                     ('true_dmg_pct', '真伤'), ('skill_dodge', '技能闪避'))
# 可参与融合的技能分类: 职业技能 + 非职业技能
FUSION_CLASS_CATS = ('class', 'hidden')
FUSION_NONCLASS_CATS = ('generic', 'race')
REVIVE_HP_PCT = 15            # 复活后回复的最大生命百分比
DIVINITY_OVERFLOW_GOLD = 25   # 神力已满时, 充能折合金币

_STATE_DEFAULTS = {'charge': 0, 'cd': 0, 'proficiency': 0, 'divinity': 0, 'empowered': False}


# ---------------- 通用 ----------------

def owned_capstones(player):
    """玩家拥有的满层职业技能列表 (三转自动获得)。"""
    return [sid for sid in player.skills if SKILLS.get(sid, {}).get('cat') == 'capstone']


def capstone_of(player, kind):
    """玩家拥有的指定类型满层职业技能 (revive / fusion / hunt), 没有则返回 None。"""
    for sid in owned_capstones(player):
        if SKILLS[sid].get('capstone') == kind:
            return sid
    return None


def state(player, sid):
    """满层职业技能的状态字典 (充能/冷却/熟练度/神力/增幅标记)。"""
    st = player.capstone_state.get(sid)
    if st is None:
        st = dict(_STATE_DEFAULTS)
        player.capstone_state[sid] = st
    for k, v in _STATE_DEFAULTS.items():
        st.setdefault(k, v)
    return st


def _random_attr_bonus(player, rng):
    """随机提升一项属性 (充能满的奖励)。"""
    stat = rng.choice(ATTR_IDS)
    gain = 1
    setattr(player, stat, getattr(player, stat) + gain)
    player.hp = min(player.hp, player.max_hp)
    player.mp = min(player.mp, player.max_mp)
    return f'{ATTR_LABELS[stat]} +{gain}'


# ---------------- 复活 (战士系) ----------------

def revive_cooldown(sid, lvl):
    """复活冷却回合数 (随技能等级降低, 但始终很长)。"""
    sk = SKILLS[sid]
    return max(40, sk.get('revive_cd', 110) - sk.get('revive_cd_reduce', 10) * (lvl - 1))


def revive_charge_max(sid, lvl):
    return max(4, SKILLS[sid].get('charge_max', 12))


def revive_charge_per_kill(sid, lvl):
    """每次击杀获得的充能点数 (随等级提高)。"""
    return SKILLS[sid].get('charge_per_kill', 1) + (lvl - 1) // 2


def _on_kill_revive(game, sid, lvl):
    p = game.player
    st = state(p, sid)
    gain = revive_charge_per_kill(sid, lvl)
    st['charge'] += gain
    st['proficiency'] += gain
    cmax = revive_charge_max(sid, lvl)
    if st['charge'] >= cmax:
        st['charge'] -= cmax
        bonus = _random_attr_bonus(p, game.rng)
        skull = SKILLS[sid]['name']
        game.add_msg(f'【{skull}】充能完成! 随机获得属性: {bonus}', 'bright_magenta')


def try_revive(game):
    """致命伤害时触发满层职业技能「复活」: 冷却结束时复活并进入长冷却; 返回是否已复活。"""
    p = game.player
    sid = capstone_of(p, 'revive')
    if not sid:
        return False
    lvl = progression.skill_level(p, sid)
    st = state(p, sid)
    if st['cd'] > 0:
        return False
    st['cd'] = revive_cooldown(sid, lvl)
    p.hp = max(1, int(p.max_hp * REVIVE_HP_PCT / 100))
    name = SKILLS[sid]['name']
    game.add_msg(f'【{name}】你从死亡边缘归来, 回复 {p.hp} 点生命! (复活冷却 {st["cd"]} 回合)',
                 'bright_magenta')
    return True


# ---------------- 猎杀 / 狂猎神力 (游侠系) ----------------

def hunt_charge_max(sid, lvl):
    return max(3, SKILLS[sid].get('charge_max', 8))


def hunt_charge_per_event(sid, lvl):
    """每次暴击/击杀获得的充能点数 (随等级提高)。"""
    return SKILLS[sid].get('charge_per_event', 1) + (lvl - 1) // 2


def hunt_divinity_cap(sid, lvl):
    """狂猎神力上限: 随猎杀技能等级提升 (Lv.1 为 20, 每级 +20, 最高 100)。"""
    return min(HUNT_DIVINITY_CAP_MAX, HUNT_DIVINITY_CAP_BASE + HUNT_DIVINITY_CAP_STEP * (lvl - 1))


def hunt_mods(sid, lvl, divinity):
    """狂猎神力点数换算的属性加成 (随技能等级增幅; 有神力时每项至少 +1)。"""
    if divinity <= 0:
        return {}
    factor = divinity * (1 + HUNT_LEVEL_SCALE * (lvl - 1))
    return {k: max(1, int(round(v * factor))) for k, v in HUNT_DIVINITY_MODS.items()}


def hunt_bonus_parts(player):
    """狂猎神力状态: 返回 (标题文本, 当前加成条目列表); 未学会猎杀时返回 (None, [])。"""
    sid = capstone_of(player, 'hunt')
    if not sid:
        return None, []
    lvl = progression.skill_level(player, sid)
    st = state(player, sid)
    cap = hunt_divinity_cap(sid, lvl)
    if st['divinity'] <= 0:
        return (f'狂猎神力 0/{cap} (暴击/击杀充能, 每满 {hunt_charge_max(sid, lvl)} 点获得 1 点神力)', [])
    mods = hunt_mods(sid, lvl, st['divinity'])
    parts = [f'{label}+{mods[k]}%' for k, label in HUNT_BONUS_LABELS if mods.get(k, 0) > 0]
    return f'狂猎神力 {st["divinity"]}/{cap}', parts


def hunt_bonus_text(player):
    """属性界面显示的狂猎神力当前加成 (单行文本; 未学会猎杀时返回 None)。"""
    head, parts = hunt_bonus_parts(player)
    if head is None:
        return None
    return f'{head}: ' + ' '.join(parts) if parts else head


def refresh_hunt_mods(player):
    """把狂猎神力的加成同步进 player.mods (差值更新)。"""
    old = player.capstone_mods or {}
    sid = capstone_of(player, 'hunt')
    new = {}
    if sid:
        lvl = progression.skill_level(player, sid)
        new = hunt_mods(sid, lvl, state(player, sid)['divinity'])
    for k in set(old) | set(new):
        player.mods[k] = player.mods.get(k, 0) - old.get(k, 0) + new.get(k, 0)
    player.capstone_mods = new
    player.hp = min(player.hp, player.max_hp)
    player.mp = min(player.mp, player.max_mp)


def _on_hunt_event(game, sid, lvl, reason):
    p = game.player
    st = state(p, sid)
    gain = hunt_charge_per_event(sid, lvl)
    st['charge'] += gain
    st['proficiency'] += gain
    cmax = hunt_charge_max(sid, lvl)
    if st['charge'] >= cmax:
        st['charge'] -= cmax
        cap = hunt_divinity_cap(sid, lvl)
        if st['divinity'] < cap:
            st['divinity'] += 1
            game.add_msg(f'【猎杀】{reason}充能完成, 狂猎神力 +1! (当前 {st["divinity"]}/{cap})',
                         'bright_magenta')
        else:
            p.gold += DIVINITY_OVERFLOW_GOLD
            game.add_msg(f'【猎杀】狂猎神力已满, 充能折算为 {DIVINITY_OVERFLOW_GOLD} 金币。', 'gray')
        refresh_hunt_mods(p)


def hunt_empower_bonus(player):
    """若下一击处于神力增幅状态, 返回增幅百分比并消耗该状态; 否则返回 0。"""
    sid = capstone_of(player, 'hunt')
    if not sid:
        return 0
    st = state(player, sid)
    if not st.get('empowered'):
        return 0
    st['empowered'] = False
    lvl = progression.skill_level(player, sid)
    eff = skill_sys.effective_skill(sid, lvl)
    return eff.get('empower_pct', 60)


def use_hunt_empower(game):
    """主动使用「猎杀」: 消耗 1 点狂猎神力增幅下一击; 返回 (成功?, 提示文本)。"""
    p = game.player
    sid = capstone_of(p, 'hunt')
    if not sid:
        return False, '你还没有学会「猎杀」。'
    st = state(p, sid)
    if st['divinity'] <= 0:
        return False, '狂猎神力不足 (需要 1 点神力)。'
    st['divinity'] -= 1
    st['empowered'] = True
    refresh_hunt_mods(p)
    lvl = progression.skill_level(p, sid)
    eff = skill_sys.effective_skill(sid, lvl)
    return True, f'你消耗 1 点狂猎神力, 下一击伤害 +{eff.get("empower_pct", 60)}%!'


# ---------------- 技能融合 (法师系) ----------------

def fusion_capacity(player):
    """可融合次数 = 技能融合等级。"""
    if 'skill_fusion' not in player.skills:
        return 0
    return progression.skill_level(player, 'skill_fusion')


def fusion_used(player):
    return sum(1 for sid in player.skills if is_fused_skill(sid))


def fusion_remaining(player):
    return max(0, fusion_capacity(player) - fusion_used(player))


def fusion_candidates(player):
    """可参与融合的技能: 返回 (职业技能列表, 非职业技能列表); 没有剩余融合次数时返回空列表。"""
    if fusion_remaining(player) <= 0:
        return [], []
    class_opts, other_opts = [], []
    for sid in player.skills:
        sk = SKILLS.get(sid)
        if not sk or sid in player.fused_parents:
            continue
        if sk.get('cat') in FUSION_CLASS_CATS:
            class_opts.append(sid)
        elif sk.get('cat') in FUSION_NONCLASS_CATS:
            other_opts.append(sid)
    return class_opts, other_opts


def fuse(player, class_sid, other_sid):
    """融合一个职业技能与一个非职业技能; 返回 (新技能 id 或 None, 提示文本)。"""
    class_opts, other_opts = fusion_candidates(player)
    if class_sid not in class_opts:
        return None, '必须选择一个未被融合过的职业技能。'
    if other_sid not in other_opts:
        return None, '必须选择一个未被融合过的非职业技能 (通用/种族)。'
    lvl_a = progression.skill_level(player, class_sid)
    new_sid = build_fused_skill(class_sid, other_sid)
    progression.forget_skill(player, class_sid)
    progression.forget_skill(player, other_sid)
    player.fused_parents.extend([class_sid, other_sid])
    progression.learn_skill(player, new_sid)
    # 融合后等级以职业(主)技能等级为准
    new_lvl = min(lvl_a, progression.max_skill_level(new_sid, player))
    player.skill_levels[new_sid] = new_lvl
    if SKILLS[new_sid]['type'] == 'passive':
        progression._apply_passive_delta(player, new_sid, 1, new_lvl)
    name = SKILLS[new_sid]['name']
    return new_sid, f'技能融合成功: 【{name}】Lv.{new_lvl}/{progression.max_skill_level(new_sid, player)}!'


# ---------------- 击杀 / 暴击 / 施法 事件 ----------------

def on_kill(game):
    """击杀怪物后: 复活技能充能, 猎杀技能充能。"""
    p = game.player
    for sid in owned_capstones(p):
        kind = SKILLS[sid].get('capstone')
        lvl = progression.skill_level(p, sid)
        if kind == 'revive':
            _on_kill_revive(game, sid, lvl)
        elif kind == 'hunt':
            _on_hunt_event(game, sid, lvl, '击杀')


def on_crit(game):
    """暴击后: 猎杀技能充能。"""
    sid = capstone_of(game.player, 'hunt')
    if not sid:
        return
    lvl = progression.skill_level(game.player, sid)
    _on_hunt_event(game, sid, lvl, '暴击')


def on_skill_cast(game):
    """施放技能后: 法师的「技能融合」记录技能使用次数 (熟练度)。"""
    sid = capstone_of(game.player, 'fusion')
    if not sid:
        return
    state(game.player, sid)['proficiency'] += 1


def tick(player):
    """每回合: 满层职业技能的冷却倒计时。"""
    for sid in owned_capstones(player):
        st = state(player, sid)
        if st['cd'] > 0:
            st['cd'] -= 1


# ---------------- 商店升级 (熟练度 + 大量金币) ----------------

def upgrade_proficiency_need(player, sid):
    lvl = progression.skill_level(player, sid)
    return CAPSTONE_PROF_PER_LEVEL * lvl


def upgrade_cost(player, sid, depth):
    lvl = progression.skill_level(player, sid)
    return CAPSTONE_GOLD_PER_LEVEL * lvl + depth * CAPSTONE_GOLD_DEPTH


def _prof_label(sid):
    return '技能使用次数' if SKILLS[sid].get('capstone') == 'fusion' else '充能次数'


def proficiency_reason(sid, need, have):
    """熟练度不足的说明文本。"""
    return f'熟练度不足: 需要 {need} 次{_prof_label(sid)} (当前 {have})。'


def upgrade_block_reason(player, sid, depth):
    """返回不能升级的原因; 可以升级时返回 None。"""
    if sid not in player.skills:
        return '你还没有学会该技能。'
    if progression.skill_level(player, sid) >= progression.max_skill_level(sid, player):
        return '该技能已达等级上限。'
    st = state(player, sid)
    need = upgrade_proficiency_need(player, sid)
    if st['proficiency'] < need:
        return proficiency_reason(sid, need, st['proficiency'])
    cost = upgrade_cost(player, sid, depth)
    if player.gold < cost:
        return f'金币不足! 升级需要 {cost} 金币。'
    return None


def upgrade(player, sid, depth):
    """在商店升级满层职业技能 (消耗熟练度与大量金币); 返回 (成功?, 提示文本)。"""
    reason = upgrade_block_reason(player, sid, depth)
    if reason:
        return False, reason
    cost = upgrade_cost(player, sid, depth)
    st = state(player, sid)
    st['proficiency'] -= upgrade_proficiency_need(player, sid)
    player.gold -= cost
    progression.upgrade_skill(player, sid)
    lvl = progression.skill_level(player, sid)
    refresh_hunt_mods(player)
    name = SKILLS[sid]['name']
    extra = ''
    if SKILLS[sid].get('capstone') == 'revive':
        extra = f' (复活冷却 {revive_cooldown(sid, lvl)} 回合, 每次击杀充能 +{revive_charge_per_kill(sid, lvl)})'
    elif SKILLS[sid].get('capstone') == 'fusion':
        extra = f' (可融合次数 {fusion_capacity(player)})'
    return True, f'【{name}】升到 Lv.{lvl}/{progression.max_skill_level(sid, player)}!{extra} (花费 {cost} 金币)'
