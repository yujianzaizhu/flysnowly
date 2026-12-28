# -*- coding: utf-8 -*-
"""商店消耗品数据表 (装备定义见 data/equipment.py)。

属性药剂: 力量 / 敏捷 / 智力 (属性系统) 与 生命 / 法力 (永久上限加成)。
元组: (名称, 加成字段, 数值, 基础价格)
字段为属性名时提升对应属性, 为 mod 名 (hp / max_mp) 时写入永久属性修正。
"""

ELIXIRS = [
    ('生命药剂', 'hp', 12, 30),
    ('力量药剂', 'strength', 1, 44),
    ('敏捷药剂', 'dexterity', 1, 44),
    ('智力药剂', 'intellect', 1, 44),
    ('魔力药剂', 'max_mp', 10, 26),
]

ELIXIR_STAT_LABELS = {
    'hp': '生命',
    'strength': '力量',
    'dexterity': '敏捷',
    'intellect': '智力',
    'max_mp': '法力',
}
