#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""简易终端肉鸽 (Roguelike) 游戏入口。

用法:
    python roguelike.py [--seed N] [--no-color]
    python -m game [--seed N] [--no-color]

操作:
    WASD / 方向键 / hjkl   移动 (朝怪物移动即攻击)
    1-9 / 0                使用主动技能 (0 为第 10 个; 满层职业技能固定在 5 号键)
    p                      喝治疗药水     m  喝法力药水
    > 或 Enter             站在楼梯上时进入下一层
    Ctrl+Q                 退出

代码结构 (详见 game/__init__.py):
    game/config.py     全局常量与数值公式
    game/data/         纯数据表 (技能 / 职业 / 怪物 / 商店)
    game/core/         几何、视野、实体、地牢生成
    game/systems/      战斗、技能目标、成长转职、商店规则
    game/game.py       Game 状态机与回合编排
    game/ui/           终端控制、文本排版与画面渲染
    game/app.py        命令行应用循环
"""

import sys

from game.app import main

if __name__ == '__main__':
    sys.exit(main())
