# -*- coding: utf-8 -*-
"""全局配置与数值常量。"""

MAP_W, MAP_H = 48, 15
FOV_RADIUS = 7
MAX_DEPTH = 10
MAX_SKILLS = 5
WALL, FLOOR, STAIRS = '#', '.', '>'
LOG_LINES = 3

PROMOTION_LEVELS = (5, 10, 15)
SKILL_REROLL_BASE = 15
SHOP_REFRESH_BASE = 12

# 转职固定获得 3 个技能, 其余技能位可在商店购买
PROMOTION_SKILL_COUNT = 3
SHOP_SKILL_SLOTS = MAX_SKILLS - PROMOTION_SKILL_COUNT


def exp_for_level(lvl):
    """达到下一级所需经验。"""
    n = lvl - 1
    return 12 + 7 * n + n * n
