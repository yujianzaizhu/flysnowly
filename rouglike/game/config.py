# -*- coding: utf-8 -*-
"""全局配置与数值常量。"""

MAP_W, MAP_H = 64, 20
FOV_RADIUS = 8
MAX_DEPTH = 30
MAX_SKILLS = 10             # 技能栏上限 (主动 + 被动)
WALL, FLOOR, STAIRS = '#', '.', '>'
HAZARD = '~'                # 危险地面 (酸液): 踩到会受伤
HAZARD_DMG_PCT = 6          # 踩到酸液损失最大生命的百分比
HAZARD_TURNS = 12           # 酸液等环境地形的持续时间 (玩家回合计, 到期自动挥发)

# 状态类效果持续时间: 技能增益/减益与药剂在基础回合数上额外延长
STATUS_TURN_BONUS = 3       # 主动技能增益/减益的额外回合数
POTION_BUFF_TURNS = 10      # 增益类药剂的持续回合数

# 暴击: 暴击率上限与「技能暴击加成为普通攻击的一半」
CRIT_CHANCE_CAP = 60
SKILL_CRIT_DAMAGE_FACTOR = 0.5

# 商店隐藏商品 (神器装备 / 隐藏技能 / 隐藏药剂): 单次生成的总概率随层数提升, 30 层为 2%
SHOP_HIDDEN_CHANCE = 0.02       # 隐藏商品概率上限 (30 层时)


def shop_hidden_chance(depth):
    """该层商店出现隐藏商品的概率: 随层数线性提升, 30 层为 2%。"""
    return SHOP_HIDDEN_CHANCE * max(0, min(30, int(depth))) / 30

# 怪物技能等级 (Lv.1 ~ Lv.30, 等于所在层数):
#   被动数值 = Lv.1 基础值 × (1 + 0.25 × (等级-1)); 每 10 级有一层额外增强
MONSTER_SKILL_MAX_LEVEL = 30
MONSTER_SKILL_LEVEL_GROWTH = 0.25
MONSTER_ACTIVE_LEVEL_GROWTH = 0.01   # 主动技能倍率/数值的每级成长
LOG_LINES = 20              # 日志历史保留条数 (右侧栏可显示更多日志)
TOP_LOG_LINES = 4           # 窄终端 (上下布局) 时地图下方显示的日志行数
SIDEBAR_W = 40              # 右侧栏 (状态 + 日志) 宽度; 终端足够宽时启用左右布局

# 转职关键等级: 第一次 5 级, 之后平滑推进 (12 级进阶, 20 级顶阶)
PROMOTION_LEVELS = (5, 12, 20)
SKILL_REROLL_BASE = 15
SHOP_REFRESH_BASE = 12
MAX_SHOP_REFRESHES = 30     # 商店刷新次数上限 (30 层)


def shop_refresh_limit(depth):
    """该层商店最多可刷新的次数: 1 层 1 次 ... 30 层 30 次 (与层数相同, 上限 30)。"""
    return max(1, min(MAX_SHOP_REFRESHES, int(depth)))

# 每层可自由行动 (移动/攻击/施法) 的回合数上限; 超过后每回合流失生命与法力
# (上限不能太少: 正常清怪+逛商店约需 150~350 回合, 因此设为 272 起、每层 +12)
FLOOR_MOVE_BASE = 260
FLOOR_MOVE_PER_DEPTH = 12
OVERSTAY_HP_PCT = 4         # 超时后每回合流失最大生命的百分比
OVERSTAY_MP_PCT = 4         # 超时后每回合流失最大法力的百分比


def floor_move_limit(depth):
    """该层允许的自由行动回合数 (超过后开始流失生命与法力)。"""
    return FLOOR_MOVE_BASE + FLOOR_MOVE_PER_DEPTH * max(1, depth)

# 技能分类等级上限: 通用 / 专属 / 隐藏 / 种族 (均最高 10 级); 职业本命被动每 5 级自动 +1 (最高 5 级);
# 三转(20 级)自动获得的满层职业技能靠熟练度+金币在商店升级 (最高 5 级);
# 融合技能上限 = FUSED_BASE_CAP + 技能融合等级
MAX_SKILL_LEVELS = {'generic': 10, 'class': 10, 'hidden': 10, 'race': 10, 'heart': 5,
                    'capstone': 5, 'fused': 10}
# 每次转职可学习的技能数量 (可替换已有技能)
SKILLS_PER_PROMOTION = 2
SKILL_OPTION_COUNT = 5      # 转职时可选的技能数量 (五选一, 每次转职学 2 个)
CAPSTONE_SKILL_SLOT = 4     # 满层职业技能 (主动类, 如「猎杀」) 固定在 5 号键 (下标 4), 防误触
SKILL_LEVEL_GROWTH = 0.15   # 技能每升 1 级, 数值效果 +15%
SKILL_CAT_LABELS = {'generic': '通用', 'class': '专属', 'hidden': '隐藏', 'race': '种族',
                    'heart': '职业', 'capstone': '满层', 'fused': '融合'}

# 技能关键等级质变: 达到这些技能等级时出现新词条/延长持续回合, 同时法力消耗提高
SKILL_EVOLVE_LEVELS = (3, 6, 9)
SKILL_EVOLVE_COST_UP = 2    # 每次质变后该技能的法力消耗 +2

# 满层职业技能 (三转自动获得) 升级: 需要熟练度 (战士/游侠=充能次数, 法师=技能使用次数) 与大量金币, 在商店升级
CAPSTONE_PROF_PER_LEVEL = 15    # 从 Lv.L 升到 Lv.L+1 需要的熟练度 = 15 × L
CAPSTONE_GOLD_PER_LEVEL = 300   # 金币消耗 = 300 × L + 层数 × 20
CAPSTONE_GOLD_DEPTH = 20

# 技能融合: 融合技能等级上限 = FUSED_BASE_CAP + 技能融合等级
FUSED_BASE_CAP = 10
# 潜行: 潜行中首次攻击的伤害加成 (%)
STEALTH_BONUS_DMG_PCT = 100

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
