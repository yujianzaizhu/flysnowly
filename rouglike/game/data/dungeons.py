# -*- coding: utf-8 -*-
"""副本数据: 守门人 / 传送门 / 副本怪物种族·职业技能 / 泰坦与传奇英雄。

副本入口: 第 10 / 15 / 20 / 25 层各有一名「副本守门人」(领主级), 击败后掉落传送门;
踩上传送门可选择是否进入副本。副本为两层大地图, 没有商店, 第 2 层有楼梯可提前离开。
通关 (击败第 2 层全部首领) 后传送门消失。

前三个副本 (亡灵古牢 / 灵魂之森 / 巨龙巢穴):
    第 1 层: 3 个小首领 + 层数×5 的各类兵 (种族 + 职业: 弓手/刺客/法师/骑兵/战士)
    第 2 层: 4 个首领分布在不同区域, 每个首领带 层数/5 只高级怪
遗失战场 (25 层):
    第 1 层: 10 个「堕落·泰坦」: 泰坦种族技能 (每个满阶职业不同, 含 5 全抗性 + 5 神力增幅)
    第 2 层: 6 个「魔化·传奇」英雄 (每个三转满阶职业一名): 传奇之心 (10 全抗性 + 10 神力增幅)
             + 传奇职业技能 + 职业专属技能 + 满阶技能 + 6 项职业技能
"""

# 副本 id -> 定义 (floor 为入口层数)
DUNGEONS = {
    'necropolis': {
        'name': '亡灵古牢', 'floor': 10, 'race_label': '亡灵', 'races': ('undead',),
        'color': 'bright_white',
        'desc': '亡灵的牢狱: 3 个亡灵小首领带着大量亡灵兵把守 (弓手/刺客/法师/骑兵/战士)',
    },
    'soul_forest': {
        'name': '灵魂之森', 'floor': 15, 'race_label': '精灵', 'races': ('elf',),
        'color': 'bright_green',
        'desc': '精灵的魂栖之地: 3 个精灵小首领带着精灵兵把守 (弓手/刺客/法师/骑兵/战士)',
    },
    'dragon_lair': {
        'name': '巨龙巢穴', 'floor': 20, 'race_label': '巨龙',
        'races': ('red_dragon', 'ice_dragon', 'black_dragon'), 'color': 'bright_red',
        'desc': '红龙 / 冰龙 / 黑龙 三个龙族混居的巢穴: 3 个龙族小首领带着龙兵把守',
    },
    'fallen_field': {
        'name': '遗失战场', 'floor': 25, 'race_label': '泰坦', 'races': (), 'color': 'bright_magenta',
        'desc': '遗失的远古战场: 第 1 层 10 个堕落·泰坦, 第 2 层 6 个魔化·传奇英雄 (每个满阶职业一名)',
    },
}
DUNGEON_FLOORS = {10: 'necropolis', 15: 'soul_forest', 20: 'dragon_lair', 25: 'fallen_field'}
FALLEN_FIELD = 'fallen_field'

# ---------------- 神器掉落概率 ----------------
LOW_ARTIFACT_MIN_DEPTH = 10         # 低级神器: 10 层及以上才会掉落 / 商店刷新
BOSS_ARTIFACT_MIN_DEPTH = 20        # 高级神器: 20 层及以上才会掉落 / 商店刷新


def low_artifact_chance(depth):
    """10 层及以上 Boss 掉落低级神器的概率: 5% ~ 10% (随楼层提升)。"""
    if depth < LOW_ARTIFACT_MIN_DEPTH:
        return 0.0
    t = min(1.0, (depth - LOW_ARTIFACT_MIN_DEPTH) / 15.0)
    return 0.05 + 0.05 * t


def boss_artifact_chance(depth):
    """20 层及以上 Boss 掉落高级神器的概率: 0.5% ~ 1% (随楼层提升)。"""
    if depth < BOSS_ARTIFACT_MIN_DEPTH:
        return 0.0
    t = min(1.0, (depth - BOSS_ARTIFACT_MIN_DEPTH) / 10.0)
    return 0.005 + 0.005 * t


def dungeon_boss_artifact_chance(depth):
    """副本首领掉落低级神器的概率 (5% ~ 10%, 与 low_artifact_chance 相同)。"""
    return low_artifact_chance(depth)


TITAN_ARTIFACT_CHANCE = 0.20        # 遗失战场: 每只堕落·泰坦 20% 掉落通用神器 (高级)

# ---------------- 遗失战场: 神性绽放 (同层一个首领死亡时, 其余首领获得永久强化) ----------------
DIVINE_BLOOM_GAIN = {1: 2, 2: 5}    # 第 1 层 +2, 第 2 层 +5 (全抗性 + 神力增幅)
DIVINE_BLOOM_HEAL_PCT = 50          # 神性绽放同时回复一半最大生命 (状态恢复一半)

# 副本守门人 (击败后掉落对应副本的传送门)
GATEKEEPERS = {
    'necropolis': {'name': '骸骨典狱长', 'sym': 'G', 'color': 'bright_white',
                   'abilities': ['bone_slash', 'curse', 'crush'], 'profile': 'balanced'},
    'soul_forest': {'name': '森林守卫长', 'sym': 'G', 'color': 'bright_green',
                    'abilities': ['venom_bite', 'mend', 'sunder'], 'profile': 'anti_ranger'},
    'dragon_lair': {'name': '龙巢守卫', 'sym': 'G', 'color': 'bright_red',
                    'abilities': ['crush', 'demon_rage', 'curse'], 'profile': 'anti_warrior'},
    'fallen_field': {'name': '战场守望者', 'sym': 'G', 'color': 'bright_magenta',
                     'abilities': ['crush', 'sunder', 'hex', 'mana_burn'], 'profile': 'final'},
}

# ---------------- 副本兵种: 种族 + 职业 ----------------

DUNGEON_CLASSES = ('archer', 'assassin', 'mage', 'cavalry', 'warrior')
DUNGEON_CLASS_LABELS = {'archer': '弓手', 'assassin': '刺客', 'mage': '法师',
                        'cavalry': '骑兵', 'warrior': '战士'}
DUNGEON_CLASS_SYMBOLS = {'archer': 'a', 'assassin': 'i', 'mage': 'm',
                         'cavalry': 'c', 'warrior': 'w'}
DUNGEON_CLASS_SKILLS = {'archer': 'cls_archer', 'assassin': 'cls_assassin', 'mage': 'cls_mage',
                        'cavalry': 'cls_cavalry', 'warrior': 'cls_warrior'}
# 职业攻击距离 (近战 1, 远程 2~3)
DUNGEON_CLASS_RANGE = {'archer': 3, 'mage': 2, 'cavalry': 2, 'warrior': 1, 'assassin': 1}
STEALTH_CLASSES = ('assassin',)         # 刺客类副本怪隐身: 只有进入玩家攻击范围才会显身

DUNGEON_RACE_LABELS = {'undead': '亡灵', 'elf': '精灵', 'red_dragon': '红龙',
                       'ice_dragon': '冰龙', 'black_dragon': '黑龙'}
DUNGEON_RACE_SYMBOLS = {'undead': 'u', 'elf': 'e', 'red_dragon': 'R', 'ice_dragon': 'I',
                        'black_dragon': 'K'}
DUNGEON_RACE_COLORS = {'undead': 'bright_white', 'elf': 'bright_green', 'red_dragon': 'red',
                       'ice_dragon': 'cyan', 'black_dragon': 'magenta'}
DUNGEON_RACE_SKILLS = {'undead': 'race_undead', 'elf': 'race_elf', 'red_dragon': 'race_red_dragon',
                       'ice_dragon': 'race_ice_dragon', 'black_dragon': 'race_black_dragon'}

# ---------------- 三转满阶职业 (遗失战场) ----------------

TIER3_CLASSES = ('wargod', 'judicator', 'sage', 'element_lord', 'arrow_god', 'shadow_dancer')
TIER3_CLASS_LABELS = {'wargod': '战神', 'judicator': '神罚骑士', 'sage': '大贤者',
                      'element_lord': '元素之主', 'arrow_god': '箭神', 'shadow_dancer': '影舞者'}
# 泰坦种族技能: 每个满阶职业不同, 均包含 5 点全抗性 + 5 点神力增幅
TITAN_RACE_SKILLS = {'wargod': 'titan_wargod', 'judicator': 'titan_judicator', 'sage': 'titan_sage',
                     'element_lord': 'titan_element_lord', 'arrow_god': 'titan_arrow_god',
                     'shadow_dancer': 'titan_shadow_dancer'}
# 传奇职业技能 (每个满阶职业不同)
LEGEND_CLASS_SKILLS_MAP = {'wargod': 'legend_wargod', 'judicator': 'legend_judicator',
                           'sage': 'legend_sage', 'element_lord': 'legend_element_lord',
                           'arrow_god': 'legend_arrow_god', 'shadow_dancer': 'legend_shadow_dancer'}
# 传奇英雄的职业专属技能 / 满阶技能
LEGEND_EXCLUSIVE_SKILLS = {'wargod': 'legend_ex_wargod', 'judicator': 'legend_ex_judicator',
                           'sage': 'legend_ex_sage', 'element_lord': 'legend_ex_element_lord',
                           'arrow_god': 'legend_ex_arrow_god',
                           'shadow_dancer': 'legend_ex_shadow_dancer'}
LEGEND_CAPSTONE_SKILLS = {'wargod': 'legend_cap_wargod', 'judicator': 'legend_cap_judicator',
                          'sage': 'legend_cap_sage', 'element_lord': 'legend_cap_element_lord',
                          'arrow_god': 'legend_cap_arrow_god',
                          'shadow_dancer': 'legend_cap_shadow_dancer'}
# 传奇英雄可用的职业技能 (每名至少 6 项)
LEGEND_CLASS_ACTIVES = {
    'wargod': ('crush', 'sunder', 'hex', 'drain_hp', 'demon_rage', 'cls_warrior'),
    'judicator': ('crush', 'sunder', 'hex', 'mana_burn', 'demon_rage', 'mend'),
    'sage': ('curse', 'mana_burn', 'sunder', 'drain_mp', 'demon_rage', 'cls_mage'),
    'element_lord': ('curse', 'mana_burn', 'venom_bite', 'hex', 'demon_rage', 'cls_mage'),
    'arrow_god': ('gnaw', 'drain_dex', 'sunder', 'hex', 'demon_rage', 'cls_archer'),
    'shadow_dancer': ('venom_bite', 'drain_dex', 'sunder', 'hex', 'mana_burn', 'cls_assassin'),
}
LEGEND_HERO_NAMES = ('亚历山大', '吉尔伽美什', '凯撒', '汉尼拔', '斯巴达克', '项羽')
# 满阶技能为「复活」的职业 (传奇英雄拥有 1 次复活)
LEGEND_REVIVE_CLASSES = ('wargod', 'judicator')

# ---------------- 副本怪物技能 (与 MONSTER_SKILLS 合并) ----------------

DUNGEON_MONSTER_SKILLS = {
    # ---- 副本兵种族技能 (被动, 随怪物技能等级成长) ----
    'race_undead': {'name': '亡灵之躯', 'type': 'passive', 'dmg_reduce': 2, 'crit_res': 2,
                    'heal_res': 2, 'desc': '亡灵之躯: 受到伤害降低, 暴击减免与重伤'},
    'race_elf': {'name': '精灵之敏', 'type': 'passive', 'dodge': 2, 'crit': 2, 'ranged_dodge': 2,
                 'desc': '精灵之敏: 闪避率、暴击率与远程闪避提升'},
    'race_red_dragon': {'name': '红龙鳞甲', 'type': 'passive', 'dmg_reduce': 3, 'elem_res': 2,
                        'desc': '红龙鳞甲: 受到伤害降低, 元素抗性提升'},
    'race_ice_dragon': {'name': '冰龙寒鳞', 'type': 'passive', 'crit_res': 3, 'phys_res': 2,
                        'desc': '冰龙寒鳞: 暴击减免与物理抗性提升'},
    'race_black_dragon': {'name': '黑龙暗鳞', 'type': 'passive', 'dodge': 3, 'lifesteal': 3,
                          'desc': '黑龙暗鳞: 闪避率与攻击吸血提升'},
    # ---- 副本兵职业技能 (主动) ----
    'cls_archer': {'name': '穿刺射击', 'type': 'active', 'kind': 'heavy', 'mult': 1.6, 'cooldown': 3,
                   'desc': '穿刺射击, 造成 160% 攻击伤害'},
    'cls_assassin': {'name': '致命刺杀', 'type': 'active', 'kind': 'heavy', 'mult': 1.9, 'cooldown': 3,
                     'desc': '致命刺杀, 造成 190% 攻击伤害'},
    'cls_mage': {'name': '暗影法术', 'type': 'active', 'kind': 'poison', 'mult': 1.3, 'dot': (3, 6),
                 'cooldown': 4, 'desc': '造成 130% 攻击伤害并诅咒目标 3 回合 (每回合 6 伤害)'},
    'cls_cavalry': {'name': '冲锋践踏', 'type': 'active', 'kind': 'heavy', 'mult': 1.8, 'cooldown': 4,
                    'desc': '冲锋践踏, 造成 180% 攻击伤害'},
    'cls_warrior': {'name': '战技斩击', 'type': 'active', 'kind': 'heavy', 'mult': 1.55, 'cooldown': 3,
                    'desc': '战技斩击, 造成 155% 攻击伤害'},
    # ---- 泰坦种族技能 (每个满阶职业不同; 5 全抗性 + 5 神力增幅) ----
    'titan_wargod': {'name': '泰坦·战神之怒', 'type': 'passive', 'all_res': 5, 'divine_amp': 5,
                     'atk_pct': 6, 'desc': '泰坦战神: 5 全抗性, 5 神力增幅, 攻击 +6%'},
    'titan_judicator': {'name': '泰坦·神罚壁垒', 'type': 'passive', 'all_res': 5, 'divine_amp': 5,
                        'dmg_reduce': 6, 'df': 2,
                        'desc': '泰坦神罚: 5 全抗性, 5 神力增幅, 减伤 +6%, 防御 +2'},
    'titan_sage': {'name': '泰坦·贤者智慧', 'type': 'passive', 'all_res': 5, 'divine_amp': 5,
                   'magic_res': 6, 'desc': '泰坦贤者: 5 全抗性, 5 神力增幅, 魔法抗性 +6%'},
    'titan_element_lord': {'name': '泰坦·元素统御', 'type': 'passive', 'all_res': 5, 'divine_amp': 5,
                           'elem_res': 6, 'desc': '泰坦元素之主: 5 全抗性, 5 神力增幅, 元素抗性 +6%'},
    'titan_arrow_god': {'name': '泰坦·猎神之瞳', 'type': 'passive', 'all_res': 5, 'divine_amp': 5,
                        'crit': 6, 'desc': '泰坦箭神: 5 全抗性, 5 神力增幅, 暴击 +6%'},
    'titan_shadow_dancer': {'name': '泰坦·影舞之影', 'type': 'passive', 'all_res': 5,
                            'divine_amp': 5, 'dodge': 6,
                            'desc': '泰坦影舞者: 5 全抗性, 5 神力增幅, 闪避 +6%'},
    # ---- 传奇之心 (10 全抗性 + 10 神力增幅) ----
    'legend_heart': {'name': '传奇之心', 'type': 'passive', 'all_res': 10, 'divine_amp': 10,
                     'desc': '传奇之心: 10 点全抗性与 10 点神力增幅'},
    # ---- 传奇职业技能 (每个满阶职业不同) ----
    'legend_wargod': {'name': '传奇·不灭战意', 'type': 'passive', 'dmg_reduce': 8, 'lifesteal': 8,
                      'desc': '传奇职业技能: 受到伤害 -8%, 攻击吸血 8%'},
    'legend_judicator': {'name': '传奇·神圣裁决', 'type': 'passive', 'crit_res': 10, 'df': 3,
                         'desc': '传奇职业技能: 暴击减免 10%, 防御 +3'},
    'legend_sage': {'name': '传奇·真理之眼', 'type': 'passive', 'magic_res': 10, 'magic_reflect': 5,
                    'desc': '传奇职业技能: 魔法抗性 10%, 5% 概率反射法术'},
    'legend_element_lord': {'name': '传奇·元素浩劫', 'type': 'passive', 'elem_res': 10,
                            'magic_res': 5,
                            'desc': '传奇职业技能: 元素抗性 10%, 魔法抗性 5%'},
    'legend_arrow_god': {'name': '传奇·猎神', 'type': 'passive', 'crit': 10, 'ranged_dodge': 10,
                         'desc': '传奇职业技能: 暴击率 10%, 远程闪避 10%'},
    'legend_shadow_dancer': {'name': '传奇·影舞', 'type': 'passive', 'dodge': 10,
                             'phys_refract': 5,
                             'desc': '传奇职业技能: 闪避率 10%, 物理折射 5%'},
    # ---- 职业专属技能 (每个满阶职业不同) ----
    'legend_ex_wargod': {'name': '血潮·传奇', 'type': 'passive', 'atk_pct': 10,
                         'desc': '职业专属: 攻击 +10%'},
    'legend_ex_judicator': {'name': '圣光壁垒·传奇', 'type': 'passive', 'dmg_reduce': 6, 'df': 2,
                            'desc': '职业专属: 受到伤害 -6%, 防御 +2'},
    'legend_ex_sage': {'name': '奥术之躯·传奇', 'type': 'passive', 'magic_res': 8, 'regen': 2,
                       'desc': '职业专属: 魔法抗性 8%, 每回合回复 2% 最大生命'},
    'legend_ex_element_lord': {'name': '元素军团·传奇', 'type': 'passive', 'elem_res': 8,
                               'magic_reflect': 4,
                               'desc': '职业专属: 元素抗性 8%, 4% 概率反射法术'},
    'legend_ex_arrow_god': {'name': '猎杀·传奇', 'type': 'passive', 'crit': 8, 'atk_pct': 4,
                            'desc': '职业专属: 暴击率 8%, 攻击 +4%'},
    'legend_ex_shadow_dancer': {'name': '暗影披风·传奇', 'type': 'passive', 'dodge': 8,
                                'phys_refract': 6,
                                'desc': '职业专属: 闪避率 8%, 物理折射 6%'},
    # ---- 满阶技能 (传奇英雄的满阶职业技能效果) ----
    'legend_cap_wargod': {'name': '满阶·战神不灭', 'type': 'passive', 'dmg_reduce': 6,
                          'lifesteal': 5, 'desc': '满阶技能: 受到伤害 -6%, 吸血 5% (并可复活 1 次)'},
    'legend_cap_judicator': {'name': '满阶·圣光重生', 'type': 'passive', 'dmg_reduce': 6,
                             'crit_res': 5, 'desc': '满阶技能: 受到伤害 -6%, 暴击减免 5% (并可复活 1 次)'},
    'legend_cap_sage': {'name': '满阶·技能融合', 'type': 'passive', 'magic_res': 6,
                        'dmg_reduce': 4, 'desc': '满阶技能: 魔法抗性 6%, 受到伤害 -4%'},
    'legend_cap_element_lord': {'name': '满阶·元素军团', 'type': 'passive', 'elem_res': 6,
                                'dmg_reduce': 4, 'desc': '满阶技能: 元素抗性 6%, 受到伤害 -4%'},
    'legend_cap_arrow_god': {'name': '满阶·猎杀', 'type': 'passive', 'crit': 6, 'lifesteal': 4,
                             'desc': '满阶技能: 暴击率 6%, 吸血 4%'},
    'legend_cap_shadow_dancer': {'name': '满阶·影舞', 'type': 'passive', 'dodge': 6,
                                 'crit': 4, 'desc': '满阶技能: 闪避率 6%, 暴击率 4%'},
}
