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
    is_boss: bool = False
    stun: int = 0
    dot_turns: int = 0
    dot_dmg: int = 0
    enraged: bool = False


@dataclass
class Item:
    x: int
    y: int
    kind: str
    value: int = 0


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
    gold: int = 25
    potions: int = 2
    mana_potions: int = 0
    kills: int = 0
    cls: str = ''
    skills: list = field(default_factory=list)
    bought_skills: int = 0
    mods: dict = field(default_factory=new_mods)
    buffs: list = field(default_factory=list)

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
