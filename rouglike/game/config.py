# -*- coding: utf-8 -*-
"""全局配置与数值常量。"""

MAP_W, MAP_H = 64, 20
FOV_RADIUS = 8
MAX_DEPTH = 30
MAX_SKILLS = 6
WALL, FLOOR, STAIRS = '#', '.', '>'
HAZARD = '~'                # 危险地面 (酸液): 踩到会受伤
HAZARD_DMG_PCT = 6          # 踩到酸液损失最大生命的百分比
LOG_LINES = 10              # 日志历史保留条数 (右侧栏可显示更多日志)
TOP_LOG_LINES = 3           # 窄终端 (上下布局) 时地图下方显示的日志行数
SIDEBAR_W = 34              # 右侧栏 (状态 + 日志) 宽度; 终端足够宽时启用左右布局

PROMOTION_LEVELS = (5, 10, 15)
SKILL_REROLL_BASE = 15
SHOP_REFRESH_BASE = 12

# 技能分类等级上限: 通用 / 专属 / 隐藏 / 种族 (均最高 10 级); 职业本命被动每 5 级自动 +1 (最高 5 级)
MAX_SKILL_LEVELS = {'generic': 10, 'class': 10, 'hidden': 10, 'race': 10, 'heart': 5}
# 每次转职可学习的技能数量 (可替换已有技能)
SKILLS_PER_PROMOTION = 2
SKILL_LEVEL_GROWTH = 0.15   # 技能每升 1 级, 数值效果 +15%
SKILL_CAT_LABELS = {'generic': '通用', 'class': '专属', 'hidden': '隐藏', 'race': '种族', 'heart': '职业'}

HIDDEN_SKILL_LEVEL = 10     # 10 级后解锁隐藏技能与商店技能升级
BESTIARY_PAGE_SIZE = 6      # 怪物图鉴每页显示条数 (每条 3 行)

BAG_CAPACITY = 10           # 背包格数: 每种药水占 1 格, 一格最多堆 10 个
POTION_STACK = 10
HEART_LEVEL_STEP = 5        # 每 5 级自动升 1 级职业本命被动

AUTHOR_SIGNATURE = 'Flysnowly · Copilot SDK'   # 通关画面固定作者署名
LEADERBOARD_SIZE = 5                           # 通关积分排行榜显示条数


def exp_for_level(lvl):
    """达到下一级所需经验 (5 级前平缓, 之后逐级加速, 最终约 17-18 级)。"""
    n = lvl - 1
    return 12 + 7 * n + n * n + max(0, lvl - 5) ** 3
