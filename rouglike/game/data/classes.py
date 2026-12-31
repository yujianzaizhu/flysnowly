# -*- coding: utf-8 -*-
"""职业数据表。

转职关键等级 (见 config.PROMOTION_LEVELS): 5 / 12 / 20 级, 平滑晋升
tier 1 (5 级): 战士 / 法师 / 游侠
tier 2 (12 级): 每个基础职业二选一 (狂战士/圣骑士, 大法师/元素使, 神射手/刺客)
tier 3 (20 级): 终极职业 (自动晋升), 三转时自动获得该系的「满层职业技能」(不占技能栏, 不可遗忘):
    战士系 (战神/神罚骑士): 复活 (击杀充能 → 随机属性点, 充能完成可复活)
    法师系 (大贤者/元素之主): 技能融合 (融合职业技能 + 非职业技能)
    游侠系 (箭神/影舞者): 猎杀 (暴击/击杀充能 → 狂猎神力)

feature 为该职业的特色说明 (转职面板显示); grant 为三转自动获得的满层职业技能 id;
skills 为该职业可学习的技能池。
"""

BASE_CLASSES = ['warrior', 'mage', 'ranger']

CLASSES = {
    'warrior': {'name': '战士', 'color': 'bright_red', 'desc': '近战与生存的专家',
                'feature': '力量与生命成长最高, 近战 1 格物理攻击',
                'skills': ['heavy_strike', 'whirlwind', 'battle_cry', 'toughness', 'bloodthirst',
                           'iron_wall', 'armor_break', 'true_cleave', 'unyielding',
                           'armor_crush', 'sunder_focus'],
                'next': ['berserker', 'paladin']},
    'mage': {'name': '法师', 'color': 'bright_blue', 'desc': '毁灭性的法术输出',
             'feature': '智力与法伤成长最高, 3 格远程法术攻击',
             'skills': ['fireball', 'frost_nova', 'arcane_missiles', 'mana_surge', 'spell_power',
                        'mana_shield', 'thunder_strike', 'void_pierce', 'spell_insight',
                        'spell_break', 'arcane_penetration'],
             'next': ['archmage', 'elementalist']},
    'ranger': {'name': '游侠', 'color': 'bright_green', 'desc': '敏捷的远程猎手',
               'feature': '敏捷与闪避/命中成长最高, 4 格远程物理攻击',
               'skills': ['snipe', 'volley', 'poison_blade', 'precision', 'agility', 'hunter_instinct',
                          'pierce_arrow', 'fire_arrow', 'keen_instinct', 'shatter_shot', 'steady_aim'],
               'next': ['marksman', 'assassin']},
    # ---------------- 二级转职 ----------------
    'berserker': {'name': '狂战士', 'color': 'bright_red', 'desc': '越战越勇的嗜血战士',
                  'feature': '血祭: 消耗生命百分比换取更强伤害 (浴血斩/血之契约)',
                  'special': ['blood_bath', 'blood_pact'],
                  'skills': ['frenzy', 'blood_cleave', 'executioner', 'berserk_vitality',
                             'savage_penetration', 'blood_bath', 'blood_pact'], 'next': ['wargod']},
    'paladin': {'name': '圣骑士', 'color': 'bright_yellow', 'desc': '攻守兼备的神圣壁垒 (盾战士)',
                'feature': '盾卫: 伤害与防御相关 (盾击/盾冲/壁垒), 坚固的团队之盾',
                'special': ['shield_bash', 'shield_charge', 'bulwark'],
                'skills': ['holy_light', 'shield_bash', 'divine_guard', 'retribution', 'holy_sunder',
                           'shield_charge', 'bulwark'], 'next': ['judicator']},
    'archmage': {'name': '大法师', 'color': 'bright_blue', 'desc': '掌控奥术的高阶法师 (奥术师)',
                 'feature': '奥术师: 可扩大技能栏上限, 并掌握照明术与净化术',
                 'special': ['arcane_expansion', 'light', 'purify'],
                 'skills': ['meteor', 'chain_lightning', 'arcane_mastery', 'meditation', 'spell_pierce',
                            'arcane_expansion', 'light', 'purify'], 'next': ['sage']},
    'elementalist': {'name': '元素使', 'color': 'bright_cyan', 'desc': '驾驭冰火雷电的元素大师',
                     'feature': '元素召唤: 元素体 / 元素化 (物免) / 元素合体',
                     'special': ['summon_elemental', 'elementalize', 'elemental_fusion'],
                     'skills': ['inferno', 'ice_armor', 'elemental_mastery', 'elemental_body',
                                'element_sunder', 'summon_elemental', 'elementalize',
                                'elemental_fusion'], 'next': ['element_lord']},
    'marksman': {'name': '神射手', 'color': 'bright_green', 'desc': '一箭封喉的远程杀手',
                 'feature': '弓手: 疾风 (概率闪避敌方远程技能), 高暴击穿透',
                 'special': ['gale'],
                 'skills': ['piercing_shot', 'aimed_shot', 'eagle_eye', 'rapid_fire', 'armor_piercer',
                            'gale'], 'next': ['arrow_god']},
    'assassin': {'name': '刺客', 'color': 'bright_magenta', 'desc': '致命的暗影行者',
                 'feature': '潜行: 隐身接近, 潜行中攻击大幅增伤并附加暴击/眩晕',
                 'special': ['stealth', 'shadow_ambush'],
                 'skills': ['shadow_strike', 'poison_cloud', 'lethality', 'shadow_step',
                            'shadow_pierce', 'stealth', 'shadow_ambush'], 'next': ['shadow_dancer']},
    # ---------------- 三级转职 (满层职业技能) ----------------
    'wargod': {'name': '战神', 'color': 'bright_red', 'desc': '战无不胜的战争化身',
               'feature': '三转自动获得满层职业技能【战神不灭】: 击杀充能 → 随机属性点, 充能完成可复活 (冷却长)',
               'grant': 'wargod_revive', 'special': ['blood_tide'],
               'skills': ['annihilate', 'battle_trance', 'undying', 'slayer', 'war_breaker',
                          'blood_tide'], 'next': []},
    'judicator': {'name': '神罚骑士', 'color': 'bright_yellow', 'desc': '代行神罚的圣殿守护者',
                  'feature': '三转自动获得满层职业技能【圣光重生】: 击杀充能 → 随机属性点, 充能完成可复活 (冷却长)',
                  'grant': 'judicator_revive', 'special': ['holy_retribution'],
                  'skills': ['judgment', 'sanctuary', 'aegis', 'zeal', 'divine_pierce',
                             'holy_retribution'], 'next': []},
    'sage': {'name': '大贤者', 'color': 'bright_blue', 'desc': '洞悉真理的奥术贤者',
             'feature': '三转自动获得满层职业技能【技能融合】: 融合职业技能 + 非职业技能, 上限更高',
             'grant': 'skill_fusion',
             'skills': ['apocalypse', 'void_bolt', 'omniscience', 'arcane_body', 'truth_pierce'],
             'next': []},
    'element_lord': {'name': '元素之主', 'color': 'bright_cyan', 'desc': '众元素的主宰',
                     'feature': '三转自动获得满层职业技能【技能融合】+ 元素军团 (同时召唤多个元素体)',
                     'grant': 'skill_fusion', 'special': ['elemental_army'],
                     'skills': ['cataclysm', 'absolute_zero', 'elemental_grace', 'storm_lord',
                                'element_dominion', 'elemental_army'], 'next': []},
    'arrow_god': {'name': '箭神', 'color': 'bright_green', 'desc': '百步穿杨的箭术之神',
                  'feature': '三转自动获得满层职业技能【猎杀】: 暴击/击杀充能 → 狂猎神力 '
                             '(命中/闪避/暴伤/护甲穿透/真伤/技能闪避, 上限随等级提升至 100)',
                  'grant': 'hunt',
                  'skills': ['rain_of_arrows', 'deadeye', 'god_eye', 'wind_walker', 'god_aim'],
                  'next': []},
    'shadow_dancer': {'name': '影舞者', 'color': 'bright_magenta', 'desc': '于暗影中起舞的死神',
                      'feature': '三转自动获得满层职业技能【猎杀】+ 暗影披风 (强化潜行)',
                      'grant': 'hunt', 'special': ['shadow_cloak'],
                      'skills': ['thousand_cuts', 'assassinate', 'phantom', 'night_lord',
                                 'death_mark', 'shadow_cloak'], 'next': []},
}


def _build_lineage():
    """由转职链路推导每个职业所属的基础系别 (warrior / mage / ranger)。"""
    lineage = {}

    def mark(cid, root):
        lineage[cid] = root
        for nxt in CLASSES[cid].get('next', ()):
            mark(nxt, root)

    for root in BASE_CLASSES:
        mark(root, root)
    return lineage


CLASS_LINEAGE = _build_lineage()


def class_tier(cid):
    """职业阶位: 1 基础职业 / 2 二阶职业 / 3 三转满阶职业。"""
    cls = CLASSES.get(cid)
    if cls is None:
        return 1
    if cid in BASE_CLASSES:
        return 1
    return 3 if cls.get('grant') else 2
