# -*- coding: utf-8 -*-
"""游戏实体: 玩家 / 怪物 / 地面物品。"""

from dataclasses import dataclass, field

from ..config import BAG_CAPACITY, POTION_STACK, exp_for_level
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
    base_max_hp: int = 45
    base_atk: int = 9
    base_df: int = 2
    base_max_mp: int = 12
    base_mp_regen: int = 1
    lvl: int = 1
    exp: int = 0
    exp_next: int = 10
    gold: int = 40
    potions: int = 3
    mana_potions: int = 0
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

    @property
    def max_hp(self):
        return max(1, int(self.base_max_hp * (100 + self.mod('hp_pct')) / 100))

    @property
    def atk(self):
        return max(1, int((self.base_atk + self.mod('atk')) * (100 + self.mod('atk_pct')) / 100))

    @property
    def df(self):
        return max(1, int((self.base_df + self.mod('df')) * (100 + self.mod('df_pct')) / 100))

    @property
    def max_mp(self):
        return max(0, int((self.base_max_mp + self.mod('max_mp')) * (100 + self.mod('mp_pct')) / 100))

    def active_skills(self):
        return [sid for sid in self.skills if SKILLS[sid]['type'] == 'active']

    def passive_skills(self):
        return [sid for sid in self.skills if SKILLS[sid]['type'] == 'passive']

    # ---------- 背包: 10 格, 每种药水占 1 格, 一格最多堆 10 个 ----------

    def bag_count(self, kind):
        return self.potions if kind == 'potion' else self.mana_potions

    def bag_set(self, kind, value):
        if kind == 'potion':
            self.potions = max(0, value)
        else:
            self.mana_potions = max(0, value)

    def bag_stacks(self):
        """背包中的物品堆叠 (每种药水占一格)。"""
        stacks = []
        for kind, label in (('potion', '治疗药水'), ('mana', '法力药水')):
            n = self.bag_count(kind)
            if n > 0:
                stacks.append({'kind': kind, 'label': label, 'count': n})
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
