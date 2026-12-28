# -*- coding: utf-8 -*-
"""职业数据表。

tier 1 (5 级): 战士 / 法师 / 游侠
tier 2 (10 级): 每个基础职业二选一
tier 3 (15 级): 终极职业 (自动晋升)
"""

BASE_CLASSES = ['warrior', 'mage', 'ranger']

CLASSES = {
    'warrior': {'name': '战士', 'color': 'bright_red', 'desc': '近战与生存的专家',
                'skills': ['heavy_strike', 'whirlwind', 'battle_cry', 'toughness', 'bloodthirst',
                           'iron_wall', 'armor_break', 'true_cleave', 'unyielding'],
                'next': ['berserker', 'paladin']},
    'mage': {'name': '法师', 'color': 'bright_blue', 'desc': '毁灭性的法术输出',
             'skills': ['fireball', 'frost_nova', 'arcane_missiles', 'mana_surge', 'spell_power',
                        'mana_shield', 'thunder_strike', 'void_pierce', 'spell_insight'],
             'next': ['archmage', 'elementalist']},
    'ranger': {'name': '游侠', 'color': 'bright_green', 'desc': '敏捷的远程猎手',
               'skills': ['snipe', 'volley', 'poison_blade', 'precision', 'agility', 'hunter_instinct',
                          'pierce_arrow', 'fire_arrow', 'keen_instinct'],
               'next': ['marksman', 'assassin']},
    'berserker': {'name': '狂战士', 'color': 'bright_red', 'desc': '越战越勇的嗜血战士',
                  'skills': ['frenzy', 'blood_cleave', 'executioner', 'berserk_vitality'], 'next': ['wargod']},
    'paladin': {'name': '圣骑士', 'color': 'bright_yellow', 'desc': '攻守兼备的神圣壁垒',
                'skills': ['holy_light', 'shield_bash', 'divine_guard', 'retribution'], 'next': ['judicator']},
    'archmage': {'name': '大法师', 'color': 'bright_blue', 'desc': '掌控奥术的高阶法师',
                 'skills': ['meteor', 'chain_lightning', 'arcane_mastery', 'meditation'], 'next': ['sage']},
    'elementalist': {'name': '元素使', 'color': 'bright_cyan', 'desc': '驾驭冰火雷电的元素大师',
                     'skills': ['inferno', 'ice_armor', 'elemental_mastery', 'elemental_body'], 'next': ['element_lord']},
    'marksman': {'name': '神射手', 'color': 'bright_green', 'desc': '一箭封喉的远程杀手',
                 'skills': ['piercing_shot', 'aimed_shot', 'eagle_eye', 'rapid_fire'], 'next': ['arrow_god']},
    'assassin': {'name': '刺客', 'color': 'bright_magenta', 'desc': '致命的暗影行者',
                 'skills': ['shadow_strike', 'poison_cloud', 'lethality', 'shadow_step'], 'next': ['shadow_dancer']},
    'wargod': {'name': '战神', 'color': 'bright_red', 'desc': '战无不胜的战争化身',
               'skills': ['annihilate', 'battle_trance', 'undying', 'slayer'], 'next': []},
    'judicator': {'name': '神罚骑士', 'color': 'bright_yellow', 'desc': '代行神罚的圣殿守护者',
                  'skills': ['judgment', 'sanctuary', 'aegis', 'zeal'], 'next': []},
    'sage': {'name': '大贤者', 'color': 'bright_blue', 'desc': '洞悉真理的奥术贤者',
             'skills': ['apocalypse', 'void_bolt', 'omniscience', 'arcane_body'], 'next': []},
    'element_lord': {'name': '元素之主', 'color': 'bright_cyan', 'desc': '众元素的主宰',
                     'skills': ['cataclysm', 'absolute_zero', 'elemental_grace', 'storm_lord'], 'next': []},
    'arrow_god': {'name': '箭神', 'color': 'bright_green', 'desc': '百步穿杨的箭术之神',
                  'skills': ['rain_of_arrows', 'deadeye', 'god_eye', 'wind_walker'], 'next': []},
    'shadow_dancer': {'name': '影舞者', 'color': 'bright_magenta', 'desc': '于暗影中起舞的死神',
                      'skills': ['thousand_cuts', 'assassinate', 'phantom', 'night_lord'], 'next': []},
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
