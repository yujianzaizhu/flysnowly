# -*- coding: utf-8 -*-
"""肉鸽地牢 (Roguelike) 游戏引擎包。

模块分层:
    config      全局常量与数值公式
    data/       纯数据表 (技能 / 职业 / 怪物 / 商店)
    core/       基础对象与规则: 几何、视野、实体、地牢生成
    systems/    规则计算: 战斗、技能选目标、成长转职、商店
    game        状态机与回合编排 (Game)
    persistence 存档系统 (JSON 序列化 / 读取继续游戏)
    ui/         终端渲染 (terminal / text / render)
    app         命令行应用循环 (python roguelike.py 的入口)
"""

from .core.entities import Item, Monster, Player
from .game import Game

__all__ = ['Game', 'Player', 'Monster', 'Item']
