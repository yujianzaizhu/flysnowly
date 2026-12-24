# 肉鸽地牢 (Roguelike)

终端字符界面的轻量 Roguelike，纯 Python 标准库实现。

## 运行

```powershell
cd rouglike
python roguelike.py              # 开始游戏 (等价: python -m game)
python roguelike.py --seed 42    # 固定随机种子, 复现同一局地图
python roguelike.py --no-color   # 关闭彩色输出
```

## 操作

| 按键 | 功能 |
| --- | --- |
| `WASD` / 方向键 / `hjkl` | 移动 (朝怪物移动即攻击) |
| `1-5` | 释放主动技能 (屏幕下方显示编号与法力消耗) |
| `p` / `m` | 喝治疗药水 / 法力药水 |
| `>` 或 `Enter` | 站在楼梯上时进入下一层 |
| `q` | 退出游戏 |

转职、技能选择与商店界面: 数字键选择/购买，`r` 重新随机或刷新商品，`q` 离开商店。

## 玩法概要

- 深入 10 层地牢，击败第 10 层的魔王 (半血后狂暴) 获胜。
- 升级: 普通等级随机提升两项属性 (生命 / 攻击 / 防御 / 法力)；
  5 / 10 / 15 级为关键等级，全属性提升并转职 (战士·法师·游侠 → 6 个进阶职业 → 6 个终极职业)。
- 每次转职可从 3 个技能中选 1 个，不满意可花费金币重新随机 (费用逐次递增)。
- 每层都有一位地牢商人 (`&`): 出售技能、装备、药剂，同一层内商品固定 (进出商店不会变化)，可花金币刷新商品。
- 60 个技能: 主动 (单体 / 最近目标 / 范围 / 全体 / 多目标 / 增益 / 治疗) 与
  被动 (暴击 / 闪避 / 减伤 / 吸血 / 魔力护盾 / 荆棘 / 处决等)。

## 目录结构

```
rouglike/
├── roguelike.py        # 入口 (python roguelike.py)
├── game/
│   ├── config.py       # 全局常量与数值公式 (地图尺寸/层数/技能上限/经验曲线)
│   ├── app.py          # 命令行应用循环 (标题页→游戏→结算→重开)
│   ├── game.py         # Game 状态机: 回合编排、战斗流程、覆盖面板、商店交互
│   ├── data/           # 纯数据表: skills / classes / monsters / shop
│   ├── core/           # 基础对象与规则: geometry / fov / entities / dungeon
│   ├── systems/        # 规则计算: combat / skills / progression / shop
│   └── ui/             # 终端界面: terminal / text / render
├── tests/              # unittest 测试套件
└── tools/simulate.py   # Bot 平衡模拟工具
```

依赖方向: `config → data → core → systems → game → ui → app`，模块间无循环依赖。

## 开发

```powershell
# 运行全部单元测试 (38 个用例)
python -m unittest discover -s tests -t .

# Bot 自动游玩 N 局, 输出通关率与死亡深度分布
python tools/simulate.py --seeds 300
```

## 数值调整入口

| 想调整的内容 | 位置 |
| --- | --- |
| 地图尺寸、层数、技能上限、经验曲线 | `game/config.py` |
| 技能效果 / 被动加成 | `game/data/skills.py` |
| 职业与转职分支 | `game/data/classes.py` |
| 怪物属性、深度缩放系数 | `game/data/monsters.py` |
| 商店装备与药剂 | `game/data/shop.py` |
| 战斗伤害公式 (暴击/减伤/护盾/荆棘) | `game/systems/combat.py` |
| 升级与转职规则 | `game/systems/progression.py` |
| 技能目标选择规则 | `game/systems/skills.py` |
| 商店商品生成与价格 | `game/systems/shop.py` |
