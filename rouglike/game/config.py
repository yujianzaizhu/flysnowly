# -*- coding: utf-8 -*-
"""全局配置与数值常量。"""

MAP_W, MAP_H = 64, 20
FOV_RADIUS = 8
MAX_DEPTH = 10
MAX_SKILLS = 6
WALL, FLOOR, STAIRS = '#', '.', '>'
LOG_LINES = 3

PROMOTION_LEVELS = (5, 10, 15)
SKILL_REROLL_BASE = 15
SHOP_REFRESH_BASE = 12

# 技能分类等级上限: 通用 / 专属 / 隐藏 / 种族
MAX_SKILL_LEVELS = {'generic': 3, 'class': 5, 'hidden': 10, 'race': 5}
SKILL_LEVEL_GROWTH = 0.15   # 技能每升 1 级, 数值效果 +15%
SKILL_CAT_LABELS = {'generic': '通用', 'class': '专属', 'hidden': '隐藏', 'race': '种族'}

HIDDEN_SKILL_LEVEL = 10     # 10 级后解锁隐藏技能与商店技能升级
BESTIARY_PAGE_SIZE = 6      # 怪物图鉴每页显示条数 (每条 3 行)


def exp_for_level(lvl):
    """达到下一级所需经验 (5 级前平缓, 之后逐级加速, 最终约 17-18 级)。"""
    n = lvl - 1
    return 12 + 7 * n + n * n + max(0, lvl - 5) ** 3
