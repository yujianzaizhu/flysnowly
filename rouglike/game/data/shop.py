# -*- coding: utf-8 -*-
"""商店消耗品数据表 (装备定义见 data/equipment.py)。"""

# 属性药剂: (名称, 属性字段, 数值, 价格)
ELIXIRS = [
    ('生命药剂', 'base_max_hp', 15, 30),
    ('力量药剂', 'base_atk', 2, 42),
    ('坚韧药剂', 'base_df', 1, 36),
    ('魔力药剂', 'base_max_mp', 10, 26),
]

ELIXIR_STAT_LABELS = {
    'base_max_hp': '最大生命',
    'base_atk': '攻击',
    'base_df': '防御',
    'base_max_mp': '最大法力',
}

