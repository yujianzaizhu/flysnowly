# -*- coding: utf-8 -*-
"""怪物数据表与生成规则。

模板元组: (名称, 符号, 颜色, 生命, 攻击, 防御, 经验, 最低出现深度)
"""

from ..config import MAX_DEPTH

MONSTER_TEMPLATES = [
    ('老鼠', 'r', 'gray', 9, 5, 0, 6, 1),
    ('蝙蝠', 'b', 'bright_magenta', 11, 5, 0, 7, 1),
    ('哥布林', 'g', 'green', 22, 9, 1, 11, 2),
    ('巨型蜘蛛', 'x', 'bright_white', 32, 11, 1, 15, 3),
    ('骷髅兵', 's', 'bright_white', 46, 13, 3, 21, 4),
    ('兽人', 'o', 'yellow', 70, 16, 3, 30, 5),
    ('石像鬼', 'G', 'cyan', 95, 20, 5, 37, 6),
    ('暗影法师', 'w', 'bright_blue', 90, 24, 3, 44, 7),
    ('巨魔', 'T', 'green', 150, 27, 4, 55, 8),
    ('深渊恶魔', 'd', 'bright_red', 200, 32, 6, 72, 9),
]
BOSS_TEMPLATE = ('魔王', 'D', 'bright_red', 640, 46, 10, 220, MAX_DEPTH)

DEPTH_SCALE = 0.15  # 每超出最低出现深度 1 层, 生命与攻击 +15%


def pick_template(rng, depth):
    """按深度挑选普通怪物模板 (Boss 模板不参与)。"""
    avail = [t for t in MONSTER_TEMPLATES if t[7] <= depth <= t[7] + 2 and t[7] < MAX_DEPTH]
    return rng.choice(avail)
