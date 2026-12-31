# -*- coding: utf-8 -*-
"""Game: 游戏状态机与回合编排。

Game 只负责维护状态并把规则组合起来:
    - 关卡/视野: core.dungeon / core.fov
    - 战斗与数值: systems.combat
    - 装备: systems.equipment
    - 成长与转职/技能等级: systems.progression
    - 技能目标选择与缩放: systems.skills
    - 商店/铸造: systems.shop
    - 通关积分/排行榜: systems.leaderboard (由 app 在通关时调用)
    - 界面渲染: ui.render (通过 build_screen 委托)
"""

import copy
import dataclasses
import random
import unicodedata
from collections import deque

from .config import (FLOOR, FOV_RADIUS, HAZARD, HAZARD_DMG_PCT, HAZARD_TURNS, LOG_LINES, MAP_H, MAP_W,
                     MAX_DEPTH, OVERSTAY_HP_PCT, OVERSTAY_MP_PCT,
                     POTION_STACK, SKILL_CAT_LABELS, SKILL_CRIT_DAMAGE_FACTOR,
                     SKILL_OPTION_COUNT, SKILLS_PER_PROMOTION, STAIRS, STEALTH_BONUS_DMG_PCT, WALL,
                     exp_for_level, floor_move_limit, shop_refresh_limit)
from .core import dungeon, dungeon_run
from .core.dungeon import generate_level
from .core.entities import Item, Monster, Player
from .core.fov import compute_visible, has_los as _has_los
from .core.geometry import DIRS
from .data.attributes import ATTR_LABELS, PROMOTION_FOV_PCT
from .data.classes import CLASS_LINEAGE, CLASSES
from .data.dungeons import (DIVINE_BLOOM_GAIN, DIVINE_BLOOM_HEAL_PCT, DUNGEONS, DUNGEON_FLOORS,
                            FALLEN_FIELD, TITAN_ARTIFACT_CHANCE, boss_artifact_chance,
                            low_artifact_chance)
from .data.equipment import ARTIFACT_TIER
from .data.monsters import (AGGRO_BASE, AGGRO_DEPTH_STEP, AGGRO_MAX, GRADES, MELEE_SPRINT_STEPS,
                            MONSTER_DEATHRATTLES, MONSTER_SKILLS, RALLY_COOLDOWN, RANGED_KITE_CHANCE,
                            RANGED_KITE_COOLDOWN, RANGED_KITE_DIST, SUMMON_BOSS_COOLDOWN,
                            SUMMON_CAP_BOSS, SUMMON_CAP_LORD,
                            SUMMON_LORD_COOLDOWN, describe_monster_skill, display_color,
                            drop_rates, monster_skill_enhancements, monster_skill_level)
from .data.shop import BUFF_POTION_KEYS, CONSUMABLES, drop_consumable_id
from .data.skills import (DMG_LABELS, ELEMENT_LABELS, SKILLS, build_fused_skill, ensure_fused_skill,
                          is_fused_skill)
from .systems import (capstone, combat, equipment as equip_sys, progression, skills as skill_sys,
                      shop as shop_sys)

OVERLAY_CLASS = 'class'
QUIT_KEY = '\x11'          # Ctrl+Q (终端中 q 用于关闭面板, 退出游戏需要 Ctrl+Q)
OVERLAY_SKILL = 'skill'
OVERLAY_SHOP = 'shop'
OVERLAY_FORGE = 'forge'
OVERLAY_CHARACTER = 'character'
OVERLAY_BESTIARY = 'bestiary'
OVERLAY_COMPARE = 'compare'
OVERLAY_BAG = 'bag'
OVERLAY_SELL = 'sell'
OVERLAY_REPLACE = 'replace'
OVERLAY_FUSION = 'fusion'   # 法师满层职业技能「技能融合」: 选 1 职业技能 + 1 非职业技能
OVERLAY_PORTAL = 'portal'   # 副本传送门: 询问是否进入副本
OVERLAY_SACRIFICE = 'sacrifice'   # 神化-献祭: 消耗神器换取永久奖励
OVERLAY_DUNGEON_INFO = 'dungeon_info'   # 进入副本时显示副本内部敌人信息
# 远程普通攻击 (游侠 / 法师): ~ 或 `; 中文输入法下按 ~ 键会输入间隔号「·」, 全角「～」「｀」由 NFKC 归一化
RANGED_KEYS = ('~', '`', '·')


def _digit_slot(k):
    """数字键 -> 0 基下标: '1'..'9' -> 0..8, '0' -> 9 (第 10 项); 非数字返回 None。"""
    if len(k) == 1 and k.isdigit():
        return 9 if k == '0' else int(k) - 1
    return None


class Game:
    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.player = Player()
        self.messages = deque(maxlen=LOG_LINES)
        self.status = 'running'
        self.depth = 0
        self.grid = []
        self.explored = set()
        self.visible = set()
        self.monsters = []
        self.items = []
        self.merchant = None
        self.merchant_seen = False   # 商人一旦进入视野就常亮显示
        self.shop = None
        self.overlay = None
        self.overlay_queue = deque()
        self.floor_turns = 0          # 本层已进行的行动回合数 (超过上限会流失生命与法力)
        self.floor_limit = floor_move_limit(1)
        self.cleared_announced = False
        self.hazards = {}             # {(x, y): 剩余回合}: 环境地形 (酸液) 会随时间挥发
        self.death_cause = ''         # 死亡时的死因 (击杀者/伤害来源)
        self.dungeon = None           # 副本状态: None 或 {'id','layer','return','cleared'}
        self._fresh_cooldowns = set()  # 本次行动刚施放的技能 (本回合不减少冷却)
        self.new_level(1)

    # ---------- 关卡与视野 ----------

    def new_level(self, depth):
        self.depth = depth
        self.dungeon = None
        level = generate_level(self.rng, depth, owned_names=equip_sys.owned_names(self.player))
        if depth in DUNGEON_FLOORS:
            self._spawn_gatekeeper(level)
        self.grid = level.grid
        self.monsters = level.monsters
        self.items = level.items
        self.merchant = level.merchant
        self.merchant_seen = False
        self.shop = None  # 每层的商店库存独立, 进入该层后首次开店时生成
        self.explored = set()
        self.visible = set()
        self.floor_turns = 0
        self.floor_limit = floor_move_limit(depth)
        self.cleared_announced = False
        self.hazards = {}

        p = self.player
        p.x, p.y = level.start
        p.revive_used = 0      # 每层重置套装复活次数
        p.debuffs = []
        self.messages.clear()
        self.add_msg(f'你来到了地牢第 {depth} 层, 这层有地牢商人 (&)。', 'cyan')
        self.add_msg(f'本层行动上限 {self.floor_limit} 回合, 超时将流失生命与法力。', 'gray')
        if level.gatekeeper is not None:
            gk = level.gatekeeper
            self.add_msg(f'本层有副本守门人【{gk.name}】, 击败后掉落通往【'
                         f'{DUNGEONS[DUNGEON_FLOORS[depth]]["name"]}】的传送门!', 'bright_cyan')
        if level.is_final:
            self.add_msg('空气中弥漫着邪恶的气息, 魔王就在这一层!', 'bright_red')
        elif level.mid_boss is not None:
            self.add_msg(f'本层有道中 boss【{level.mid_boss.name}】, 小心!', 'bright_red')
        else:
            self.add_msg('找到楼梯 (>) 继续深入。', 'gray')
        if level.hidden_boss is not None:
            self.add_msg('你感到本层隐藏着危险的气息……', 'bright_magenta')
        self.update_fov()

    def _spawn_gatekeeper(self, level):
        """在副本入口层 (10/15/20/25) 放置副本守门人 (不在出生房间)。"""
        from .core.dungeon import _room_free_tile
        blocked = {(m.x, m.y) for m in level.monsters}
        blocked.update({level.start, level.stairs, level.merchant})
        cands = list(level.rooms[1:]) or list(level.rooms)
        for room in self.rng.sample(cands, len(cands)):
            x, y = _room_free_tile(room, blocked)
            if (x, y) in blocked:
                continue
            m = dungeon_run.make_gatekeeper(self.rng, self.depth, x, y)
            if m is not None:
                level.monsters.append(m)
                level.gatekeeper = m
            return

    # ---------- 副本 (传送门 / 两层副本 / 返回主地图) ----------

    def _open_portal(self, dungeon_id):
        """踩上副本传送门: 询问是否进入副本。"""
        if dungeon_id not in DUNGEONS or self.dungeon is not None:
            return
        self.overlay = {'type': OVERLAY_PORTAL, 'dungeon': dungeon_id, 'note': ''}

    def _enter_dungeon(self, dungeon_id):
        """进入副本第 1 层 (先快照当前层, 通关或离开后还原)。"""
        if dungeon_id not in DUNGEONS or self.dungeon is not None:
            return
        info = DUNGEONS[dungeon_id]
        snap = self._snapshot_floor()
        self.dungeon = {'id': dungeon_id, 'layer': 1, 'return': snap, 'cleared': False}
        self._load_dungeon_layer(1)
        self.add_msg(f'你踏入了传送门, 进入副本【{info["name"]}】第 1 层!', 'bright_magenta')
        self.add_msg(info['desc'], 'cyan')

    def _load_dungeon_layer(self, layer):
        d = self.dungeon
        d['layer'] = layer
        level = dungeon_run.generate_dungeon_level(self.rng, d['id'], layer, self.depth)
        self.grid = level.grid
        self.monsters = level.monsters
        self.items = level.items
        self.merchant = None
        self.merchant_seen = False
        self.shop = None
        self.explored = set()
        self.visible = set()
        self.floor_turns = 0
        self.floor_limit = floor_move_limit(self.depth) * dungeon_run.DUNGEON_MOVE_MULT
        self.cleared_announced = False
        self.hazards = {}
        p = self.player
        p.x, p.y = level.start
        p.revive_used = 0
        p.debuffs = []
        info = DUNGEONS[d['id']]
        self.add_msg(f'【{info["name"]}】第 {layer}/2 层: {level.dungeon_info} (无商店)', 'bright_magenta')
        if layer == 1:
            self.add_msg('找到楼梯 (>) 进入副本第 2 层。', 'gray')
        else:
            self.add_msg('第 2 层的楼梯 (> 或 Enter) 是出口, 可随时提前离开; 击败全部首领即通关副本。', 'gray')
        self.update_fov()
        # 进入副本 (或进入下一层) 时先弹出副本内部敌人信息面板
        self.overlay = {'type': OVERLAY_DUNGEON_INFO, 'page': 0, 'note': ''}

    def _dungeon_stairs(self):
        """副本中的楼梯: 第 1 层通往第 2 层, 第 2 层离开副本。"""
        if self.dungeon['layer'] == 1:
            self._load_dungeon_layer(2)
        else:
            self._exit_dungeon()

    def _exit_dungeon(self):
        """离开副本: 还原进入前的楼层; 副本通关后传送门消失。"""
        d = self.dungeon
        info = DUNGEONS[d['id']]
        cleared = d.get('cleared', False)
        snap = d['return']
        self.dungeon = None
        self._restore_floor(snap)
        if cleared:
            self.items = [it for it in self.items
                          if not (it.kind == 'portal'
                                  and (it.payload or {}).get('dungeon') == d['id'])]
            self.add_msg(f'你离开了【{info["name"]}】, 副本通关! 传送门消失了。', 'bright_magenta')
        else:
            self.add_msg(f'你提前离开了【{info["name"]}】, 传送门仍在 (走上去可再次进入)。', 'cyan')
        self.update_fov()

    def _snapshot_floor(self):
        """把当前楼层 (地图/怪物/物品/商店/行动计数) 保存为可存档的纯数据快照。"""
        return {
            'depth': self.depth,
            'grid': [''.join(row) for row in self.grid],
            'explored': [[x, y] for x, y in sorted(self.explored)],
            'merchant': list(self.merchant) if self.merchant else None,
            'merchant_seen': self.merchant_seen,
            'shop': copy.deepcopy(self.shop) if self.shop is not None else None,
            'floor_turns': self.floor_turns,
            'floor_limit': self.floor_limit,
            'cleared_announced': self.cleared_announced,
            'hazards': [[x, y, t] for (x, y), t in sorted(self.hazards.items())],
            'monsters': [dataclasses.asdict(m) for m in self.monsters],
            'items': [{'x': it.x, 'y': it.y, 'kind': it.kind, 'value': it.value,
                       'payload': it.payload} for it in self.items],
            'player_pos': [self.player.x, self.player.y],
        }

    def _restore_floor(self, snap):
        """从快照恢复楼层状态 (离开副本时使用)。"""
        self.depth = snap.get('depth', self.depth)
        self.grid = [list(row) for row in snap.get('grid', [])]
        self.explored = {(x, y) for x, y in snap.get('explored', [])}
        self.merchant = tuple(snap['merchant']) if snap.get('merchant') else None
        self.merchant_seen = snap.get('merchant_seen', False)
        self.shop = snap.get('shop')
        self.floor_turns = snap.get('floor_turns', 0)
        self.floor_limit = snap.get('floor_limit', floor_move_limit(self.depth))
        self.cleared_announced = snap.get('cleared_announced', False)
        self.hazards = {(int(x), int(y)): int(t) for x, y, t in snap.get('hazards', [])}
        self.monsters = [Monster(**d) for d in snap.get('monsters', [])]
        self.items = [Item(int(it['x']), int(it['y']), it['kind'], int(it.get('value', 0)),
                           payload=it.get('payload')) for it in snap.get('items', [])]
        pos = snap.get('player_pos')
        if pos:
            self.player.x, self.player.y = int(pos[0]), int(pos[1])
        self.visible = set()
        self.overlay = None
        self.overlay_queue.clear()

    def monster_revealed(self, m):
        """隐身怪物 (副本刺客/影舞者等) 只有在玩家普通攻击范围内才会显身。"""
        if not m.stealth:
            return True
        p = self.player
        return max(abs(m.x - p.x), abs(m.y - p.y)) <= max(1, p.attack_range)

    def _revealed_monsters(self):
        return [m for m in self.monsters if self.monster_revealed(m)]

    def has_los(self, x0, y0, x1, y1):
        return _has_los(self.grid, x0, y0, x1, y1)

    def update_fov(self):
        p = self.player
        radius = FOV_RADIUS + int(round(FOV_RADIUS * p.mod('fov_pct') / 100))
        self.visible = compute_visible(self.grid, p.x, p.y, radius)
        self.explored |= self.visible
        if self.merchant and self.merchant in self.visible:
            self.merchant_seen = True
        for m in self.monsters:
            if (m.x, m.y) in self.visible and self.monster_revealed(m):
                self._record_bestiary(m)

    def _record_bestiary(self, m):
        """记录交手过的怪物信息 (图鉴按种族归类, 保留更强快照)。"""
        key = m.base_name or m.name
        skills = []
        seen = set()
        lvl = m.skill_level or monster_skill_level(self.depth)
        # 主动技能 (Boss 机制在 abilities 中) + 专属/种族技能, 说明按怪物技能等级换算
        for ab in list(m.abilities) + [{'id': m.species_skill}, {'id': m.race_skill}]:
            sid = ab.get('id')
            sk = MONSTER_SKILLS.get(sid)
            if not sk or sid in seen:
                continue
            seen.add(sid)
            skills.append({'name': sk['name'], 'type': '主动' if sk['type'] == 'active' else '被动',
                           'desc': describe_monster_skill(sid, lvl)})
        drop = SKILLS[m.drop_skill]['name'] if m.drop_skill else ''
        traits = []
        if lvl:
            enh_mods, enh_notes = monster_skill_enhancements(lvl)
            text = f'怪物技能等级 Lv.{lvl} (随层数成长, 每 10 级额外增强)'
            if enh_notes:
                text += ' 已获得: ' + '; '.join(enh_notes)
            traits.append({'name': '技能等级', 'type': '特性', 'desc': text})
        if m.attack_range > 1:
            traits.append({'name': '攻击距离', 'type': '特性',
                           'desc': f'可以从 {m.attack_range} 格内发动攻击'})
        if m.revives:
            traits.append({'name': '多条命', 'type': '特性',
                           'desc': f'被击败后复活 {m.revives} 次 (回复 40% 生命)'})
        if m.deathrattle:
            dr = MONSTER_DEATHRATTLES.get(m.deathrattle, {})
            traits.append({'name': f'亡语·{dr.get("name", m.deathrattle)}', 'type': '特性',
                           'desc': dr.get('desc', '死亡时触发效果')})
        # 抗性类特性 (针对不同职业的物理/法术/真实伤害)
        for value, name, desc in (
                (m.phys_res, '物理抗性', '受到的物理伤害 -{}%'),
                (m.magic_res, '魔法抗性', '受到的法术伤害 -{}%'),
                (m.elem_res, '元素抗性', '火/冰/雷元素伤害额外 -{}%'),
                (m.crit_res, '暴击减免', '受到的暴击伤害 -{}%'),
                (m.heal_res, '重伤', '被攻击时目标的吸血/回复 -{}%'),
                (m.ranged_dodge, '远程闪避', '对 2 格以外的远程攻击额外闪避 {}%'),
                (m.phys_refract, '物理折射', '攻击距离每多 1 格, 物理伤害 -{}%'),
                (m.magic_refract, '魔法折射', '施法距离每多 1 格, 法术伤害 -{}%'),
                (m.magic_reflect, '魔法反射', '{}% 概率反射 30% 的法术伤害给施法者'),
                (m.skill_res, '技能伤害减免', '受到的技能伤害额外 -{}%'),
                (m.regen, '再生', '每回合回复 {}% 最大生命')):
            if value:
                traits.append({'name': name, 'type': '特性', 'desc': desc.format(value)})
        if m.all_res:
            traits.append({'name': '全抗性', 'type': '特性',
                           'desc': f'受到的所有伤害 -{m.all_res}%, 负面判定几率 -{m.all_res} 百分点'})
        if m.divine_amp:
            traits.append({'name': '神力增幅', 'type': '特性',
                           'desc': f'伤害 +{m.divine_amp}%, 判定几率 +{m.divine_amp} 百分点, '
                                   f'增益效果与持续 +{m.divine_amp}%'})
        if m.execute_chance:
            traits.append({'name': '致死判定', 'type': '特性',
                           'desc': f'每次造成伤害有 {m.execute_chance}% 概率直接致死 (被玩家全抗性降低)'})
        if m.stealth:
            traits.append({'name': '隐身', 'type': '特性', 'desc': '隐身: 只有在玩家攻击范围内才会显身'})
        if m.patrol_radius > 0:
            traits.append({'name': '区域内游荡', 'type': '特性',
                           'desc': f'在区域内随机游荡 (半径 {m.patrol_radius}), 警戒范围 = 视野范围'})
        if m.divine_bloom:
            traits.append({'name': '神性绽放', 'type': '特性',
                           'desc': f'同层首领陨落 ×{m.divine_bloom}: 永久全抗性/神力增幅已叠加'})
        skills = traits + skills
        kind_label = {'midboss': '道中boss', 'hidden_boss': '隐藏boss', 'final_boss': '最终boss',
                      'gatekeeper': '副本守门人', 'dungeon_boss': '副本boss',
                      'titan': '泰坦', 'legend': '传奇英雄'}.get(m.kind, '')
        entry = {
            'name': key, 'sym': m.sym, 'color': display_color(m.grade, m.kind, m.color),
            'grade': GRADES.get(m.grade, {}).get('label', '普通'),
            'kind': kind_label,
            'hp': m.max_hp, 'atk': m.atk, 'df': m.df, 'xp': m.xp,
            'skills': skills, 'drop': drop, 'desc': m.desc,
        }
        old = self.player.bestiary.get(key)
        if old is None or entry['hp'] > old['hp'] or (entry['kind'] and not old['kind']):
            self.player.bestiary[key] = entry

    # ---------- 回合逻辑 ----------

    def add_msg(self, text, color='white'):
        self.messages.append((text, color))

    # ---------- 玩家减益 / 永久吸取 / 死亡与复活 ----------

    def _apply_debuff(self, key, value, turns):
        """给玩家施加临时减益 (在 Player.mod 中从属性修正里扣除)。"""
        p = self.player
        for d in p.debuffs:
            if d['key'] == key:
                d['value'] = max(d['value'], value)
                d['turns'] = max(d['turns'], turns + 1)
                return
        p.debuffs.append({'key': key, 'value': value, 'turns': turns + 1})

    def _incoming_damage(self, dmg):
        """玩家受到的伤害: 全抗性 (神器装备, 每件 10 点) 先按百分比降低 (至少 1 点)。"""
        res = self.player.all_res()
        if res > 0 and dmg > 0:
            dmg = max(1, int(dmg * (100 - min(90, res)) / 100))
        return dmg

    def _neg_chance(self, chance):
        """负面判定几率 (施加在玩家身上的即死/眩晕等): 全抗性每点降低 1 个百分点。"""
        return max(0, chance - self.player.all_res())

    def _player_chance(self, chance, m=None):
        """玩家对敌方发起的几率判定: 神力增幅 +百分点, 目标全抗性 -百分点。"""
        chance = chance + self.player.divine_amp()
        if m is not None:
            chance -= m.all_res
        return max(0, chance)

    def _player_damage_amp(self, dmg):
        """玩家造成的伤害最后结算: 神力增幅 +X% (每件神器 10 点 → +10%)。"""
        amp = self.player.divine_amp()
        if amp > 0 and dmg > 0:
            dmg = max(1, int(dmg * (100 + amp) / 100))
        return dmg

    _DRAIN_FLOORS = {'strength': 2, 'dexterity': 2, 'intellect': 2}

    def _drain_stat(self, stat, pct):
        """永久降低玩家某项基础属性 (力量/敏捷/智力); 返回实际降低的数值。"""
        p = self.player
        cur = getattr(p, stat)
        loss = max(1, int(cur * pct / 100))
        new = max(self._DRAIN_FLOORS.get(stat, 1), cur - loss)
        loss = cur - new
        if loss <= 0:
            return 0
        setattr(p, stat, new)
        self._check_equipment_requirements()
        p.hp = min(p.hp, p.max_hp)
        p.mp = min(p.mp, p.max_mp)
        return loss

    def _check_equipment_requirements(self):
        """属性下降到装备需求以下时, 自动卸下该装备 (放进背包/折算金币)。"""
        p = self.player
        for slot, item in list(p.equipment.items()):
            fail = equip_sys.requirement_failure(p, item)
            if fail is None:
                continue
            del p.equipment[slot]
            equip_sys._add_mods(p, item['mods'], -1)
            equip_sys.refresh_set_bonus(p)
            if p.bag_add_item(item):
                self.add_msg(f'{equip_sys.full_name(item)} 因{fail} 已自动卸下并放入背包。', 'yellow')
            else:
                refund = equip_sys.sell_value(item)
                p.gold += refund
                self.add_msg(f'{equip_sys.full_name(item)} 因{fail} 已自动卸下并卖出 ({refund} 金币)。',
                             'yellow')

    def _handle_player_death(self, source, text=None):
        """玩家生命 <= 0: 先尝试满层职业技能 (复活) 与套装复活, 否则死亡; 返回是否真的死亡。"""
        p = self.player
        if p.hp > 0:
            return False
        if capstone.try_revive(self):
            return False
        if p.mod('revive_once') > p.revive_used:
            p.revive_used += 1
            p.hp = max(1, int(p.max_hp * 0.3))
            self.add_msg(f'暗影不灭! 你从死亡边缘归来, 回复 {p.hp} 点生命!', 'bright_magenta')
            return False
        p.hp = 0
        self.status = 'dead'
        self.death_cause = source or '未知'
        self.add_msg(text or f'你被 {source} 击败了…… (死因: {self.death_cause})', 'bright_red')
        return True

    def _spawn_minions(self, m, count, templates=None):
        """在怪物周围召唤援军, 返回实际召唤数量。"""
        spawned = 0
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (1, -1), (-1, 1), (1, 1)):
            if spawned >= count:
                break
            nx, ny = m.x + dx, m.y + dy
            if not (0 <= nx < MAP_W and 0 <= ny < MAP_H) or self._is_blocked(nx, ny):
                continue
            if self.grid[ny][nx] == HAZARD:
                continue
            if templates:
                tpl_name = templates[spawned % len(templates)]
            elif m.base_name in dungeon.TEMPLATE_BY_NAME:
                tpl_name = m.base_name
            else:
                tpl_name = dungeon.pick_template(self.rng, self.depth)[0]
            minion = dungeon.spawn_summon(self.rng, tpl_name, self.depth, nx, ny)
            minion.aggro = True
            self.monsters.append(minion)
            spawned += 1
        return spawned

    def _trigger_deathrattle(self, m):
        """亡语: 怪物死亡时触发 (自爆 / 酸液 / 诅咒 / 召唤)。"""
        dr = m.deathrattle
        if not dr:
            return
        m.deathrattle = ''
        p = self.player
        info = MONSTER_DEATHRATTLES.get(dr, {})
        name = info.get('name', dr)
        if dr == 'bone_burst':
            dist = max(abs(m.x - p.x), abs(m.y - p.y))
            if dist <= 2:
                raw = max(1, int(m.atk * 1.2) - p.df)
                dmg = max(1, int(raw * (100 - min(75, p.mod('dmg_reduce'))) / 100))
                dmg = self._incoming_damage(dmg)
                if p.mod('mana_shield') > 0 and p.mp > 0:
                    absorb = min(dmg * p.mod('mana_shield') // 100, p.mp // 2)
                    if absorb > 0:
                        p.mp -= absorb * 2
                        dmg -= absorb
                p.hp -= dmg
                self.add_msg(f'{m.name} 的【{name}】炸开, 你受到 {dmg} 点伤害!', 'red')
                self._handle_player_death(name)
        elif dr == 'acid':
            tiles = 0
            for dx in range(-2, 3):
                for dy in range(-2, 3):
                    nx, ny = m.x + dx, m.y + dy
                    if not (0 <= nx < MAP_W and 0 <= ny < MAP_H):
                        continue
                    if (nx, ny) == (p.x, p.y) or self.grid[ny][nx] != FLOOR:
                        continue
                    if self.merchant and (nx, ny) == self.merchant:
                        continue
                    self.grid[ny][nx] = HAZARD
                    self.hazards[(nx, ny)] = HAZARD_TURNS
                    tiles += 1
            if tiles:
                self.add_msg(f'{m.name} 的【{name}】腐蚀了地面: {tiles} 格变成酸液 '
                             f'(持续 {HAZARD_TURNS} 回合)!', 'yellow')
        elif dr == 'weaken':
            self._apply_debuff('atk_pct', 20, 3)
            self._apply_debuff('df_pct', 20, 3)
            self.add_msg(f'{m.name} 的【{name}】诅咒了你: 攻击/防御 -20% (3 回合)!', 'red')
        elif dr == 'spawn':
            spawned = self._spawn_minions(m, 1)
            if spawned:
                self.add_msg(f'{m.name} 的【{name}】召唤了 {spawned} 个援军!', 'red')

    def step(self, key):
        """处理一次按键输入, 返回当前游戏状态。"""
        if self.status != 'running' or not key:
            return self.status
        # 退出游戏需要 Ctrl+Q (避免误触 q 直接退出); Ctrl+C 也视为退出
        if key in (QUIT_KEY, '\x03'):
            self.status = 'quit'
            return self.status
        if len(key) == 1:
            key = unicodedata.normalize('NFKC', key)   # 中文/全角输入 (～ ｀ １ ｑ ＞ 等) 归一化为半角
        if self.overlay is not None:
            self._handle_overlay(key)
            return self.status
        k = key if len(key) > 1 else key.lower()
        if k == 'q':
            self.add_msg('按 Ctrl+Q 退出游戏 (q 只用于关闭面板/返回)。', 'gray')
            return self.status
        p = self.player
        if k == 'c':
            self.overlay = {'type': OVERLAY_CHARACTER, 'page': 0}
            return self.status
        if k == 'b':
            self.overlay = {'type': OVERLAY_BESTIARY, 'page': 0}
            return self.status
        if k == 'i':
            self.overlay = {'type': OVERLAY_BAG, 'page': 0, 'note': ''}
            return self.status
        if k == 'k':
            self._open_fusion()
            return self.status
        if k == 'p':
            self._drink_potion(heal=True)
            return self.status
        if k == 'm':
            self._drink_potion(heal=False)
            return self.status
        if k in BUFF_POTION_KEYS.values():
            self._drink_buff_potion(k)
            return self.status
        if k in ('>', '\r', '\n'):
            if self.grid[p.y][p.x] == STAIRS:
                if self.dungeon is not None:
                    self._dungeon_stairs()
                else:
                    self.new_level(self.depth + 1)
            else:
                self.add_msg('这里没有楼梯。', 'gray')
            return self.status
        slot = _digit_slot(k)
        if slot is not None:
            actives = p.active_skills()
            if 0 <= slot < len(actives) and actives[slot]:
                self._cast_skill(actives[slot])
            else:
                self.add_msg('没有对应的主动技能。', 'gray')
            return self.status
        if k in RANGED_KEYS:
            self._player_ranged_attack()
            return self.status
        if k in DIRS:
            dx, dy = DIRS[k]
            self._player_act(dx, dy)
        return self.status

    def _drink_potion(self, heal=True):
        p = self.player
        if heal:
            if p.hp >= p.max_hp:
                self.add_msg('你的生命值已满, 不需要喝药水。', 'gray')
                return
            if p.potions <= 0:
                self.add_msg('你没有治疗药水了!', 'gray')
                return
            p.potions -= 1
            healed = min(max(12, int(p.max_hp * 0.5)), p.max_hp - p.hp)
            p.hp += healed
            self.add_msg(f'你喝下治疗药水, 恢复了 {healed} 点生命。', 'bright_green')
        else:
            if p.mp >= p.max_mp:
                self.add_msg('你的法力已满, 不需要喝药水。', 'gray')
                return
            if p.mana_potions <= 0:
                self.add_msg('你没有法力药水了!', 'gray')
                return
            p.mana_potions -= 1
            restored = min(max(8, int(p.max_mp * 0.6)), p.max_mp - p.mp)
            p.mp += restored
            self.add_msg(f'你喝下法力药水, 恢复了 {restored} 点法力。', 'bright_blue')
        self._end_player_turn()

    def _drink_buff_potion(self, key):
        """喝下增益药剂 (闪避 g / 暴击 f / 狂暴 t / 铁壁 v): 获得持续多回合的状态。"""
        p = self.player
        cid = next((c for c, k in BUFF_POTION_KEYS.items() if k == key), None)
        if cid is None:
            return
        info = CONSUMABLES[cid]
        if p.bag_count(cid) <= 0:
            self.add_msg(f'你没有{info["name"]}了 (可在商店购买或怪物掉落获得)。', 'gray')
            return
        p.bag_set(cid, p.bag_count(cid) - 1)
        for bkey, bval in info['mods'].items():
            self._apply_buff(bkey, bval, info['turns'])
        self.add_msg(f'你喝下{info["name"]}: {info["desc"]}! (剩余 {p.bag_count(cid)}/{POTION_STACK})',
                     'bright_yellow')
        self._end_player_turn()

    def _player_act(self, dx, dy):
        p = self.player
        nx, ny = p.x + dx, p.y + dy
        if not (0 <= nx < MAP_W and 0 <= ny < MAP_H):
            return
        if self.merchant and (nx, ny) == self.merchant:
            self._open_shop()
            return
        target = next((m for m in self.monsters if (m.x, m.y) == (nx, ny)), None)
        if target is not None:
            self._player_attack(target)
        elif self.grid[ny][nx] != WALL:
            p.x, p.y = nx, ny
            if self._step_on_hazard():
                return
            self._pick_up()
            self.update_fov()
        else:
            return
        self._end_player_turn()

    def _step_on_hazard(self):
        """踩到酸液等危险地面: 受到伤害并消耗该格。返回玩家是否已死亡。"""
        p = self.player
        if self.grid[p.y][p.x] != HAZARD:
            return False
        dmg = self._incoming_damage(max(2, int(p.max_hp * HAZARD_DMG_PCT / 100)))
        p.hp -= dmg
        self.grid[p.y][p.x] = FLOOR
        self.hazards.pop((p.x, p.y), None)
        self.add_msg(f'你踩到酸液, 受到 {dmg} 点伤害!', 'yellow')
        return self._handle_player_death('酸液')

    # ---------- 玩家攻击与击杀 ----------

    def _player_ranged_attack(self):
        """远程普通攻击 (~ 键): 游侠 4 格 / 法师 3 格, 战士只能近战。"""
        p = self.player
        rng_max = p.attack_range
        if rng_max <= 1:
            self.add_msg('你的职业只能近身攻击 (走向怪物即可攻击)。', 'gray')
            return
        m = self._nearest_visible(rng_max)
        if m is None:
            self.add_msg(f'{rng_max} 格内没有可以攻击的敌人。', 'gray')
            return
        self._player_attack(m, ranged=True)
        self._end_player_turn()

    def _player_attack(self, m, ranged=False):
        p = self.player
        self._record_bestiary(m)
        dmg_type = p.basic_dmg_type if ranged else 'physical'
        total, crit, healed, dodged = self._strike_monster(m, mult=1.0, dmg_type=dmg_type, ranged=ranged)
        label = DMG_LABELS.get(dmg_type, dmg_type)
        if dodged and total == 0:
            self.add_msg(f'{m.name} 闪避了你的{label}攻击!', 'gray')
        else:
            mark = '暴击! ' if crit else ''
            self.add_msg(f'{mark}你对 {m.name} 造成 {total} 点{label}伤害。',
                         'bright_yellow' if crit else 'bright_white')
        if healed > 0:
            self.add_msg(f'你吸取了 {healed} 点生命。', 'bright_green')
        if m.hp <= 0:
            self._on_monster_killed(m)

    def _strike_monster(self, m, mult=1.0, bonus=0, dmg_type='physical', elemental=False,
                        hits=1, drain=0, def_scale=0, skill=False, ranged=False,
                        stealth_extra_mult=1.0):
        """对单个怪物进行一次或多次攻击结算。

        dmg_type: physical 物理 / magic 法术 / true 真实 (无视防御与抗性)。
        skill=True 表示由技能造成: 技能默认不能暴击, 只有 skill_crit / spell_crit 才生效;
        普通攻击使用属性暴击率 (crit_chance)。
        ranged=True 表示远程攻击 (会额外受到目标的 ranged_dodge 影响)。
        返回 (总伤害, 是否暴击, 吸血回复量, 是否出现闪避)。
        """
        p = self.player
        total = 0
        crit = False
        dodged = False
        distance = max(abs(m.x - p.x), abs(m.y - p.y))
        attack_value = p.magic if dmg_type == 'magic' else p.atk
        base_bonus = bonus + p.df * def_scale
        # 潜行: 潜行中首次攻击大幅增伤并提高暴击, 攻击后暴露
        stealthed = p.mod('stealth') > 0
        stealth_mult = 1.0
        if stealthed:
            stealth_mult = 1 + (STEALTH_BONUS_DMG_PCT + p.mod('stealth_dmg')) / 100
        # 猎杀: 主动使用后下一击被神力增幅
        empower_pct = capstone.hunt_empower_bonus(p)
        if empower_pct:
            self.add_msg(f'狂猎神力爆发! 这一击伤害 +{empower_pct}%!', 'bright_magenta')

        def one_hit(mult_):
            nonlocal total, crit, dodged
            if m.hp <= 0:
                return
            # 命中抵消闪避: 有效闪避 = 怪物闪避 (含远程闪避) - 玩家命中
            dodge_chance = m.eff('dodge') + (m.eff('ranged_dodge') if ranged and distance > 1 else 0)
            dodge_chance = max(0, dodge_chance - p.hit_chance)
            if dodge_chance > 0 and self.rng.randint(1, 100) <= min(75, dodge_chance):
                dodged = True
                return
            if skill:
                crit_chance = p.mod('skill_crit') + (p.mod('spell_crit') if dmg_type == 'magic' else 0)
            else:
                crit_chance = p.crit_chance + (p.mod('spell_crit') if dmg_type == 'magic' else 0)
            if stealthed:
                crit_chance += 20
            if empower_pct:
                crit_chance += 15
            # 抗性 / 穿透 / 折射 / 折射抵抗
            if dmg_type == 'physical':
                resist = max(0, m.eff('phys_res') - p.mod('phys_pen'))
                refract = m.eff('phys_refract')
            elif dmg_type == 'magic':
                resist = max(0, m.eff('magic_res') - p.mod('magic_pen'))
                refract = m.eff('magic_refract')
            else:
                resist = 0
                refract = 0
            if refract:
                refract = refract * (100 - p.mod('refract_resist')) / 100
            elem_res = max(0, m.eff('elem_res') - p.mod('elem_pen')) if elemental else 0
            # 技能暴击伤害加成 = 普通攻击暴击加成的一半
            crit_bonus = p.mod('crit_mult') * (SKILL_CRIT_DAMAGE_FACTOR if skill else 1.0)
            eff_mult = mult_ * stealth_mult * (stealth_extra_mult if stealthed else 1.0)
            if empower_pct:
                eff_mult *= 1 + empower_pct / 100
            if dmg_type == 'true' and p.mod('true_dmg_pct'):
                eff_mult *= 1 + p.mod('true_dmg_pct') / 100
            dmg, is_crit = combat.roll_hit(
                attack_value, m.df, self.rng, mult=eff_mult, bonus=base_bonus, dmg_type=dmg_type,
                resist=resist, elem_res=elem_res, elemental=elemental,
                refract=refract, distance=distance,
                execute=p.mod('execute'), target_low=m.hp * 100 <= m.max_hp * 30,
                crit=crit_chance, crit_mult=crit_bonus, crit_res=m.eff('crit_res'),
                armor_pen=p.mod('armor_pen'))
            if m.all_res > 0:
                # 目标全抗性: 受到的所有伤害初始降低
                dmg = max(1, int(dmg * (100 - min(90, m.all_res)) / 100))
            if m.dmg_reduce > 0:
                dmg = max(1, int(dmg * (100 - min(75, m.dmg_reduce)) / 100))
            if skill and m.skill_res > 0:
                dmg = max(1, int(dmg * (100 - min(90, m.skill_res)) / 100))
            dmg = self._player_damage_amp(dmg)          # 神力增幅: 最后结算 +X%
            crit = crit or is_crit
            m.hp -= dmg
            total += dmg

        for _ in range(hits):
            one_hit(mult)
        if stealthed:
            self._break_stealth()
        if m.stealth and total > 0:
            m.stealth = False
            self.add_msg(f'{m.name} 现出了身影!', 'bright_cyan')
        if crit and total > 0:
            capstone.on_crit(self)
        combo = self._player_chance(p.mod('combo_chance'), m)
        if total > 0 and combo > 0 and m.hp > 0 and self.rng.randint(1, 100) <= combo:
            self.add_msg(f'疾风连击! 你追加了一次攻击!', 'bright_green')
            one_hit(mult * 0.5)
        burn = self._player_chance(p.mod('burn_chance'), m)
        if total > 0 and burn > 0 and m.hp > 0 and self.rng.randint(1, 100) <= burn:
            turns, dmg = 3, max(1, int(p.atk * 0.15))
            m.dot_turns = max(m.dot_turns, turns)
            m.dot_dmg = max(m.dot_dmg, dmg)
            self.add_msg(f'炎龙灼烧! {m.name} 陷入灼烧 ({turns} 回合, 每回合 {dmg} 伤害)!', 'bright_red')
        stun_chance = self._player_chance(p.mod('stun_chance'), m)
        if total > 0 and stun_chance > 0 and m.hp > 0 and m.stun <= 0:
            if self.rng.randint(1, 100) <= stun_chance:
                m.stun = 1
                self.add_msg(f'不屈之心的力量震慑了 {m.name}, 眩晕 1 回合!', 'bright_cyan')
        healed = 0
        pct = drain + p.mod('lifesteal_hit')
        if total > 0 and pct > 0 and p.hp < p.max_hp:
            healed = min(max(1, int(total * pct / 100)), p.max_hp - p.hp)
            healed = combat.apply_heal_res(healed, m.eff('heal_res'))
            p.hp += healed
        # 魔法反射: 目标的反射抗性有概率把部分法术伤害反弹给施法者 (受反射抵抗削减)
        reflect_chance = m.eff('magic_reflect') * (100 - p.mod('reflect_resist')) / 100
        if (dmg_type == 'magic' and total > 0 and reflect_chance > 0 and m.hp > 0
                and self.rng.randint(1, 100) <= min(80, reflect_chance)):
            reflected = self._incoming_damage(max(1, int(total * 0.3)))
            p.hp -= reflected
            self.add_msg(f'{m.name} 的魔法反射将 {reflected} 点伤害反弹给你!', 'red')
            self._handle_player_death('魔法反射')
        return total, crit, healed, dodged

    def _on_monster_killed(self, m):
        # 多条命: 首次被击败时复活
        if m.revives > 0 and m.hp <= 0:
            m.revives -= 1
            m.hp = max(1, int(m.max_hp * 0.4))
            m.stun = 0
            self.add_msg(f'{m.name} 倒下后又重新站了起来 (剩余复活 {m.revives} 次)!', 'bright_red')
            return
        if m in self.monsters:
            self.monsters.remove(m)
        self._apply_divine_bloom(m)
        p = self.player
        p.kills += 1
        p.gold += m.gold
        mp_gain = 0
        mp_on_kill = p.mod('mp_on_kill')
        mp_pct = p.mod('mp_on_kill_pct')
        want_mp = mp_on_kill + int(p.max_mp * mp_pct / 100)
        if want_mp > 0 and p.mp < p.max_mp:
            mp_gain = min(max(1, want_mp), p.max_mp - p.mp)
            p.mp += mp_gain
        msg = f'{m.name} 被击败了! +{m.xp} 经验, +{m.gold} 金币'
        if mp_gain > 0:
            msg += f', +{mp_gain} 法力'
        self.add_msg(msg + '。', 'bright_green')
        lk = p.mod('lifesteal_kill')
        if lk > 0 and p.hp < p.max_hp:
            healed = min(max(1, int(p.max_hp * lk / 100)), p.max_hp - p.hp)
            healed = combat.apply_heal_res(healed, m.heal_res)
            if healed > 0:
                p.hp += healed
                self.add_msg(f'嗜血回复了 {healed} 点生命。', 'bright_green')
        if m.is_boss:
            self.add_msg('你击败了魔王, 地牢重获和平!', 'bright_yellow')
            self.status = 'won'
            return
        capstone.on_kill(self)
        self._roll_drops(m)
        if m.kind == 'gatekeeper' and m.dungeon and self.dungeon is None:
            self._drop_portal(m)
        self._gain_exp(m.xp)
        if self.status == 'running':
            self._trigger_deathrattle(m)
        self._check_dungeon_cleared()
        self._check_floor_cleared()

    def _apply_divine_bloom(self, dead):
        """遗失战场: 同层一个首领死亡后, 其余首领获得「神性绽放」永久强化并回复一半生命。

        第 1 层: 全抗性/神力增幅 +2; 第 2 层: +5 (见 data.dungeons.DIVINE_BLOOM_GAIN)。
        """
        d = self.dungeon
        if not d or d.get('id') != FALLEN_FIELD or dead.kind not in ('titan', 'legend'):
            return
        gain = DIVINE_BLOOM_GAIN.get(d.get('layer', 1), DIVINE_BLOOM_GAIN[1])
        affected = 0
        for m in self.monsters:
            if m.kind not in ('titan', 'legend'):
                continue
            m.all_res += gain
            m.divine_amp += gain
            m.divine_bloom += 1
            heal = max(1, int(m.max_hp * DIVINE_BLOOM_HEAL_PCT / 100))
            m.hp = min(m.max_hp, m.hp + heal)
            m.stun = 0
            m.debuffs = []
            affected += 1
        if affected:
            self.add_msg(f'【神性绽放】{dead.name} 陨落, 其余 {affected} 个首领全抗性/神力增幅 '
                         f'+{gain} 并回复一半生命!', 'bright_magenta')

    def _drop_portal(self, m):
        """副本守门人被击败: 在它的位置掉落副本传送门。"""
        info = DUNGEONS.get(m.dungeon)
        if info is None:
            return
        self.items.append(Item(m.x, m.y, 'portal', 0,
                               payload={'dungeon': m.dungeon, 'floor': self.depth}))
        self.add_msg(f'【传送门】{m.name} 掉落了通往【{info["name"]}】的传送门! '
                     f'踩上去可选择是否进入。', 'bright_magenta')

    def _check_dungeon_cleared(self):
        """副本第 2 层的首领全部被击败 → 副本通关 (离开后传送门消失)。"""
        d = self.dungeon
        if not d or d.get('cleared') or d.get('layer') != 2:
            return
        if any(m.kind in ('dungeon_boss', 'titan', 'legend') for m in self.monsters):
            return
        d['cleared'] = True
        self.add_msg('副本首领已全部击败, 副本通关! 从楼梯离开后传送门将会消失。', 'bright_magenta')

    def _check_floor_cleared(self):
        """本层怪物全部清除时给出提示 (只提示一次)。"""
        if self.cleared_announced or self.monsters:
            return
        if self.status != 'running':
            return
        self.cleared_announced = True
        if self.dungeon is not None:
            if self.dungeon['layer'] == 1:
                self.add_msg('本层怪物已全部清除! 找到楼梯 (>) 进入副本第 2 层。', 'bright_green')
            else:
                self.add_msg('本层怪物已全部清除! 通过楼梯 (>) 离开副本。', 'bright_green')
            return
        self.add_msg('本层怪物已全部清除! 可以前往楼梯 (>) 进入下一层。', 'bright_green')

    def _drop_equipment(self, m, tier_depth=None, quality=None, artifact_cls=None, force_tier=None,
                        allow_duplicate=False):
        """掉落一件装备到怪物所在格并播报; 返回装备 dict 或 None。"""
        p = self.player
        owned = equip_sys.owned_names(p) | {it.payload['name'] for it in self.items
                                            if it.kind == 'equip' and it.payload}
        item = equip_sys.generate_equipment(
            self.rng, tier_depth or self.depth, tier=force_tier, exclude_names=owned,
            quality=quality, artifact_cls=artifact_cls, allow_duplicate=allow_duplicate)
        if item is None:
            return None
        self.items.append(Item(m.x, m.y, 'equip', 0, payload=item))
        self.add_msg(f'【掉落】{m.name} 掉落了 {equip_sys.full_name(item)}!', 'bright_cyan')
        return item

    def _drop_artifact(self, m, artifact_cls=None, grade=None, quality=None, keep_hero_name=False):
        """掉落一件神器 (tier='holy')。

        artifact_cls='' 强制通用神器, None 时随机通用/限定职业;
        grade: 'low' 低级神器 (5 点) / 'high' 高级神器 (10 点), 也可用 quality 直接指定品质;
        keep_hero_name=True: 通关后不改名 (遗失战场的专属职业神器保持英雄之名)。
        """
        p = self.player
        owned = equip_sys.owned_names(p) | {it.payload['name'] for it in self.items
                                            if it.kind == 'equip' and it.payload}
        item = equip_sys.generate_equipment(
            self.rng, self.depth, tier=ARTIFACT_TIER, exclude_names=owned, quality=quality,
            artifact_cls=artifact_cls, allow_duplicate=True, artifact_grade=grade,
            keep_hero_name=keep_hero_name)
        if item is None:
            return None
        self.items.append(Item(m.x, m.y, 'equip', 0, payload=item))
        label = equip_sys.artifact_grade_label(item)
        self.add_msg(f'【掉落】{m.name} 掉落了{label} {equip_sys.full_name(item)}!', 'bright_magenta')
        return item

    def _drop_consumable(self, m, elixir_only=False):
        cid = (shop_sys.drop_elixir_id(self.rng, self.depth) if elixir_only
               else drop_consumable_id(self.rng, self.depth))
        info = CONSUMABLES[cid]
        payload = shop_sys.drop_consumable_item(cid, self.depth)
        self.items.append(Item(m.x, m.y, info['kind'], 0, payload=payload))
        self.add_msg(f'【掉落】{m.name} 掉落了 {info["name"]}!', 'bright_magenta')

    def _drop_skill(self, m, rate):
        p = self.player
        if not m.drop_skill or self.rng.random() >= rate:
            return
        sk = SKILLS[m.drop_skill]
        if m.drop_skill in p.skills:
            result, _ = progression.learn_skill(p, m.drop_skill)
            if result == 'upgraded':
                lvl = progression.skill_level(p, m.drop_skill)
                self.add_msg(f'【掉落】{m.name} 的种族技能【{sk["name"]}】升到 Lv.{lvl}!', 'bright_green')
            else:
                gold = 20 + self.depth * 10
                p.gold += gold
                self.add_msg(f'【掉落】【{sk["name"]}】已满级, 折算为 {gold} 金币。', 'yellow')
        elif progression.skill_slots_used(p) < progression.skill_cap(p):
            progression.learn_skill(p, m.drop_skill)
            self.add_msg(f'【掉落】{m.name} 掉落了种族技能【{sk["name"]}】! {sk["desc"]}', 'bright_green')
        else:
            gold = 20 + self.depth * 10
            p.gold += gold
            self.add_msg(f'【掉落】技能栏已满, 种族技能【{sk["name"]}】折算为 {gold} 金币。', 'yellow')

    def _roll_drops(self, m):
        """头领 / 领主 / Boss 概率掉落装备、消耗品, 小概率掉落种族技能; 所有掉落均有播报。

        掉落概率随层数线性成长 (drop_rates); 深层不再掉落红/蓝药水,
        改为掉落属性药剂 (低级/中级/高级) 与增益药剂。
        20 层以上 Boss: 每次掉落两件物品, 且有小概率 (0.5%~1%) 掉落高级神器;
        10 层及以上 Boss: 5%~10% 概率掉落低级神器 (20 层以下不会掉神器)。
        副本: 首领的装备 / 属性药剂掉落概率提高、装备品阶提高 (第 2 层奖励更好);
        遗失战场: 所有怪物均按 Boss 结算 (每只必掉 1 件装备 + 1 份永久属性药剂)。
        """
        p = self.player
        dungeon_id = self.dungeon['id'] if self.dungeon is not None else None
        if dungeon_id == FALLEN_FIELD:
            self._roll_fallen_field_drops(m)
            return
        if m.grade not in ('head', 'lord'):
            return
        rates = drop_rates(m.grade, self.depth)
        tier_depth = self.depth
        eq_bonus = con_bonus = skill_bonus = 0.0
        if dungeon_id:
            # 副本掉落: 首领的装备与属性药剂概率提高, 装备品阶提高
            layer = self.dungeon.get('layer', 1)
            eq_bonus, con_bonus, skill_bonus = 0.35 + 0.1 * layer, 0.30 + 0.1 * layer, 0.05
            tier_depth = min(MAX_DEPTH, self.depth + 4 + 2 * layer)
        rate_eq = min(0.95, rates['equipment'] + eq_bonus) if rates['equipment'] > 0 else 0.0
        rate_con = min(0.95, rates['consumable'] + con_bonus) if rates['consumable'] > 0 else 0.0
        rate_skill = min(0.60, rates['skill'] + skill_bonus) if rates['skill'] > 0 else 0.0
        is_boss = m.kind in ('midboss', 'hidden_boss', 'final_boss', 'gatekeeper', 'dungeon_boss')
        rolls = 2 if (self.depth > 20 and (is_boss or m.grade == 'lord')) else 1
        for _ in range(rolls):
            if self.rng.random() < rate_eq:
                self._drop_equipment(m, tier_depth=tier_depth)
            if self.rng.random() < rate_con:
                self._drop_consumable(m)
        self._drop_skill(m, rate_skill)
        if is_boss:
            # 10 层及以上: 低级神器 (5%~10%); 20 层及以上: 高级神器 (0.5%~1%)
            if self.rng.random() < low_artifact_chance(self.depth):
                self._drop_artifact(m, artifact_cls='', grade='low')
            if self.rng.random() < boss_artifact_chance(self.depth):
                self._drop_artifact(m, grade='high')

    def _roll_fallen_field_drops(self, m):
        """遗失战场: 所有怪物均为 Boss — 每只必掉 1 件装备 + 1 份永久属性药剂。

        堕落·泰坦: 装备为绝世品质, 另有 20% 概率掉落通用高级神器;
        魔化·传奇英雄: 必掉该满阶职业的专属高级神器 (保持英雄之名, 通关后也不改名)。
        """
        if m.kind == 'legend':
            lineage = CLASS_LINEAGE.get(m.legend_cls, '')
            self.add_msg(f'【掉落】{m.name} 掉落了职业专属高级神器!', 'bright_magenta')
            self._drop_artifact(m, artifact_cls=lineage, quality='transcendent',
                                keep_hero_name=True)
            self._drop_consumable(m, elixir_only=True)
            return
        # 堕落·泰坦 (以及其它遗失战场怪物)
        self._drop_equipment(m, tier_depth=self.depth, quality='transcendent')
        self._drop_consumable(m, elixir_only=True)
        if m.kind == 'titan' and self.rng.random() < TITAN_ARTIFACT_CHANCE:
            self._drop_artifact(m, artifact_cls='', grade='high')

    # ---------- 成长与转职 ----------

    def _gain_exp(self, amount):
        p = self.player
        p.exp += amount
        while p.exp >= p.exp_next:
            p.exp -= p.exp_next
            self._level_up()

    def _level_up(self):
        p = self.player
        p.lvl += 1
        p.exp_next = exp_for_level(p.lvl)
        if progression.can_promote(p, p.lvl):
            progression.apply_key_level_up(p)
            self.add_msg(f'你升到了 {p.lvl} 级! 全属性提升, 生命与法力回满!', 'bright_cyan')
            self._queue_promotion(p.lvl)
        else:
            gains = progression.apply_normal_level_up(p, self.rng)
            self.add_msg(f'你升到了 {p.lvl} 级! {gains}', 'bright_cyan')
        if progression.is_heart_level(p.lvl):
            upgraded = progression.upgrade_heart_skill(p)
            if upgraded:
                sk, lvl = upgraded
                self.add_msg(f'职业被动【{sk["name"]}】自动升到 Lv.{lvl}!', 'bright_magenta')

    def _queue_promotion(self, lvl):
        options = progression.promotion_options(self.player, lvl)
        if not options:
            return
        if len(options) == 1:
            self._apply_promotion(options[0])
        else:
            self.overlay_queue.append({'type': OVERLAY_CLASS, 'options': options, 'lvl': lvl, 'note': ''})
            self._activate_next_overlay()

    def _activate_next_overlay(self):
        if self.overlay is None and self.overlay_queue:
            self.overlay = self.overlay_queue.popleft()

    def _apply_promotion(self, cid):
        p = self.player
        first = not p.cls
        p.cls = cid
        cls = CLASSES[cid]
        self.add_msg(f'你转职成为了【{cls["name"]}】! {cls["desc"]}', cls['color'])
        if first:
            # 转职赠送视野: 所有职业 +50%, 法师 +100%
            fov = PROMOTION_FOV_PCT.get(CLASS_LINEAGE.get(cid, 'generic'), 50)
            p.mods['fov_pct'] = p.mods.get('fov_pct', 0) + fov
            self.add_msg(f'转职使你的视野范围 +{fov}%!', 'bright_green')
        sid, heart = progression.grant_heart_skill(p, cid)
        if sid:
            self.add_msg(f'你自动领悟了职业技能【{heart["name"]}】Lv.1! (按 c 查看效果)', 'bright_magenta')
        csid, cap = progression.grant_capstone_skill(p, cid)
        if csid:
            capstone.state(p, csid)
            if SKILLS[csid].get('capstone') == 'hunt':
                capstone.refresh_hunt_mods(p)
            self.add_msg(f'你自动领悟了满层职业技能【{cap["name"]}】Lv.1! (按 c 查看效果)',
                         'bright_magenta')
        self.overlay_queue.append({'type': OVERLAY_SKILL, 'cls': cid,
                                   'options': progression.roll_skill_options(p, cid, self.rng),
                                   'rerolls': 0, 'picks': SKILLS_PER_PROMOTION, 'note': ''})
        self._activate_next_overlay()

    # ---------- 技能选择 / 替换 ----------

    def _pick_skill(self, ov, sid):
        """在转职技能选择面板中选定一个技能 (技能栏已满时进入替换面板)。"""
        p = self.player
        if sid not in p.skills and progression.skill_slots_used(p) >= progression.skill_cap(p):
            self._open_replace(sid, source='promotion', skill_ov=ov)
            return
        self._learn_skill(sid)
        self._after_skill_pick(ov)

    def _after_skill_pick(self, ov):
        """学习/替换一个技能后: 消耗一次学习次数并刷新可选技能。"""
        p = self.player
        ov['picks'] = ov.get('picks', 1) - 1
        if ov['picks'] <= 0:
            self._close_overlay()
            return
        ov['options'] = progression.roll_skill_options(p, ov['cls'], self.rng)
        ov['note'] = f'还可学习 {ov["picks"]} 个技能 (按数字键选择, q 跳过)。'

    def _open_replace(self, sid, source, stock_item=None, skill_ov=None):
        """技能栏已满时: 打开「替换技能」面板 (遗忘一个已有技能来学习新技能)。"""
        self.overlay = {'type': OVERLAY_REPLACE, 'sid': sid, 'source': source,
                        'stock': stock_item, 'skill_ov': skill_ov, 'note': ''}

    def _handle_replace_key(self, k, raw_key, ov):
        p = self.player
        options = progression.replaceable_skills(p)
        pages = max(1, ov.get('pages', 1))
        if k in ('d', 'n', 'RIGHT', 'DOWN') or k in ('a', 'p', 'LEFT', 'UP'):
            step = 1 if k in ('d', 'n', 'RIGHT', 'DOWN') else -1
            ov['page'] = (ov.get('page', 0) + step) % pages
            return
        if k in ('q', '\r', '\n') or raw_key == 'ESC':
            if ov['source'] == 'shop':
                self.overlay = self.shop
                if self.shop is not None:
                    self.shop['note'] = '你放弃了学习新技能。'
            else:
                self.overlay = ov.get('skill_ov')
                if self.overlay is not None:
                    self.overlay['note'] = '已取消替换, 请重新选择技能。'
            return
        slot = _digit_slot(k)
        if slot is not None:
            idx = slot
            if not (0 <= idx < len(options)):
                ov['note'] = '没有这个技能。'
                return
            if ov['source'] == 'shop' and p.gold < ov['stock']['price']:
                ov['note'] = f'金币不足! 需要 {ov["stock"]["price"]} 金币。'
                return
            old_sid, new_sid = options[idx], ov['sid']
            if ov['source'] == 'shop':
                self._pay_shop_item(ov['stock'])
            old_name = SKILLS[old_sid]['name']
            progression.forget_skill(p, old_sid)
            capstone.refresh_hunt_mods(p)
            self.add_msg(f'你遗忘了技能【{old_name}】。', 'gray')
            self._learn_skill(new_sid)
            if ov['source'] == 'shop':
                self.overlay = self.shop
                if self.shop is not None:
                    self.shop['note'] = f'学会了【{SKILLS[new_sid]["name"]}】并遗忘了【{old_name}】!'
            else:
                skill_ov = ov.get('skill_ov')
                self.overlay = skill_ov
                if skill_ov is not None:
                    self._after_skill_pick(skill_ov)
            return
        ov['note'] = '按数字键选择要遗忘的技能, q 取消。'

    def _learn_skill(self, sid):
        result, sk = progression.learn_skill(self.player, sid)
        p = self.player
        lvl = progression.skill_level(p, sid)
        if sk.get('cat') == 'capstone':
            capstone.state(p, sid)
            if sk.get('capstone') == 'hunt':
                capstone.refresh_hunt_mods(p)
        cat = SKILL_CAT_LABELS.get(sk.get('cat', 'class'), '专属')
        if sk['type'] == 'passive':
            self.add_msg(f'学会了{cat}被动技能【{sk["name"]}】 Lv.{lvl}: {sk["desc"]}', 'bright_green')
        else:
            cost = skill_sys.skill_cost(sid, lvl)
            self.add_msg(f'学会了{cat}主动技能【{sk["name"]}】(法力 {cost}): {sk["desc"]}', 'bright_cyan')

    # ---------- 主动技能 ----------

    def _apply_buff(self, key, value, turns):
        """给玩家施加增益: 神力增幅 (神器) 使增益效果 +X%、持续回合 +X% (化整数)。"""
        p = self.player
        amp = p.divine_amp()
        if amp > 0:
            if key not in ('phys_immune', 'stealth'):
                value = max(1, int(round(value * (100 + amp) / 100)))
            turns = max(1, int(round(turns * (100 + amp) / 100)))
        for b in p.buffs:
            if b['key'] == key:
                b['value'] = max(b['value'], value)
                b['turns'] = max(b['turns'], turns + 1)
                return
        p.buffs.append({'key': key, 'value': value, 'turns': turns + 1})

    def _nearest_visible(self, max_range):
        return skill_sys.nearest_visible(self.player, self._revealed_monsters(), self.visible,
                                         max_range)

    # ---------- 潜行 (刺客系) ----------

    def _enter_stealth(self):
        """进入潜行: 怪物立刻失去对你的锁定。"""
        for m in self.monsters:
            m.aggro = False

    def _break_stealth(self):
        """攻击后暴露: 移除潜行相关的增益。"""
        p = self.player
        if not any(b['key'] in ('stealth', 'stealth_dmg') for b in p.buffs):
            return
        p.buffs = [b for b in p.buffs if b['key'] not in ('stealth', 'stealth_dmg')]
        self.add_msg('你的潜行暴露了!', 'gray')

    # ---------- 施放技能 (含二级/三级职业特色技能) ----------

    def _set_skill_cooldown(self, sid, lvl):
        """施放成功后设置该技能的冷却回合 (本回合不减少)。"""
        p = self.player
        cd = skill_sys.skill_cooldown(sid, lvl, progression.max_skill_level(sid, p))
        if cd > 0:
            p.skill_cooldowns[sid] = cd
            self._fresh_cooldowns.add(sid)
        else:
            p.skill_cooldowns.pop(sid, None)

    def _tick_skill_cooldowns(self):
        """玩家行动结束时: 已有冷却 -1 回合 (本次行动刚施放的技能除外)。"""
        p = self.player
        for sid in list(p.skill_cooldowns):
            if sid in self._fresh_cooldowns:
                continue
            p.skill_cooldowns[sid] -= 1
            if p.skill_cooldowns[sid] <= 0:
                del p.skill_cooldowns[sid]
        self._fresh_cooldowns.clear()

    def _cast_skill(self, sid):
        p = self.player
        sk = SKILLS[sid]
        name = sk['name']
        lvl = progression.skill_level(p, sid)
        cd_left = p.skill_cooldowns.get(sid, 0)
        if cd_left > 0:
            self.add_msg(f'【{name}】冷却中, 还需 {cd_left} 回合。', 'gray')
            return
        if sk.get('capstone') == 'hunt':
            ok, msg = capstone.use_hunt_empower(self)
            self.add_msg(msg, 'bright_magenta' if ok else 'gray')
            if ok:
                self._set_skill_cooldown(sid, lvl)
                self._end_player_turn()
            return
        eff = skill_sys.effective_skill(sid, lvl)
        cost = eff.get('cost', 0)
        if p.mp < cost:
            self.add_msg(f'法力不足, 【{name}】需要 {cost} 点法力。', 'gray')
            return
        targets, error = skill_sys.select_targets(eff, p, self._revealed_monsters(), self.visible,
                                                  self.rng, range_bonus=p.mod('skill_range'))
        if error:
            self.add_msg(error, 'gray')
            return
        hp_cost = eff.get('hp_cost', 0)
        hp_paid = 0
        if hp_cost:
            hp_paid = max(1, int(p.max_hp * hp_cost / 100))
            if p.hp - hp_paid <= 1:
                self.add_msg(f'生命不足, 无法支付【{name}】的 {hp_cost}% 生命消耗。', 'gray')
                return
        p.mp -= cost
        self.add_msg(f'你使用了【{name}】Lv.{lvl}!', 'bright_cyan')
        if hp_paid:
            p.hp -= hp_paid
            self.add_msg(f'你付出了 {hp_paid} 点生命作为祭品!', 'red')
        if eff.get('mp_refund'):
            p.mp = min(p.max_mp, p.mp + eff['mp_refund'])
        kind = eff.get('kind')
        buffs = list(eff.get('buffs', ()))
        if eff.get('consume_elements') and p.elementals:
            absorbed = len(p.elementals)
            p.elementals = []
            extra = absorbed * 2
            buffs = [(k, v, t + extra) for k, v, t in buffs]
            self.add_msg(f'你吸收了 {absorbed} 个元素体, 合体效果延长 {extra} 回合!', 'bright_magenta')
        for bkey, bval, bturns in buffs:
            self._apply_buff(bkey, bval, bturns)
        if kind == 'stealth':
            turns = eff.get('stealth_turns', 2)
            self._apply_buff('stealth', 1, turns)
            if eff.get('stealth_bonus'):
                self._apply_buff('stealth_dmg', eff['stealth_bonus'], turns)
            self._enter_stealth()
            self.add_msg(f'你进入潜行 ({turns} 回合): 怪物暂时无法发现你!', 'bright_magenta')
        elif kind == 'light':
            self._cast_light()
        elif kind == 'purify':
            self._cast_purify()
        elif kind == 'summon':
            count = eff.get('summon_count', 1)
            for _ in range(count):
                p.elementals.append({'element': eff.get('element', 'fire'),
                                     'turns': eff.get('summon_turns', 4),
                                     'pct': eff.get('summon_pct', 40)})
            elem = ELEMENT_LABELS.get(eff.get('element', 'fire'), '元素')
            self.add_msg(f'你召唤了 {count} 个{elem}元素体 (持续 {eff.get("summon_turns", 4)} 回合)!',
                         'bright_cyan')
        if eff.get('heal_pct') or eff.get('heal'):
            healed = min(int(p.max_hp * eff.get('heal_pct', 0) / 100) + eff.get('heal', 0),
                         p.max_hp - p.hp)
            if healed > 0:
                p.hp += healed
                self.add_msg(f'你回复了 {healed} 点生命。', 'bright_green')
        dmg_type = eff.get('dmg_type', 'physical')
        for m in targets:
            self._record_bestiary(m)
            mult = eff.get('mult', 1.0)
            bonus = eff.get('bonus', 0) + hp_paid * eff.get('hp_scale', 0)
            extra_mult = eff.get('stealth_mult', 1.0) if p.mod('stealth') > 0 else 1.0
            skill_ranged = dmg_type == 'physical' and kind == 'nearest' and \
                max(abs(m.x - p.x), abs(m.y - p.y)) > 1
            total, crit, healed, dodged = self._strike_monster(
                m, mult=mult, bonus=bonus, dmg_type=dmg_type,
                elemental=bool(eff.get('element')), hits=eff.get('hits', 1),
                drain=eff.get('drain', 0), def_scale=eff.get('def_scale', 0),
                skill=True, ranged=skill_ranged, stealth_extra_mult=extra_mult)
            if dodged and total == 0:
                self.add_msg(f'{m.name} 闪避了【{name}】!', 'gray')
            else:
                mark = '暴击! ' if crit else ''
                self.add_msg(f'{mark}{name} 对 {m.name} 造成 {total} 点{DMG_LABELS.get(dmg_type, dmg_type)}伤害。',
                             'bright_yellow' if crit else 'bright_white')
            if healed > 0:
                self.add_msg(f'你吸取了 {healed} 点生命。', 'bright_green')
            if m.hp <= 0:
                self._on_monster_killed(m)
                continue
            if eff.get('stun'):
                if self.rng.randint(1, 100) <= max(0, 100 - m.all_res):
                    m.stun = max(m.stun, eff['stun'])
                    self.add_msg(f'{m.name} 被眩晕了!', 'bright_cyan')
                else:
                    self.add_msg(f'{m.name} 的全抗性抵抗了眩晕!', 'gray')
            if eff.get('dot'):
                m.dot_turns, m.dot_dmg = eff['dot']
                self.add_msg(f'{m.name} 陷入持续伤害!', 'bright_green')
            if eff.get('debuff'):
                key, value, turns = eff['debuff']
                if self.rng.randint(1, 100) <= max(0, 100 - m.all_res):
                    self._apply_monster_debuff(m, key, value, turns)
                else:
                    self.add_msg(f'{m.name} 的全抗性抵抗了减益!', 'gray')
        capstone.on_skill_cast(self)
        self._set_skill_cooldown(sid, lvl)
        self._end_player_turn()

    def _cast_light(self):
        """照明术: 揭开整层地图 (含商人); 技能等级越高还能标出怪物 / 物品位置。"""
        p = self.player
        for y in range(MAP_H):
            for x in range(MAP_W):
                if self.grid[y][x] != ' ':
                    self.explored.add((x, y))
        if self.merchant:
            self.merchant_seen = True
        self.add_msg('照明术照亮了整层地牢!', 'bright_yellow')
        lvl = progression.skill_level(p, 'light')
        if lvl >= 3:
            for m in self.monsters:
                self.visible.add((m.x, m.y))
                self._record_bestiary(m)
            self.add_msg('照明术标出了本层所有怪物的位置!', 'bright_yellow')
        if lvl >= 6:
            for it in self.items:
                self.visible.add((it.x, it.y))
            self.add_msg('照明术标出了本层所有物品的位置!', 'bright_yellow')

    def _cast_purify(self):
        """净化术: 解除自身减益/持续伤害, 驱散怪物增益, 净化环境地形 (酸液)。"""
        p = self.player
        cleared = []
        if p.debuffs:
            cleared.append(f'自身 {len(p.debuffs)} 个减益')
            p.debuffs = []
        if p.dot_turns > 0:
            p.dot_turns = 0
            p.dot_dmg = 0
            cleared.append('持续伤害')
        buffed = 0
        for m in self.monsters:
            if m.atk_buff_pct or m.atk_buff_turns:
                m.atk_buff_pct = 0
                m.atk_buff_turns = 0
                buffed += 1
            if m.enraged:
                m.enraged = False
                m.enrage_pct = 0
                m.atk = max(1, int(m.atk / (1 + m.enrage_atk_pct / 100)))
                buffed += 1
        if buffed:
            cleared.append(f'驱散 {buffed} 个怪物增益')
        if self.hazards:
            count = len(self.hazards)
            for (x, y) in list(self.hazards):
                if self.grid[y][x] == HAZARD:
                    self.grid[y][x] = FLOOR
            self.hazards = {}
            cleared.append(f'净化 {count} 格环境地形')
        if cleared:
            self.add_msg('净化术: ' + ', '.join(cleared) + '!', 'bright_cyan')
        else:
            self.add_msg('净化术: 当前没有需要净化的效果。', 'gray')

    def _elemental_turn(self):
        """元素体在回合结束时自动攻击最近的可见敌人, 然后持续回合 -1。"""
        p = self.player
        if not p.elementals or self.status != 'running':
            return
        for el in list(p.elementals):
            target = self._nearest_visible(6)
            if target is None:
                break
            m = target
            elem = ELEMENT_LABELS.get(el.get('element', 'fire'), '元素')
            base = max(1, int(p.magic * el['pct'] / 100))
            dmg, _crit = combat.roll_hit(base, m.df, self.rng, mult=1.0, dmg_type='magic',
                                         elemental=True, resist=m.eff('magic_res'),
                                         elem_res=m.eff('elem_res'))
            if m.all_res > 0:
                dmg = max(1, int(dmg * (100 - min(90, m.all_res)) / 100))
            if m.dmg_reduce > 0:
                dmg = max(1, int(dmg * (100 - min(75, m.dmg_reduce)) / 100))
            dmg = self._player_damage_amp(dmg)
            m.hp -= dmg
            self.add_msg(f'{elem}元素体攻击 {m.name}, 造成 {dmg} 点{elem}元素伤害!', 'bright_cyan')
            if m.hp <= 0:
                self._on_monster_killed(m)
                if self.status != 'running':
                    return
        for el in list(p.elementals):
            el['turns'] -= 1
        expired = len([el for el in p.elementals if el['turns'] <= 0])
        p.elementals = [el for el in p.elementals if el['turns'] > 0]
        if expired:
            self.add_msg(f'{expired} 个元素体消散了。', 'gray')

    def _apply_monster_debuff(self, m, key, value, turns):
        """给怪物施加临时减益 (降低其抗性/闪避), 用于对抗怪物的抗性。"""
        hold = turns + 1            # 结算时本回合也会 -1, 补 1 回合使实际持续 turns 回合
        for d in m.debuffs:
            if d['key'] == key:
                d['value'] = max(d['value'], value)
                d['turns'] = max(d['turns'], hold)
                break
        else:
            m.debuffs.append({'key': key, 'value': value, 'turns': hold})
        label = skill_sys.MONSTER_DEBUFF_LABELS.get(key, key)
        self.add_msg(f'{m.name} 的{label}被削弱了 (-{value}, {turns} 回合)!', 'bright_cyan')

    def _end_player_turn(self):
        """玩家行动后的统一结算: 超时流失 → 怪物行动 → 玩家持续伤害 → 增益/减益倒计时 → 回蓝/回血。"""
        self.floor_turns += 1
        self._tick_skill_cooldowns()
        if self.floor_turns > self.floor_limit:
            if not self._apply_overstay():
                return
        if self.status == 'running':
            self.monster_turn()
        if self.status != 'running':
            return
        self._tick_hazards()
        self._elemental_turn()
        if self.status != 'running':
            return
        self._tick_player_dot()
        if self.status != 'running':
            return
        p = self.player
        capstone.tick(p)
        for b in p.buffs:
            b['turns'] -= 1
        p.buffs = [b for b in p.buffs if b['turns'] > 0]
        for d in p.debuffs:
            d['turns'] -= 1
        p.debuffs = [d for d in p.debuffs if d['turns'] > 0]
        # 回蓝/回血: 小数累积 (装备回血回蓝已下调到原来的 0.2 倍)
        regen = p.mod('mp_regen')
        if regen > 0 and p.mp < p.max_mp:
            p.mp_regen_acc += regen
            gain = int(p.mp_regen_acc)
            if gain > 0:
                p.mp_regen_acc -= gain
                p.mp = min(p.max_mp, p.mp + gain)
        hp_regen = p.mod('hp_regen')
        hp_regen_pct = p.mod('hp_regen_pct')
        if hp_regen_pct > 0:
            hp_regen += p.max_hp * hp_regen_pct / 100
        if hp_regen > 0 and p.hp < p.max_hp:
            p.hp_regen_acc += hp_regen
            gain = int(p.hp_regen_acc)
            if gain > 0:
                p.hp_regen_acc -= gain
                p.hp = min(p.max_hp, p.hp + gain)

    def _apply_overstay(self):
        """超过本层行动上限后: 每回合流失生命与法力; 返回玩家是否仍然存活。"""
        p = self.player
        hp_loss = self._incoming_damage(max(1, int(p.max_hp * OVERSTAY_HP_PCT / 100)))
        mp_loss = max(1, int(p.max_mp * OVERSTAY_MP_PCT / 100))
        p.hp -= hp_loss
        p.mp = max(0, p.mp - mp_loss)
        if self.floor_turns == self.floor_limit + 1:
            self.add_msg(f'你在本层停留太久! 地牢开始侵蚀: 每回合流失 {hp_loss} 生命与 {mp_loss} 法力!',
                         'red')
        else:
            self.add_msg(f'地牢侵蚀: 你流失了 {hp_loss} 点生命与 {mp_loss} 点法力!', 'red')
        return not self._handle_player_death('地牢侵蚀', '你被地牢的侵蚀吞噬了……')

    def _tick_hazards(self):
        """环境地形 (酸液) 倒计时, 到期恢复为普通地面 (不会永久存在)。"""
        if not self.hazards:
            return
        expired = []
        for pos in list(self.hazards):
            self.hazards[pos] -= 1
            if self.hazards[pos] <= 0:
                expired.append(pos)
        for x, y in expired:
            self.hazards.pop((x, y), None)
            if self.grid[y][x] == HAZARD:
                self.grid[y][x] = FLOOR
        if expired:
            self.add_msg(f'酸液挥发了: {len(expired)} 格地面恢复原状。', 'gray')

    def _tick_player_dot(self):
        p = self.player
        if p.dot_turns > 0:
            dmg = self._incoming_damage(p.dot_dmg)
            p.hp -= dmg
            p.dot_turns -= 1
            self.add_msg(f'你受到持续伤害 {dmg} 点!', 'red')
            if p.hp <= 0:
                self._handle_player_death('持续伤害', '你被持续伤害击倒了……')

    # ---------- 界面交互 (转职 / 技能选择 / 商店 / 铸造 / 属性 / 图鉴) ----------

    def _handle_overlay(self, key):
        ov = self.overlay
        k = key if len(key) > 1 else key.lower()
        if ov['type'] == OVERLAY_DUNGEON_INFO:
            pages = max(1, ov.get('pages', 1))
            if k in ('d', 'n', 'RIGHT', 'DOWN'):
                ov['page'] = (ov.get('page', 0) + 1) % pages
            elif k in ('a', 'p', 'LEFT', 'UP'):
                ov['page'] = (ov.get('page', 0) - 1) % pages
            else:
                self.overlay = None           # 任意其他按键关闭情报面板
            return
        if ov['type'] == OVERLAY_CLASS:
            if k.isdigit() and 1 <= int(k) <= len(ov['options']):
                cid = ov['options'][int(k) - 1]
                self._close_overlay()
                self._apply_promotion(cid)
            else:
                ov['note'] = '按数字键选择职业!'
        elif ov['type'] == OVERLAY_SKILL:
            if ov.get('picks', 1) <= 0 or not ov['options']:
                self._close_overlay()
                return
            if k.isdigit() and 1 <= int(k) <= len(ov['options']):
                self._pick_skill(ov, ov['options'][int(k) - 1])
            elif k == 'r':
                self._reroll_skill_options(ov)
            elif k in ('q', '\r', '\n') or key == 'ESC':
                ov['picks'] = 0
                self._close_overlay()
            else:
                ov['note'] = f'按 1-{len(ov["options"])} 选择技能 (还可学习 {ov["picks"]} 个), r 重新随机, q 跳过。'
        elif ov['type'] == OVERLAY_SHOP:
            self._handle_shop_key(k, key, ov)
        elif ov['type'] == OVERLAY_FORGE:
            self._handle_forge_key(k, key, ov)
        elif ov['type'] == OVERLAY_COMPARE:
            self._handle_compare_key(k, key, ov)
        elif ov['type'] == OVERLAY_BAG:
            self._handle_bag_key(k, key, ov)
        elif ov['type'] == OVERLAY_SELL:
            self._handle_sell_key(k, key, ov)
        elif ov['type'] == OVERLAY_REPLACE:
            self._handle_replace_key(k, key, ov)
        elif ov['type'] == OVERLAY_FUSION:
            self._handle_fusion_key(k, key, ov)
        elif ov['type'] == OVERLAY_SACRIFICE:
            self._handle_sacrifice_key(k, key, ov)
        elif ov['type'] == OVERLAY_PORTAL:
            if k in ('1', 'y', '\r', '\n'):
                dungeon_id = ov['dungeon']
                self.overlay = None
                self._enter_dungeon(dungeon_id)
            elif k in ('2', 'n', 'q') or key == 'ESC':
                self.overlay = None
                self.add_msg('你决定暂不进入传送门 (走上去可再次进入)。', 'gray')
            else:
                ov['note'] = '按 1 进入副本, 2 暂不进入。'
        elif ov['type'] in (OVERLAY_CHARACTER, OVERLAY_BESTIARY):
            # 页数由渲染时计算并写回 overlay (ov['pages'])
            pages = max(1, ov.get('pages', 1))
            if k in ('q', 'c', 'b', '\r', '\n') or key == 'ESC':
                self._close_overlay()
            elif k == 's' and ov['type'] == OVERLAY_CHARACTER:
                self._open_sacrifice()
            elif k in ('d', 'n', 'RIGHT', 'DOWN'):
                ov['page'] = (ov.get('page', 0) + 1) % pages
            elif k in ('a', 'p', 'LEFT', 'UP'):
                ov['page'] = (ov.get('page', 0) - 1) % pages
            elif ov['type'] == OVERLAY_CHARACTER:
                # 装备页: 数字键选择背包中的装备, 打开对比面板进行替换
                slot = _digit_slot(k)
                if slot is not None and ov.get('page', 0) >= 1:
                    items = self.player.bag_items
                    if 0 <= slot < len(items):
                        self._open_compare(items[slot], source='bag', bag_index=slot,
                                           return_overlay=ov)
                    else:
                        ov['note'] = '没有这件背包装备。'
                elif slot is not None:
                    ov['note'] = '翻到装备页 (按 d) 后可用数字键选择背包装备替换。'

    def _reroll_skill_options(self, ov):
        cost = progression.skill_reroll_cost(ov['rerolls'])
        if self.player.gold >= cost:
            self.player.gold -= cost
            ov['rerolls'] += 1
            ov['options'] = progression.roll_skill_options(self.player, ov['cls'], self.rng)
            ov['note'] = f'花费 {cost} 金币, 已重新随机技能!'
        else:
            ov['note'] = f'金币不足! 重新随机需要 {cost} 金币。'

    def _close_overlay(self):
        self.overlay = None
        self._activate_next_overlay()

    # ---------- 技能融合 (法师满层职业技能「技能融合」) ----------

    def _open_fusion(self):
        """按 k 打开技能融合面板: 选 1 个职业技能 + 1 个非职业技能融合成更强的融合技能。"""
        p = self.player
        if 'skill_fusion' not in p.skills:
            self.add_msg('你还没有学会【技能融合】(法师系三转后自动获得)。', 'gray')
            return
        if capstone.fusion_remaining(p) <= 0:
            self.add_msg('没有可用的融合次数 (每升级一次「技能融合」可多融合 1 次)。', 'gray')
            return
        class_opts, other_opts = capstone.fusion_candidates(p)
        if not class_opts or not other_opts:
            self.add_msg('技能融合需要同时拥有可融合的职业技能与非职业技能 (通用/种族)。', 'gray')
            return
        self.overlay = {'type': OVERLAY_FUSION, 'stage': 'class', 'class_options': class_opts,
                        'other_options': other_opts, 'picked': None, 'note': ''}

    def _handle_fusion_key(self, k, raw_key, ov):
        if k in ('q', '\r', '\n') or raw_key == 'ESC':
            self._close_overlay()
            return
        if k == 'b' and ov['stage'] == 'other':
            ov['stage'] = 'class'
            ov['picked'] = None
            ov['note'] = '重新选择职业技能。'
            return
        slot = _digit_slot(k)
        if slot is None:
            ov['note'] = '按数字键选择技能 (0 为第 10 个), q 取消。'
            return
        p = self.player
        if ov['stage'] == 'class':
            opts = ov['class_options']
            if not (0 <= slot < len(opts)):
                ov['note'] = '没有这个职业技能。'
                return
            ov['picked'] = opts[slot]
            ov['stage'] = 'other'
            ov['note'] = f'已选择职业技能【{SKILLS[ov["picked"]]["name"]}】, 请选择要融合的非职业技能。'
            return
        opts = ov['other_options']
        if not (0 <= slot < len(opts)):
            ov['note'] = '没有这个非职业技能。'
            return
        new_sid, msg = capstone.fuse(p, ov['picked'], opts[slot])
        if new_sid is None:
            ov['note'] = msg
            return
        self.add_msg(msg, 'bright_magenta')
        self.add_msg('融合技能: ' + skill_sys.describe_skill(new_sid, progression.skill_level(p, new_sid)),
                     'bright_cyan')
        self._close_overlay()

    def _open_shop(self):
        """打开当前层的地牢商人。

        同一层内库存保持不变 (已售出状态、刷新次数也会保留),
        可以反复进出购买; 只有在商店内按 r 花金币刷新才会更换商品。
        """
        if self.shop is None:
            self.shop = {'type': OVERLAY_SHOP, 'stock': shop_sys.generate_stock(self.player, self.depth, self.rng),
                         'refreshes': 0, 'note': ''}
        self.overlay = self.shop

    def _handle_shop_key(self, k, raw_key, ov):
        if k in ('q', 'e') or raw_key == 'ESC' or k in ('\r', '\n'):
            self._close_overlay()
            return
        if k in ('d', 'n', 'RIGHT', 'DOWN') or k in ('a', 'p', 'LEFT', 'UP'):
            pages = max(1, ov.get('pages', 1))
            step = 1 if k in ('d', 'n', 'RIGHT', 'DOWN') else -1
            ov['page'] = (ov.get('page', 0) + step) % pages
            return
        if k == 'r':
            if not shop_sys.can_refresh(ov['refreshes'], self.depth):
                ov['note'] = f'本层商店最多刷新 {shop_refresh_limit(self.depth)} 次, 已不能继续刷新。'
                return
            cost = shop_sys.refresh_cost(self.depth, ov['refreshes'])
            if self.player.gold >= cost:
                self.player.gold -= cost
                ov['refreshes'] += 1
                ov['stock'] = shop_sys.generate_stock(self.player, self.depth, self.rng)
                ov['note'] = (f'花费 {cost} 金币, 商品已刷新! '
                              f'(剩余 {shop_sys.refresh_remaining(ov["refreshes"], self.depth)} 次)')
            else:
                ov['note'] = f'金币不足! 刷新商品需要 {cost} 金币。'
            return
        if k == 'u':
            options = shop_sys.forge_options(self.player)
            if not options:
                ov['note'] = '没有可铸造升级的装备 (秘银/耀金/紫晶/神器可在商店铸造)。'
            else:
                self.overlay = {'type': OVERLAY_FORGE, 'options': options, 'note': ''}
            return
        if k == 's':
            if not self.player.bag_items:
                ov['note'] = '背包里没有可以出售的装备。'
            else:
                self.overlay = {'type': OVERLAY_SELL, 'note': ''}
            return
        slot = _digit_slot(k)
        if slot is not None:
            idx = slot
            if not (0 <= idx < len(ov['stock'])):
                ov['note'] = '没有这件商品。'
                return
            item = ov['stock'][idx]
            reason = shop_sys.purchase_block_reason(self.player, item)
            if reason:
                ov['note'] = reason
            elif item['kind'] == 'equipment' and (
                    self.player.equipment.get(item['item']['slot'])
                    or equip_sys.requirement_failure(self.player, item['item'])):
                self._open_compare(item['item'], source='shop', stock_item=item)
            elif (item['kind'] == 'skill' and item['sid'] not in self.player.skills
                  and progression.skill_slots_used(self.player) >= progression.skill_cap(self.player)):
                self._open_replace(item['sid'], source='shop', stock_item=item)
            else:
                ov['note'] = shop_sys.buy(self.player, item)
        else:
            ov['note'] = '数字键购买  u 铸造升级  s 出售背包装备  r 刷新  q 离开'

    # ---------- 装备对比 / 背包 / 出售 ----------

    def _open_compare(self, item, source, stock_item=None, bag_index=None, return_overlay=None):
        """打开装备对比面板 (与当前同部位装备比较, 决定是否换下)。"""
        old = self.player.equipment.get(item['slot'])
        self.overlay = {'type': OVERLAY_COMPARE, 'item': item, 'old': old, 'source': source,
                        'stock': stock_item, 'bag_index': bag_index,
                        'return_overlay': return_overlay, 'note': ''}

    def _pay_shop_item(self, stock_item):
        """购买确认时扣金币并把商品标记为已售出。"""
        p = self.player
        if p.gold < stock_item['price']:
            return False
        p.gold -= stock_item['price']
        stock_item['sold'] = True
        return True

    def _after_compare(self, ov):
        """对比结束: 商店购买回到商店面板, 其他 (如从属性面板替换) 回到来源面板或地图。"""
        if ov['source'] == 'shop':
            self.overlay = self.shop
            if self.shop is not None:
                self.shop['note'] = f'已购买 {ov["item"]["name"]}!'
        elif ov.get('return_overlay') is not None:
            self.overlay = ov['return_overlay']
        else:
            self.overlay = None

    def _back_to_bag(self, ov):
        """从背包来源的对比面板返回: 回到来源面板 (属性面板/背包)。"""
        if ov.get('return_overlay') is not None:
            self.overlay = ov['return_overlay']
        else:
            self.overlay = {'type': OVERLAY_BAG, 'page': 0, 'note': ''}

    def _handle_compare_key(self, k, raw_key, ov):
        p = self.player
        item = ov['item']
        old = ov['old']
        source = ov['source']
        if k in ('q', '\r', '\n') or raw_key == 'ESC':
            if source == 'shop':
                self.overlay = self.shop
                if self.shop is not None:
                    self.shop['note'] = '你放弃了购买。'
            elif source == 'bag':
                self._back_to_bag(ov)
            else:
                self.add_msg(f'你丢弃了 {equip_sys.full_name(item)}。', 'gray')
                self.overlay = None
            return
        if source == 'bag':
            if k == '1':
                fail = equip_sys.requirement_failure(p, item)
                if fail is not None:
                    ov['note'] = f'无法装备: {fail}'
                    return
                equipped = p.bag_remove_item(ov['bag_index'])
                old_eq = equip_sys.equip_item(p, equipped)
                if old_eq is not None:
                    p.bag_add_item(old_eq)
                msg = f'装备了 {equip_sys.full_name(item)}!'
                if old_eq is not None:
                    msg += f' {old_eq["name"]} 放回背包。'
                self.add_msg(msg, 'bright_cyan')
                self._back_to_bag(ov)
            elif k == 'x':
                p.bag_remove_item(ov['bag_index'])
                self.add_msg(f'丢弃了 {equip_sys.full_name(item)}。', 'gray')
                self._back_to_bag(ov)
            else:
                ov['note'] = '1 装备  x 丢弃  q 返回'
            return
        need_pay = source == 'shop'
        price = ov['stock']['price'] if need_pay else 0
        if k == '1':
            fail = equip_sys.requirement_failure(p, item)
            if fail is not None:
                ov['note'] = f'无法装备: {fail}'
                return
            if need_pay and p.gold < price:
                ov['note'] = f'金币不足! 需要 {price} 金币。'
                return
            if need_pay:
                self._pay_shop_item(ov['stock'])
            old_eq = equip_sys.equip_item(p, item)
            msg = f'装备了 {equip_sys.full_name(item)}!'
            if old_eq is not None:
                if p.bag_add_item(old_eq):
                    msg += f' 换下的 {old_eq["name"]} 放入背包。'
                else:
                    refund = equip_sys.sell_value(old_eq)
                    p.gold += refund
                    msg += f' 背包已满, 换下的 {old_eq["name"]} 卖出回收 {refund} 金币。'
            self.add_msg(msg, 'bright_cyan')
            self._after_compare(ov)
        elif k == '2':
            if need_pay and p.gold < price:
                ov['note'] = f'金币不足! 需要 {price} 金币。'
                return
            if not p.bag_add_item(item):
                ov['note'] = '背包已满! 可按 3 换上并卖出旧装备, 或按 q 放弃新装备。'
                return
            if need_pay:
                self._pay_shop_item(ov['stock'])
            self.add_msg(f'{equip_sys.full_name(item)} 放入背包 (未更换)。', 'bright_white')
            self._after_compare(ov)
        elif k == '3':
            fail = equip_sys.requirement_failure(p, item)
            if fail is not None:
                ov['note'] = f'无法装备: {fail}'
                return
            if need_pay and p.gold < price:
                ov['note'] = f'金币不足! 需要 {price} 金币。'
                return
            if need_pay:
                self._pay_shop_item(ov['stock'])
            old_eq = equip_sys.equip_item(p, item)
            msg = f'装备了 {equip_sys.full_name(item)}!'
            if old_eq is not None:
                refund = equip_sys.sell_value(old_eq)
                p.gold += refund
                msg += f' 卖出换下的 {old_eq["name"]} 回收 {refund} 金币。'
            self.add_msg(msg, 'bright_cyan')
            self._after_compare(ov)
        else:
            ov['note'] = '1 换上(旧的入背包)  2 不换(新的入背包)  3 换上并卖出旧装备  q 放弃'

    def _handle_bag_key(self, k, raw_key, ov):
        p = self.player
        if k in ('q', 'i', '\r', '\n') or raw_key == 'ESC':
            self._close_overlay()
            return
        if k == 's':
            self._open_sacrifice()
            return
        slot = _digit_slot(k)
        if slot is not None:
            if 0 <= slot < len(p.bag_items):
                self._open_compare(p.bag_items[slot], source='bag', bag_index=slot)
            else:
                ov['note'] = '没有这件装备。'
        else:
            ov['note'] = '数字键查看装备 (0 为第 10 件), q 关闭'

    def _handle_sell_key(self, k, raw_key, ov):
        p = self.player
        if k in ('q', 's', '\r', '\n') or raw_key == 'ESC':
            self.overlay = self.shop
            return
        slot = _digit_slot(k)
        if slot is not None:
            if 0 <= slot < len(p.bag_items):
                item = p.bag_items.pop(slot)
                gold = equip_sys.sell_value(item)
                p.gold += gold
                ov['note'] = f'卖出 {equip_sys.full_name(item)}, 获得 {gold} 金币!'
                if self.shop is not None:
                    self.shop['note'] = ov['note']
            else:
                ov['note'] = '没有这件装备。'
        else:
            ov['note'] = '数字键出售装备, q 返回商店。'

    # ---------- 神化-献祭 (消耗一件神器换取永久奖励) ----------

    def _owned_artifacts(self):
        """玩家拥有的神器 (已穿戴的在前, 然后背包中的)。"""
        p = self.player
        arts = [it for it in p.equipment.values() if equip_sys.is_artifact(it)]
        arts += [it for it in p.bag_items if equip_sys.is_artifact(it)]
        return arts

    def _sacrifice_skill_options(self):
        """可被神化-献祭升级的技能 (未满级、非本命被动/满层职业技能)。"""
        p = self.player
        return [sid for sid in p.skills
                if SKILLS[sid].get('cat') not in ('heart', 'capstone')
                and progression.skill_level(p, sid) < progression.max_skill_level(sid, p)]

    def _open_sacrifice(self):
        """打开神化-献祭面板 (从属性面板装备页 / 背包按 s)。"""
        arts = self._owned_artifacts()
        if not arts:
            if self.overlay is not None:
                self.overlay['note'] = '你没有可以神化-献祭的神器。'
            else:
                self.add_msg('你没有可以神化-献祭的神器。', 'gray')
            return
        self.overlay = {'type': OVERLAY_SACRIFICE, 'stage': 'item', 'picked': None, 'note': ''}

    def _handle_sacrifice_key(self, k, raw_key, ov):
        pages = max(1, ov.get('pages', 1))
        if k in ('d', 'n', 'RIGHT', 'DOWN') or k in ('a', 'p', 'LEFT', 'UP'):
            step = 1 if k in ('d', 'n', 'RIGHT', 'DOWN') else -1
            ov['page'] = (ov.get('page', 0) + step) % pages
            return
        if k in ('q', '\r', '\n') or raw_key == 'ESC':
            self._close_overlay()
            return
        if k == 'b' and ov['stage'] == 'skill':
            ov['stage'] = 'item'
            ov['picked'] = None
            ov['page'] = 0
            ov['note'] = '请重新选择要献祭的神器。'
            return
        slot = _digit_slot(k)
        if slot is None:
            ov['note'] = '按数字键选择 (0 为第 10 个), a/d 翻页, q 取消。'
            return
        if ov['stage'] == 'item':
            arts = self._owned_artifacts()
            if not (0 <= slot < len(arts)):
                ov['note'] = '没有这件神器。'
                return
            item = arts[slot]
            if not self._sacrifice_skill_options():
                self._do_sacrifice(item, None)
                return
            ov['picked'] = slot
            ov['stage'] = 'skill'
            ov['page'] = 0
            ov['note'] = f'已选择 {equip_sys.full_name(item)}, 请选择要升级的技能。'
            return
        skills = self._sacrifice_skill_options()
        if not (0 <= slot < len(skills)):
            ov['note'] = '没有这个技能。'
            return
        arts = self._owned_artifacts()
        picked = ov.get('picked')
        if picked is None or not (0 <= picked < len(arts)):
            self._close_overlay()
            return
        self._do_sacrifice(arts[picked], skills[slot])

    def _do_sacrifice(self, item, sid):
        """执行神化-献祭: 神器消失, 获得随机属性 / 永久全抗性与神力增幅 / 技能升级, 状态全满。"""
        p = self.player
        info = equip_sys.sacrifice_info(item)
        grade_label = equip_sys.artifact_grade_label(item)
        name = equip_sys.full_name(item)
        self.overlay = None
        equip_sys.remove_item(p, item)
        gains = equip_sys.grant_sacrifice_attrs(p, info['attr'], self.rng)
        p.mods['all_res'] = p.mods.get('all_res', 0) + info['res']
        p.mods['divine_amp'] = p.mods.get('divine_amp', 0) + info['amp']
        skill_txt = ''
        if sid:
            levels = 99 if info['skill_levels'] == 'max' else int(info['skill_levels'])
            for _ in range(levels):
                result, _sk = progression.upgrade_skill(p, sid)
                if result != 'upgraded':
                    break
            skill_txt = (f', 【{SKILLS[sid]["name"]}】升到 '
                         f'Lv.{progression.skill_level(p, sid)}/{progression.max_skill_level(sid, p)}')
        self._check_equipment_requirements()      # 卸下神器的属性词缀可能使其它装备不再满足需求
        p.hp = p.max_hp
        p.mp = p.max_mp
        gain_txt = ', '.join(f'{ATTR_LABELS.get(k, k)} +{v}' for k, v in gains.items()) or '无'
        self.add_msg(f'神化-献祭: 你献祭了{grade_label} {name}, 永久全抗性 +{info["res"]} / '
                     f'神力增幅 +{info["amp"]}, 随机属性 {gain_txt}{skill_txt}, 状态全满!',
                     'bright_magenta')

    def _handle_forge_key(self, k, raw_key, ov):
        if k in ('q', 'u') or raw_key == 'ESC' or k in ('\r', '\n'):
            self.overlay = self.shop
            return
        slot = _digit_slot(k)
        if slot is not None:
            if not (0 <= slot < len(ov['options'])):
                ov['note'] = '没有可升级的装备。'
                return
            item = ov['options'][slot]
            ok, msg = shop_sys.forge(self.player, item, self.depth)
            ov['note'] = msg
            ov['options'] = shop_sys.forge_options(self.player)
            if not ov['options'] and ok:
                ov['note'] = msg + ' 已没有可升级的装备。'
        else:
            ov['note'] = '按数字键铸造升级, q 返回商店。'

    # ---------- 拾取 ----------

    def _pick_up(self):
        p = self.player
        for it in [i for i in self.items if (i.x, i.y) == (p.x, p.y)]:
            payload = it.payload or {}
            if it.kind == 'portal':
                # 传送门不消失: 踩上去询问是否进入副本
                self._open_portal(payload.get('dungeon', ''))
                continue
            if it.kind in ('potion', 'mana', 'buff_potion'):
                cid = payload.get('cid') or it.kind
                label = CONSUMABLES.get(cid, {}).get('name', cid)
                if p.bag_add(cid, 1) == 0:
                    self.items.remove(it)
                    gold = shop_sys.potion_sell_value(cid, self.depth)
                    p.gold += gold
                    reason = (f'已达上限 ({POTION_STACK}/{POTION_STACK})'
                              if p.bag_count(cid) >= POTION_STACK else '背包已满')
                    self.add_msg(f'{label}{reason}, 这瓶折价卖出 +{gold} 金币。', 'yellow')
                    continue
                self.items.remove(it)
                color = 'bright_magenta' if it.kind != 'mana' else 'bright_blue'
                self.add_msg(f'你捡到一瓶{label} ({p.bag_count(cid)}/{POTION_STACK})。', color)
                continue
            if it.kind == 'elixir':
                self.items.remove(it)
                info = CONSUMABLES.get(payload.get('cid'), {})
                stat = payload.get('stat') or info.get('stat')
                value = payload.get('value') or info.get('value') or 0
                name = payload.get('name') or info.get('name', '属性药剂')
                if stat:
                    progression.apply_attribute_gain(p, stat, value)
                self.add_msg(f'你喝下{name}: 永久 {ATTR_LABELS.get(stat, stat)} +{value}!', 'bright_green')
                continue
            if it.kind == 'hidden_potion':
                self.items.remove(it)
                info = CONSUMABLES.get(payload.get('cid'), {})
                name = payload.get('name') or info.get('name', '隐藏药剂')
                for stat, value in info.get('stats', {}).items():
                    progression.apply_attribute_gain(p, stat, value)
                self.add_msg(f'你喝下{name}: {info.get("desc", "")}!', 'bright_yellow')
                continue
            self.items.remove(it)
            if it.kind == 'gold':
                p.gold += it.value
                self.add_msg(f'你捡到 {it.value} 枚金币。', 'yellow')
            elif it.kind == 'equip' and it.payload:
                item = it.payload
                if item['name'] in equip_sys.owned_names(p):
                    gold = equip_sys.sell_value(item)
                    p.gold += gold
                    self.add_msg(f'重复的 {item["name"]} 已折算为 {gold} 金币。', 'yellow')
                elif p.equipment.get(item['slot']) is None:
                    fail = equip_sys.requirement_failure(p, item)
                    if fail is None:
                        equip_sys.equip_item(p, item)
                        self.add_msg(f'装备了 {equip_sys.full_name(item)} ({equip_sys.mods_text(item)})!',
                                     'bright_cyan')
                    elif p.bag_add_item(item):
                        self.add_msg(f'{equip_sys.full_name(item)} 无法装备 ({fail}), 已放入背包。',
                                     'yellow')
                    else:
                        refund = equip_sys.sell_value(item)
                        p.gold += refund
                        self.add_msg(f'{equip_sys.full_name(item)} 无法装备 ({fail}) 且背包已满, '
                                     f'卖出回收 {refund} 金币。', 'yellow')
                else:
                    # 与当前装备对比, 由玩家决定是否换下
                    self._open_compare(item, source='pickup')

    # ---------- 怪物行动 ----------

    def _is_blocked(self, x, y):
        if not (0 <= x < MAP_W and 0 <= y < MAP_H):
            return True
        if self.grid[y][x] == WALL:
            return True
        if (x, y) == (self.player.x, self.player.y):
            return True
        if self.merchant and (x, y) == self.merchant:
            return True
        return any((m.x, m.y) == (x, y) for m in self.monsters)

    def monster_turn(self):
        for m in list(self.monsters):
            if self.status != 'running':
                break
            if m not in self.monsters:
                continue
            if m.dot_turns > 0:
                m.hp -= m.dot_dmg
                m.dot_turns -= 1
                self.add_msg(f'{m.name} 受到持续伤害 {m.dot_dmg} 点。', 'bright_green')
                if m.hp <= 0:
                    self._on_monster_killed(m)
                    continue
            if m.stun > 0:
                m.stun -= 1
                self.add_msg(f'{m.name} 被眩晕, 无法行动!', 'bright_cyan')
                self._tick_monster(m)
                continue
            if m.regen > 0 and m.hp < m.max_hp:
                heal = min(m.max_hp - m.hp, max(1, int(m.max_hp * m.regen / 100)))
                m.hp += heal
                self.add_msg(f'{m.name} 恢复了 {heal} 点生命。', 'bright_green')
            self._check_summons(m)
            p = self.player
            stealthed = p.mod('stealth') > 0      # 潜行中: 怪物无法发现你
            if stealthed and m.aggro:
                m.aggro = False
            dist = max(abs(m.x - p.x), abs(m.y - p.y))
            # 怪物视野 (索敌距离) 随层数提升; 遗失战场的首领的警戒范围 = 视野范围
            aggro_range = min(AGGRO_MAX, AGGRO_BASE + self.depth // AGGRO_DEPTH_STEP)
            if m.kind == 'hidden_boss':
                aggro_range = max(4, aggro_range - 3)
            if not m.aggro and not stealthed and dist <= aggro_range and self.has_los(m.x, m.y, p.x, p.y):
                m.aggro = True
                self._record_bestiary(m)
                self.add_msg(f'{m.name} 发现了你!', 'yellow')
            if not m.aggro:
                # 遗失战场的首领在出生点附近的区域内随机游荡 (警戒范围 = 视野范围);
                # 其他怪物较小概率原地附近游荡
                wander_chance = 0.6 if m.patrol_radius > 0 else 0.25
                if self.rng.random() < wander_chance:
                    self._monster_wander(m)
                self._tick_monster(m)
                continue
            # 领主 / Boss 的智能: 召集同族围攻, 或持续召唤援军 (消耗本回合)
            if self._monster_leader_act(m):
                self._tick_monster(m)
                continue
            if dist == 1:
                # 远程怪被贴身时会走位后撤 (消耗本回合, 不再攻击); 无法后撤则正常近身攻击
                if m.attack_range > 1 and self._monster_kite(m):
                    pass
                else:
                    self._monster_act(m)
            elif dist <= m.attack_range and self.has_los(m.x, m.y, p.x, p.y):
                self._monster_act(m)      # 远程攻击
            else:
                # 近战怪发现目标后加速包围: 已有同伴贴身缠斗时冲刺 (每回合最多 2 格);
                # 被领主/首领召集的怪也会冲刺
                engaged = any(o is not m and max(abs(o.x - p.x), abs(o.y - p.y)) <= 1
                              for o in self.monsters)
                steps = 1
                if (m.attack_range == 1 and engaged) or m.rallied > 0:
                    steps = MELEE_SPRINT_STEPS
                self._monster_chase(m, steps)
            self._tick_monster(m)

    def _tick_monster(self, m):
        for sid in list(m.cooldowns):
            if m.cooldowns[sid] > 0:
                m.cooldowns[sid] -= 1
        if m.summon_cd > 0:
            m.summon_cd -= 1
        if m.rallied > 0:
            m.rallied -= 1
        if m.kite_cd > 0:
            m.kite_cd -= 1
        if m.atk_buff_turns > 0:
            m.atk_buff_turns -= 1
            if m.atk_buff_turns == 0:
                m.atk_buff_pct = 0
        if m.debuffs:
            for d in m.debuffs:
                d['turns'] -= 1
            m.debuffs = [d for d in m.debuffs if d['turns'] > 0]

    def _monster_leader_act(self, m):
        """领主 / Boss 的智能: 召集本层同族怪物围攻, 或持续召唤援军。返回是否消耗了本回合。"""
        is_boss = m.kind in ('midboss', 'hidden_boss', 'final_boss')
        if m.grade != 'lord' and not is_boss:
            return False
        if m.cooldowns.get('rally', 0) <= 0:
            allies = [o for o in self.monsters
                      if o is not m and o.base_name == m.base_name and not o.aggro]
            if allies:
                for a in allies:
                    a.aggro = True
                    a.rallied = 3
                self.add_msg(f'{m.name} 发出号令, 召集了 {len(allies)} 个同族怪物围攻你!', 'bright_red')
                m.cooldowns['rally'] = RALLY_COOLDOWN
                return True
        if m.summon_cd <= 0:
            cap = SUMMON_CAP_BOSS if is_boss else SUMMON_CAP_LORD
            if m.summoned < cap:
                spawned = self._spawn_minions(m, 1)
                if spawned:
                    m.summoned += spawned
                    m.summon_cd = SUMMON_BOSS_COOLDOWN if is_boss else SUMMON_LORD_COOLDOWN
                    self.add_msg(f'{m.name} 持续召唤了援军 ({m.summoned}/{cap})!', 'bright_red')
                    return True
        return False

    def _monster_kite(self, m):
        """远程怪物被贴身后的走位: 后退到更远且有视线的空位 (保持至少 RANGED_KITE_DIST 格)。

        走位后进入 RANGED_KITE_COOLDOWN 回合冷却, 不能无限风筝。
        """
        p = self.player
        if m.kite_cd > 0 or self.rng.random() > RANGED_KITE_CHANCE:
            return False
        cur_d = max(abs(m.x - p.x), abs(m.y - p.y))
        best = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                nx, ny = m.x + dx, m.y + dy
                if self._is_blocked(nx, ny):
                    continue
                if self.grid[ny][nx] == HAZARD:
                    continue
                d = max(abs(nx - p.x), abs(ny - p.y))
                if d < RANGED_KITE_DIST or d <= cur_d:
                    continue
                if not self.has_los(nx, ny, p.x, p.y):
                    continue
                score = (d, self.rng.random())
                if best is None or score > best[0]:
                    best = (score, nx, ny)
        if best is None:
            return False
        m.x, m.y = best[1], best[2]
        m.kite_cd = RANGED_KITE_COOLDOWN
        return True

    def _check_summons(self, m):
        for s in m.summons:
            if s.get('done'):
                continue
            if m.hp <= m.max_hp * s['pct']:
                s['done'] = True
                spawned = self._spawn_minions(m, s['count'], templates=s.get('templates'))
                if spawned:
                    self.add_msg(f'{m.name} 召唤了 {spawned} 个援军!', 'bright_red')

    def _monster_act(self, m):
        """怪物行动 (相邻或远程): 优先使用冷却完毕的主动技能, 否则普通攻击。"""
        for ab in m.abilities:
            if m.cooldowns.get(ab['id'], 0) > 0:
                continue
            kind = ab.get('kind')
            if kind in ('heavy', 'poison'):
                m.cooldowns[ab['id']] = ab.get('cooldown', 3)
                self._monster_attack(m, mult=ab.get('mult', 1.0), skill_name=ab['name'], dot=ab.get('dot'))
                return
            if kind == 'drain':
                m.cooldowns[ab['id']] = ab.get('cooldown', 4)
                self._monster_attack(m, mult=ab.get('mult', 1.0), skill_name=ab['name'],
                                     drain=(ab.get('stat', 'strength'), ab.get('pct', 4)))
                return
            if kind == 'weaken':
                m.cooldowns[ab['id']] = ab.get('cooldown', 4)
                self._monster_attack(m, mult=ab.get('mult', 1.0), skill_name=ab['name'],
                                     weaken=(ab.get('key', 'atk_pct'), ab.get('pct', 25),
                                             ab.get('turns', 3)))
                return
            if kind == 'mana_burn':
                m.cooldowns[ab['id']] = ab.get('cooldown', 4)
                self._monster_attack(m, mult=ab.get('mult', 1.0), skill_name=ab['name'],
                                     mana_burn=ab.get('pct', 30))
                return
            if kind == 'heal' and m.hp < m.max_hp * 0.8:
                m.cooldowns[ab['id']] = ab.get('cooldown', 4)
                pct = ab.get('pct', 10) * (100 + m.divine_amp) / 100
                heal = min(m.max_hp - m.hp, max(1, int(m.max_hp * pct / 100)))
                m.hp += heal
                self.add_msg(f'{m.name} 使用【{ab["name"]}】, 恢复了 {heal} 点生命!', 'bright_green')
                return
            if kind == 'buff' and m.atk_buff_turns <= 0:
                m.cooldowns[ab['id']] = ab.get('cooldown', 5)
                amp = 1 + m.divine_amp / 100
                m.atk_buff_pct = int(round(ab.get('atk_pct', 25) * amp))
                m.atk_buff_turns = int(round(ab.get('turns', 3) * amp)) + 1
                self.add_msg(f'{m.name} 使用【{ab["name"]}】, 攻击力大幅提升!', 'yellow')
                return
        self._monster_attack(m)

    def _monster_chase(self, m, steps=1):
        """追击玩家: 每步优先缩短距离, 距离相同时优先选择周围同伴更少的格子 (包围而非扎堆)。"""
        p = self.player
        for _ in range(max(1, steps)):
            if max(abs(m.x - p.x), abs(m.y - p.y)) <= 1:
                break
            options = []
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nx, ny = m.x + dx, m.y + dy
                    if self._is_blocked(nx, ny):
                        continue
                    if self.grid[ny][nx] == HAZARD:
                        continue
                    d = max(abs(nx - p.x), abs(ny - p.y))
                    crowd = sum(1 for o in self.monsters
                                if o is not m and max(abs(o.x - nx), abs(o.y - ny)) <= 1)
                    options.append((d, crowd, self.rng.random(), nx, ny))
            if not options:
                break
            options.sort()
            _, _, _, nx, ny = options[0]
            m.x, m.y = nx, ny

    def _monster_wander(self, m):
        dirs = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx, dy) != (0, 0)]
        self.rng.shuffle(dirs)
        for dx, dy in dirs:
            nx, ny = m.x + dx, m.y + dy
            if self._is_blocked(nx, ny):
                continue
            if m.patrol_radius > 0 and max(abs(nx - m.home_x), abs(ny - m.home_y)) > m.patrol_radius:
                continue          # 只在自己的游荡区域内移动 (不会离开区域)
            m.x, m.y = nx, ny
            return

    def _monster_attack(self, m, mult=1.0, skill_name=None, dot=None, drain=None, weaken=None,
                        mana_burn=None):
        p = self.player
        if m.enrage_pct and not m.enraged and m.hp <= m.max_hp * m.enrage_pct:
            m.enraged = True
            enrage_pct = m.enrage_atk_pct * (100 + m.divine_amp) / 100
            m.atk = int(m.atk * (1 + enrage_pct / 100))
            self.add_msg(f'{m.name} 愤怒了! 攻击力大幅提升!', 'bright_red')
        self._record_bestiary(m)
        if combat.roll_dodge(max(0, p.dodge_chance - m.hit), self.rng):
            self.add_msg(f'你闪避了 {m.name} 的攻击!', 'bright_cyan')
            return
        dist = max(abs(m.x - p.x), abs(m.y - p.y))
        # 疾风 / 技能闪避: 概率闪避敌方的远程与技能攻击
        skill_dodge = p.mod('skill_dodge')
        if skill_dodge > 0 and (dist > 1 or skill_name):
            if self.rng.randint(1, 100) <= min(80, skill_dodge):
                self.add_msg(f'你的疾风身法闪避了 {m.name} 的攻击!', 'bright_cyan')
                return
        eff_atk = m.atk * (1 + m.atk_buff_pct / 100)
        crit = False
        # 神力增幅 (魔王/副本怪物) 提高判定几率; 玩家的全抗性降低落在自己身上的负面判定几率
        if m.crit > 0 and self.rng.randint(1, 100) <= self._neg_chance(min(60, m.crit + m.divine_amp)):
            crit = True
            mult *= 1.6
        dmg, mp_spent, absorbed = combat.monster_damage(
            int(eff_atk), p.df, self.rng, dmg_reduce=p.mod('dmg_reduce'),
            mana_shield=p.mod('mana_shield'), mp=p.mp, mult=mult, all_res=p.all_res())
        if m.divine_amp > 0:
            # 神力增幅: 所有伤害最后结算 +X%
            dmg = max(1, int(dmg * (100 + m.divine_amp) / 100))
        if p.mod('phys_immune') > 0:
            self.add_msg(f'元素化之躯免疫了 {m.name} 的物理攻击!', 'bright_cyan')
            return
        if absorbed > 0:
            p.mp -= mp_spent
            self.add_msg(f'魔力护盾吸收了 {absorbed} 点伤害。', 'bright_cyan')
        p.hp -= dmg
        mark = '暴击! ' if crit else ''
        far = '从远处' if dist > 1 else ''
        if skill_name:
            self.add_msg(f'{mark}{m.name} {far}使用【{skill_name}】攻击你, 造成 {dmg} 点伤害!', 'red')
        else:
            self.add_msg(f'{mark}{m.name} {far}攻击你, 造成 {dmg} 点伤害!', 'red')
        if m.lifesteal > 0 and dmg > 0 and m.hp < m.max_hp:
            heal = min(m.max_hp - m.hp, max(1, int(dmg * m.lifesteal / 100)))
            m.hp += heal
        death_src = f'{m.name} 的【{skill_name}】' if skill_name else m.name
        # 致死判定 (魔王之心 / 传奇之心): 被玩家全抗性降低几率
        if m.execute_chance > 0:
            kill_chance = self._neg_chance(m.execute_chance + m.divine_amp)
            if kill_chance > 0 and self.rng.randint(1, 100) <= kill_chance:
                self.add_msg(f'{m.name} 的致死判定生效了! ({kill_chance}% 概率)', 'bright_red')
                p.hp = 0
                if self._handle_player_death(death_src, f'你被 {m.name} 的致死判定击杀了……'):
                    return
        if self._handle_player_death(death_src):
            return
        if dot:
            p.dot_turns, p.dot_dmg = dot
            self.add_msg(f'你受到诅咒, 每回合损失 {dot[1]} 点生命!', 'red')
        if weaken:
            key, pct, turns = weaken
            self._apply_debuff(key, pct, turns)
            label = '防御' if key == 'df_pct' else '攻击'
            self.add_msg(f'你的{label}被削弱了 {pct}% ({turns} 回合)!', 'red')
        if drain:
            stat, pct = drain
            loss = self._drain_stat(stat, pct)
            if loss > 0:
                label = ATTR_LABELS.get(stat, stat)
                self.add_msg(f'你的{label}被永久降低了 {loss} 点!', 'red')
        if mana_burn and p.mp > 0:
            burn = max(1, int(p.mp * mana_burn / 100))
            p.mp = max(0, p.mp - burn)
            self.add_msg(f'你的法力被燃烧了 {burn} 点!', 'red')
        thorns = p.mod('thorns')
        if thorns > 0 and m in self.monsters:
            tdmg = combat.thorns_damage(p.atk, thorns, m.df)
            if m.all_res > 0:
                tdmg = max(1, int(tdmg * (100 - min(90, m.all_res)) / 100))
            tdmg = self._player_damage_amp(tdmg)
            m.hp -= tdmg
            self.add_msg(f'荆棘反弹对 {m.name} 造成 {tdmg} 点伤害!', 'bright_green')
            if m.hp <= 0:
                self._on_monster_killed(m)

    # ---------- 渲染入口 (兼容便捷调用) ----------

    def build_screen(self, end=None):
        from .ui.render import render_screen
        return render_screen(self, end)
