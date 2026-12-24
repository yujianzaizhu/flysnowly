# -*- coding: utf-8 -*-
"""游戏实体: 玩家 / 怪物 / 地面物品。"""

from dataclasses import dataclass, field

from ..config import exp_for_level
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
    bestiary: dict = field(default_factory=dict)       # 种族名 -> 交手过的怪物信息
    mods: dict = field(default_factory=new_mods)
    buffs: list = field(default_factory=list)
    dot_turns: int = 0
    dot_dmg: int = 0

    def __post_init__(self):
        self.exp_next = exp_for_level(self.lvl)
        self.hp = self.max_hp
        self.mp = self.max_mp

    def mod(self, key):
        """属性修正 = 装备/被动加成 + 当前增益。"""
        value = self.mods.get(key, 0)
        for b in self.buffs:
            if b['key'] == key:
                value += b['value']
        return value

    @property
    def max_hp(self):
        return max(1, int(self.base_max_hp * (100 + self.mod('hp_pct')) / 100))

    @property
    def atk(self):
        return max(1, int((self.base_atk + self.mod('atk')) * (100 + self.mod('atk_pct')) / 100))

    @property
    def df(self):
        return self.base_df + self.mod('df')

    @property
    def max_mp(self):
        return max(0, self.base_max_mp + self.mod('max_mp'))

    def active_skills(self):
        return [sid for sid in self.skills if SKILLS[sid]['type'] == 'active']

    def passive_skills(self):
        return [sid for sid in self.skills if SKILLS[sid]['type'] == 'passive']
