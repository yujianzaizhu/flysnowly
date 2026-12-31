# -*- coding: utf-8 -*-
"""游戏实体: 玩家 / 怪物 / 地面物品。"""

from dataclasses import dataclass, field

from ..config import BAG_CAPACITY, CAPSTONE_SKILL_SLOT, POTION_STACK, exp_for_level
from ..data import attributes
from ..data.attributes import ATTR_IDS, BASIC_ATTACK, START_ATTRS
from ..data.classes import CLASS_LINEAGE
from ..data.shop import CONSUMABLES
from ..data.skills import SKILLS, new_mods


@dataclass
class Monster:
    x: int
    y: int
    name: str
    sym: str
    color: str
    hp: int
    max_hp: int
    atk: int
    df: int
    xp: int
    gold: int = 0
    aggro: bool = False
    is_boss: bool = False          # 仅最终 boss 为 True (击杀即胜利)
    stun: int = 0
    dot_turns: int = 0
    dot_dmg: int = 0
    enraged: bool = False
    grade: str = 'normal'          # normal / elite / head / lord
    kind: str = 'normal'           # normal / midboss / hidden_boss / final_boss
    base_name: str = ''            # 图鉴归类用的种族名 (不含等阶前缀)
    abilities: list = field(default_factory=list)   # 主动技能 (dict, 来自 MONSTER_SKILLS)
    cooldowns: dict = field(default_factory=dict)   # 技能 id -> 剩余冷却回合
    dodge: int = 0
    crit: int = 0
    lifesteal: int = 0
    regen: int = 0
    dmg_reduce: int = 0
    atk_buff_pct: int = 0
    atk_buff_turns: int = 0
    enrage_pct: float = 0.0
    enrage_atk_pct: int = 0
    summons: list = field(default_factory=list)
    species_skill: str = ''
    race_skill: str = ''
    drop_skill: str = ''
    desc: str = ''
    attack_range: int = 1          # 攻击距离 (随层数提升, 远程怪更远)
    revives: int = 0               # 剩余复活次数 (多条命)
    deathrattle: str = ''          # 亡语 id (死亡时触发, 来自 MONSTER_DEATHRATTLES)
    # ---- 抗性 (针对不同职业的物理/法术/真实伤害) ----
    phys_res: int = 0              # 物理抗性 %: 受到的物理伤害降低
    magic_res: int = 0             # 魔法抗性 %: 受到的法术伤害降低
    elem_res: int = 0              # 元素抗性 %: 火/冰/雷元素伤害额外降低
    crit_res: int = 0              # 暴击伤害减免 %: 降低造成暴击时的额外倍率
    heal_res: int = 0              # 重伤 %: 被攻击时攻击者的吸血/击杀回复降低
    ranged_dodge: int = 0          # 对 2 格以外远程攻击的额外闪避 %
    phys_refract: int = 0          # 物理折射: 距离每多 1 格, 物理伤害降低的百分比
    magic_refract: int = 0         # 魔法折射: 距离每多 1 格, 法术伤害降低的百分比
    magic_reflect: int = 0         # 魔法反射 %: 概率把 30% 法术伤害反射给施法者
    profile: str = ''              # 抗性档案 id (RESIST_PROFILES)
    hit: int = 0                   # 命中 (抵消玩家闪避)
    skill_res: int = 0             # 技能伤害减免 % (受到技能伤害额外降低, 来自 Lv20/Lv30 增强)
    skill_level: int = 0           # 怪物技能等级 (Lv.1 ~ Lv.30, 等于所在层数)
    summon_cd: int = 0             # 持续召唤的冷却回合
    summoned: int = 0              # 已持续召唤的数量 (有上限)
    rallied: int = 0               # 被领主/首领召集后的冲刺回合
    kite_cd: int = 0               # 远程走位 (后撤) 的冷却回合
    debuffs: list = field(default_factory=list)   # 玩家技能施加的临时减益 [{key,value,turns}]
    # ---- 全抗性 / 神力增幅 / 致死判定 / 隐身 (魔王与副本怪物) ----
    all_res: int = 0               # 全抗性: 受到的所有伤害 -X%, 负面判定几率 -X 百分点
    divine_amp: int = 0            # 神力增幅: 伤害 +X%, 判定几率 +X 百分点, 增益 +X%
    execute_chance: int = 0        # 致死判定: 每次造成伤害时有 X% 概率直接致死
    stealth: bool = False          # 隐身: 只有在玩家攻击范围内才会显身
    dungeon: str = ''              # 所属副本 id (副本怪物; 普通怪物为空)
    legend_cls: str = ''           # 副本怪物对应的职业 / 满阶职业 id (用于镜像掉落与图鉴)
    home_x: int = 0                # 游荡区域中心 (遗失战场首领在出生点附近游荡)
    home_y: int = 0
    patrol_radius: int = 0         # 游荡半径 (>0 时会在 home 周围随机游荡, 警戒范围 = 视野范围)
    divine_bloom: int = 0          # 神性绽放层数 (同层首领被击败时其余首领永久叠加)

    def eff(self, key):
        """某项抗性/闪避在临时减益后的实际值 (最低 0)。"""
        base = getattr(self, key, 0)
        for d in self.debuffs:
            if d['key'] == key:
                base -= d['value']
        return max(0, base)


@dataclass
class Item:
    x: int
    y: int
    kind: str
    value: int = 0
    payload: dict = None


@dataclass
class Player:
    x: int = 0
    y: int = 0
    hp: int = 0
    mp: int = 0
    # 属性系统: 基础属性 (升级/药剂提升); 装备/被动通过 mods 追加
    strength: int = START_ATTRS['strength']
    dexterity: int = START_ATTRS['dexterity']
    intellect: int = START_ATTRS['intellect']
    base_mp_regen: int = 1
    lvl: int = 1
    exp: int = 0
    exp_next: int = 10
    gold: int = 40
    potions: int = 3
    mana_potions: int = 0
    consumables: dict = field(default_factory=dict)    # 其他药剂: 消耗品 id -> 数量 (每种占 1 格)
    kills: int = 0
    cls: str = ''
    skills: list = field(default_factory=list)
    skill_levels: dict = field(default_factory=dict)   # 技能 id -> 等级
    equipment: dict = field(default_factory=dict)      # 部位 -> 装备 dict
    bag_items: list = field(default_factory=list)      # 背包中的装备 (每件占 1 格)
    bestiary: dict = field(default_factory=dict)       # 种族名 -> 交手过的怪物信息
    mods: dict = field(default_factory=new_mods)
    buffs: list = field(default_factory=list)
    debuffs: list = field(default_factory=list)        # 怪物施加的临时减益 (mod 中扣除)
    set_mods: dict = field(default_factory=dict)       # 套装加成 (equipment.refresh_set_bonus 维护)
    set_counts: dict = field(default_factory=dict)     # 套装 id -> 已穿戴件数
    revive_used: int = 0                               # 本层已用掉的复活次数
    dot_turns: int = 0
    dot_dmg: int = 0
    hp_regen_acc: float = 0.0                          # 小数回血累积
    mp_regen_acc: float = 0.0                          # 小数回蓝累积
    skill_cooldowns: dict = field(default_factory=dict)  # 主动技能 id -> 剩余冷却回合
    # ---- 三转满层职业技能状态 ----
    capstone_state: dict = field(default_factory=dict)  # 技能 id -> {charge, cd, proficiency, divinity, empowered}
    capstone_mods: dict = field(default_factory=dict)   # 狂猎神力等动态加成 (差值同步到 mods)
    fused_parents: list = field(default_factory=list)   # 已用于技能融合的原技能 id (每个技能只能融合一次)
    elementals: list = field(default_factory=list)      # 召唤的元素体 [{element, turns, pct}]

    def __post_init__(self):
        self.exp_next = exp_for_level(self.lvl)
        self.hp = self.max_hp
        self.mp = self.max_mp

    def mod(self, key):
        """属性修正 = 装备/被动加成 + 当前增益 - 当前减益。"""
        value = self.mods.get(key, 0)
        for b in self.buffs:
            if b['key'] == key:
                value += b['value']
        for d in self.debuffs:
            if d['key'] == key:
                value -= d['value']
        return value

    def all_res(self):
        """全抗性 (神器提供, 每件 10): 受到的所有伤害 -X%, 负面判定几率 -X 百分点。"""
        return max(0, int(round(self.mod('all_res'))))

    def divine_amp(self):
        """神力增幅 (神器提供, 每件 10): 伤害 +X%, 对敌判定几率 +X 百分点, 增益效果/持续 +X%。"""
        return max(0, int(round(self.mod('divine_amp'))))

    # ---------- 属性系统 ----------

    def lineage(self):
        return CLASS_LINEAGE.get(self.cls, 'generic')

    def attr(self, name):
        """总属性 = 基础属性 + 装备/被动/增益加成 (至少 1)。"""
        return max(1, getattr(self, name) + self.mod(name))

    def attr_dict(self):
        return {a: self.attr(a) for a in ATTR_IDS}

    def derived(self, key):
        """按职业系别系数换算的派生属性 (未取整)。"""
        return attributes.derive(self.attr_dict(), self.lineage())[key]

    @property
    def max_hp(self):
        base = self.derived('hp') + self.mod('hp')
        return max(1, int(base * (100 + self.mod('hp_pct')) / 100))

    @property
    def max_mp(self):
        base = self.derived('mp') + self.mod('max_mp')
        return max(0, int(base * (100 + self.mod('mp_pct')) / 100))

    @property
    def atk(self):
        """物理攻击力 (受力量/敏捷影响, 因职业而异)。"""
        base = self.derived('atk') + self.mod('atk')
        return max(1, int(base * (100 + self.mod('atk_pct')) / 100))

    @property
    def magic(self):
        """法术强度 (法伤, 受智力影响, 含法术伤害加成)。"""
        base = self.derived('magic') + self.mod('magic')
        return max(1, int(base * (100 + self.mod('spell_pct')) / 100))

    @property
    def df(self):
        base = self.derived('df') + self.mod('df')
        return max(1, int(base * (100 + self.mod('df_pct')) / 100))

    @property
    def crit_chance(self):
        """暴击率: 属性换算 + 装备/被动加成 (仅作用于普通攻击)。"""
        return max(0, int(round(self.derived('crit'))) + self.mod('crit'))

    @property
    def dodge_chance(self):
        return max(0, int(round(self.derived('dodge'))) + self.mod('dodge'))

    @property
    def hit_chance(self):
        """命中率: 主属性换算 + 装备/被动加成, 用于抵消怪物的闪避。"""
        return max(0, int(round(self.derived('hit'))) + self.mod('hit'))

    @property
    def attack_range(self):
        """普通攻击距离 (战士 1, 游侠 4, 法师 3)。"""
        return BASIC_ATTACK[self.lineage()]['range']

    @property
    def basic_dmg_type(self):
        """普通攻击伤害类型 (法师为法术, 其余物理)。"""
        return BASIC_ATTACK[self.lineage()]['dmg_type']

    def active_skills(self):
        """主动技能按键槽位列表: 下标 0..9 对应按键 1..9 与 0 (空槽位为 None)。

        三转自动获得的满层职业技能 (如「猎杀」) 固定占用 5 号键 (下标 4), 防止误触;
        其余主动技能按学习顺序占用其它按键。
        """
        actives = [sid for sid in self.skills if SKILLS[sid]['type'] == 'active']
        capstones = [sid for sid in actives if SKILLS[sid].get('cat') == 'capstone']
        if not capstones:
            return actives
        others = [sid for sid in actives if sid not in capstones]
        size = max(10, len(others) + len(capstones))
        slots = [None] * size
        slots[CAPSTONE_SKILL_SLOT] = capstones[0]
        free = [i for i in range(size) if i != CAPSTONE_SKILL_SLOT]
        for sid, idx in zip(others, free):
            slots[idx] = sid
        while slots and slots[-1] is None:
            slots.pop()
        return slots

    def passive_skills(self):
        return [sid for sid in self.skills if SKILLS[sid]['type'] == 'passive']

    # ---------- 背包: 10 格, 每种药水占 1 格, 一格最多堆 10 个 ----------

    def bag_count(self, kind):
        if kind == 'potion':
            return self.potions
        if kind == 'mana':
            return self.mana_potions
        return int(self.consumables.get(kind, 0))

    def bag_set(self, kind, value):
        value = max(0, int(value))
        if kind == 'potion':
            self.potions = value
        elif kind == 'mana':
            self.mana_potions = value
        elif value:
            self.consumables[kind] = value
        else:
            self.consumables.pop(kind, None)

    def bag_stacks(self):
        """背包中的物品堆叠 (每种药水/药剂占一格)。"""
        stacks = []
        for kind, label in (('potion', '治疗药水'), ('mana', '法力药水')):
            n = self.bag_count(kind)
            if n > 0:
                stacks.append({'kind': kind, 'label': label, 'count': n})
        for kind in CONSUMABLES:
            if kind in ('potion', 'mana'):
                continue
            n = self.bag_count(kind)
            if n > 0:
                stacks.append({'kind': kind, 'label': CONSUMABLES[kind]['name'], 'count': n})
        return stacks

    def bag_slots_used(self):
        return len(self.bag_stacks()) + len(self.bag_items)

    def bag_can_add(self, kind):
        if self.bag_count(kind) == 0 and self.bag_slots_used() >= BAG_CAPACITY:
            return False
        return self.bag_count(kind) < POTION_STACK

    def bag_add(self, kind, count=1):
        """放入药水; 返回实际放入数量 (同种药水每格最多 POTION_STACK 个)。"""
        cur = self.bag_count(kind)
        if cur == 0 and self.bag_slots_used() >= BAG_CAPACITY:
            return 0
        add = min(count, max(0, POTION_STACK - cur))
        if add:
            self.bag_set(kind, cur + add)
        return add

    # ---------- 背包中的装备 (每件占 1 格) ----------

    def bag_can_add_item(self):
        return self.bag_slots_used() < BAG_CAPACITY

    def bag_add_item(self, item):
        if not self.bag_can_add_item():
            return False
        self.bag_items.append(item)
        return True

    def bag_remove_item(self, index):
        if 0 <= index < len(self.bag_items):
            return self.bag_items.pop(index)
        return None
