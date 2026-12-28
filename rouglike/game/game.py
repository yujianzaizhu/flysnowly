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

import random
from collections import deque

from .config import (FLOOR, FOV_RADIUS, HAZARD, HAZARD_DMG_PCT, LOG_LINES, MAP_H, MAP_W,
                     MAX_SKILLS, POTION_STACK, SKILL_CAT_LABELS, SKILLS_PER_PROMOTION, STAIRS,
                     WALL, exp_for_level)
from .core import dungeon
from .core.dungeon import generate_level
from .core.entities import Item, Player
from .core.fov import compute_visible, has_los as _has_los
from .core.geometry import DIRS
from .data.attributes import ATTR_LABELS, PROMOTION_FOV_PCT
from .data.classes import CLASS_LINEAGE, CLASSES
from .data.monsters import (AGGRO_BASE, AGGRO_DEPTH_STEP, AGGRO_MAX, GRADES, MONSTER_DEATHRATTLES,
                            MONSTER_SKILLS, display_color)
from .data.skills import DMG_LABELS, SKILLS
from .systems import combat, equipment as equip_sys, progression, skills as skill_sys, shop as shop_sys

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
RANGED_KEYS = ('~', '`')   # 远程普通攻击 (游侠 / 法师)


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
        self.new_level(1)

    # ---------- 关卡与视野 ----------

    def new_level(self, depth):
        self.depth = depth
        level = generate_level(self.rng, depth, owned_names=equip_sys.owned_names(self.player))
        self.grid = level.grid
        self.monsters = level.monsters
        self.items = level.items
        self.merchant = level.merchant
        self.merchant_seen = False
        self.shop = None  # 每层的商店库存独立, 进入该层后首次开店时生成
        self.explored = set()
        self.visible = set()

        p = self.player
        p.x, p.y = level.start
        p.revive_used = 0      # 每层重置套装复活次数
        p.debuffs = []
        self.messages.clear()
        self.add_msg(f'你来到了地牢第 {depth} 层, 这层有地牢商人 (&)。', 'cyan')
        if level.is_final:
            self.add_msg('空气中弥漫着邪恶的气息, 魔王就在这一层!', 'bright_red')
        elif level.mid_boss is not None:
            self.add_msg(f'本层有道中 boss【{level.mid_boss.name}】, 小心!', 'bright_red')
        else:
            self.add_msg('找到楼梯 (>) 继续深入。', 'gray')
        if level.hidden_boss is not None:
            self.add_msg('你感到本层隐藏着危险的气息……', 'bright_magenta')
        self.update_fov()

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
            if (m.x, m.y) in self.visible:
                self._record_bestiary(m)

    def _record_bestiary(self, m):
        """记录交手过的怪物信息 (图鉴按种族归类, 保留更强快照)。"""
        key = m.base_name or m.name
        skills = []
        seen = set()
        # 主动技能 (Boss 机制在 abilities 中) + 专属/种族技能, 均带效果说明
        for ab in list(m.abilities) + [{'id': m.species_skill}, {'id': m.race_skill}]:
            sid = ab.get('id')
            sk = MONSTER_SKILLS.get(sid)
            if not sk or sid in seen:
                continue
            seen.add(sid)
            skills.append({'name': sk['name'], 'type': '主动' if sk['type'] == 'active' else '被动',
                           'desc': sk['desc']})
        drop = SKILLS[m.drop_skill]['name'] if m.drop_skill else ''
        traits = []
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
                (m.regen, '再生', '每回合回复 {}% 最大生命')):
            if value:
                traits.append({'name': name, 'type': '特性', 'desc': desc.format(value)})
        skills = traits + skills
        kind_label = {'midboss': '道中boss', 'hidden_boss': '隐藏boss', 'final_boss': '最终boss'}.get(m.kind, '')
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
        p.hp = min(p.hp, p.max_hp)
        p.mp = min(p.mp, p.max_mp)
        return loss

    def _handle_player_death(self, source, text=None):
        """玩家生命 <= 0: 先尝试套装复活, 否则死亡; 返回是否真的死亡。"""
        p = self.player
        if p.hp > 0:
            return False
        if p.mod('revive_once') > p.revive_used:
            p.revive_used += 1
            p.hp = max(1, int(p.max_hp * 0.3))
            self.add_msg(f'暗影不灭! 你从死亡边缘归来, 回复 {p.hp} 点生命!', 'bright_magenta')
            return False
        p.hp = 0
        self.status = 'dead'
        self.add_msg(text or f'你被 {source} 击败了……', 'bright_red')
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
                    tiles += 1
            if tiles:
                self.add_msg(f'{m.name} 的【{name}】腐蚀了地面: {tiles} 格变成酸液!', 'yellow')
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
        if k == 'p':
            self._drink_potion(heal=True)
            return self.status
        if k == 'm':
            self._drink_potion(heal=False)
            return self.status
        if k in ('>', '\r', '\n'):
            if self.grid[p.y][p.x] == STAIRS:
                self.new_level(self.depth + 1)
            else:
                self.add_msg('这里没有楼梯。', 'gray')
            return self.status
        if k.isdigit() and k != '0':
            actives = p.active_skills()
            idx = int(k) - 1
            if 0 <= idx < len(actives):
                self._cast_skill(actives[idx])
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
        dmg = max(2, int(p.max_hp * HAZARD_DMG_PCT / 100))
        p.hp -= dmg
        self.grid[p.y][p.x] = FLOOR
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
                        hits=1, drain=0, def_scale=0, skill=False, ranged=False):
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

        def one_hit(mult_):
            nonlocal total, crit, dodged
            if m.hp <= 0:
                return
            dodge_chance = m.dodge + (m.ranged_dodge if ranged and distance > 1 else 0)
            if dodge_chance > 0 and self.rng.randint(1, 100) <= min(75, dodge_chance):
                dodged = True
                return
            if skill:
                crit_chance = p.mod('skill_crit') + (p.mod('spell_crit') if dmg_type == 'magic' else 0)
            else:
                crit_chance = p.crit_chance + (p.mod('spell_crit') if dmg_type == 'magic' else 0)
            resist = m.phys_res if dmg_type == 'physical' else (
                m.magic_res if dmg_type == 'magic' else 0)
            refract = m.phys_refract if dmg_type == 'physical' else (
                m.magic_refract if dmg_type == 'magic' else 0)
            dmg, is_crit = combat.roll_hit(
                attack_value, m.df, self.rng, mult=mult_, bonus=base_bonus, dmg_type=dmg_type,
                resist=resist, elem_res=m.elem_res if elemental else 0, elemental=elemental,
                refract=refract, distance=distance,
                execute=p.mod('execute'), target_low=m.hp * 100 <= m.max_hp * 30,
                crit=crit_chance, crit_mult=p.mod('crit_mult'), crit_res=m.crit_res)
            if m.dmg_reduce > 0:
                dmg = max(1, int(dmg * (100 - min(75, m.dmg_reduce)) / 100))
            crit = crit or is_crit
            m.hp -= dmg
            total += dmg

        for _ in range(hits):
            one_hit(mult)
        combo = p.mod('combo_chance')
        if total > 0 and combo > 0 and m.hp > 0 and self.rng.randint(1, 100) <= combo:
            self.add_msg(f'疾风连击! 你追加了一次攻击!', 'bright_green')
            one_hit(mult * 0.5)
        burn = p.mod('burn_chance')
        if total > 0 and burn > 0 and m.hp > 0 and self.rng.randint(1, 100) <= burn:
            turns, dmg = 3, max(1, int(p.atk * 0.15))
            m.dot_turns = max(m.dot_turns, turns)
            m.dot_dmg = max(m.dot_dmg, dmg)
            self.add_msg(f'炎龙灼烧! {m.name} 陷入灼烧 ({turns} 回合, 每回合 {dmg} 伤害)!', 'bright_red')
        stun_chance = p.mod('stun_chance')
        if total > 0 and stun_chance > 0 and m.hp > 0 and m.stun <= 0:
            if self.rng.randint(1, 100) <= stun_chance:
                m.stun = 1
                self.add_msg(f'不屈之心的力量震慑了 {m.name}, 眩晕 1 回合!', 'bright_cyan')
        healed = 0
        pct = drain + p.mod('lifesteal_hit')
        if total > 0 and pct > 0 and p.hp < p.max_hp:
            healed = min(max(1, int(total * pct / 100)), p.max_hp - p.hp)
            healed = combat.apply_heal_res(healed, m.heal_res)
            p.hp += healed
        # 魔法反射: 目标的反射抗性有概率把部分法术伤害反弹给施法者
        if (dmg_type == 'magic' and total > 0 and m.magic_reflect > 0 and m.hp > 0
                and self.rng.randint(1, 100) <= min(80, m.magic_reflect)):
            reflected = max(1, int(total * 0.3))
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
        self._roll_drops(m)
        self._gain_exp(m.xp)
        if self.status == 'running':
            self._trigger_deathrattle(m)

    def _roll_drops(self, m):
        """头领 / 领主 概率掉落装备、药水, 小概率掉落该怪物的种族技能; 所有掉落均有播报。"""
        if m.grade not in ('head', 'lord'):
            return
        p = self.player
        g = GRADES[m.grade]
        if self.rng.random() < g['drop_chance']:
            owned = equip_sys.owned_names(p) | {it.payload['name'] for it in self.items
                                                if it.kind == 'equip' and it.payload}
            item = equip_sys.generate_equipment(self.rng, self.depth, exclude_names=owned)
            if item is not None:
                self.items.append(Item(m.x, m.y, 'equip', 0, payload=item))
                self.add_msg(f'【掉落】{m.name} 掉落了 {equip_sys.full_name(item)}!', 'bright_cyan')
        if self.rng.random() < g.get('potion_chance', 0.0):
            kind = 'potion' if self.rng.random() < 0.65 else 'mana'
            self.items.append(Item(m.x, m.y, kind, 0))
            potion_name = '治疗药水' if kind == 'potion' else '法力药水'
            self.add_msg(f'【掉落】{m.name} 掉落了 {potion_name}!', 'bright_magenta')
        if m.drop_skill and self.rng.random() < g['skill_chance']:
            sk = SKILLS[m.drop_skill]
            if m.drop_skill in p.skills:
                result, _ = progression.learn_skill(p, m.drop_skill)
                if result == 'upgraded':
                    lvl = progression.skill_level(p, m.drop_skill)
                    self.add_msg(f'【掉落】{m.name} 的种族技能【{sk["name"]}】升到 Lv.{lvl}!',
                                 'bright_green')
                else:
                    gold = 20 + self.depth * 10
                    p.gold += gold
                    self.add_msg(f'【掉落】【{sk["name"]}】已满级, 折算为 {gold} 金币。', 'yellow')
            elif progression.skill_slots_used(p) < MAX_SKILLS:
                progression.learn_skill(p, m.drop_skill)
                self.add_msg(f'【掉落】{m.name} 掉落了种族技能【{sk["name"]}】! {sk["desc"]}', 'bright_green')
            else:
                gold = 20 + self.depth * 10
                p.gold += gold
                self.add_msg(f'【掉落】技能栏已满, 种族技能【{sk["name"]}】折算为 {gold} 金币。', 'yellow')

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
        self.overlay_queue.append({'type': OVERLAY_SKILL, 'cls': cid,
                                   'options': progression.roll_skill_options(p, cid, self.rng),
                                   'rerolls': 0, 'picks': SKILLS_PER_PROMOTION, 'note': ''})
        self._activate_next_overlay()

    # ---------- 技能选择 / 替换 ----------

    def _pick_skill(self, ov, sid):
        """在转职技能选择面板中选定一个技能 (技能栏已满时进入替换面板)。"""
        p = self.player
        if sid not in p.skills and progression.skill_slots_used(p) >= MAX_SKILLS:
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
        if k.isdigit():
            idx = int(k) - 1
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
        lvl = progression.skill_level(self.player, sid)
        cat = SKILL_CAT_LABELS.get(sk.get('cat', 'class'), '专属')
        if sk['type'] == 'passive':
            self.add_msg(f'学会了{cat}被动技能【{sk["name"]}】 Lv.{lvl}: {sk["desc"]}', 'bright_green')
        else:
            self.add_msg(f'学会了{cat}主动技能【{sk["name"]}】(法力 {sk["cost"]}): {sk["desc"]}', 'bright_cyan')

    # ---------- 主动技能 ----------

    def _apply_buff(self, key, value, turns):
        p = self.player
        for b in p.buffs:
            if b['key'] == key:
                b['value'] = max(b['value'], value)
                b['turns'] = max(b['turns'], turns + 1)
                return
        p.buffs.append({'key': key, 'value': value, 'turns': turns + 1})

    def _nearest_visible(self, max_range):
        return skill_sys.nearest_visible(self.player, self.monsters, self.visible, max_range)

    def _cast_skill(self, sid):
        p = self.player
        sk = SKILLS[sid]
        name = sk['name']
        if p.mp < sk['cost']:
            self.add_msg(f'法力不足, 【{name}】需要 {sk["cost"]} 点法力。', 'gray')
            return
        targets, error = skill_sys.select_targets(sk, p, self.monsters, self.visible, self.rng,
                                                  range_bonus=p.mod('skill_range'))
        if error:
            self.add_msg(error, 'gray')
            return
        lvl = progression.skill_level(p, sid)
        p.mp -= sk['cost']
        self.add_msg(f'你使用了【{name}】Lv.{lvl}!', 'bright_cyan')
        for bkey, bval, bturns in skill_sys.scale_buffs(sk.get('buffs', ()), lvl):
            self._apply_buff(bkey, bval, bturns)
        if sk.get('heal_pct') or sk.get('heal'):
            heal_pct = skill_sys.scale_int(sk.get('heal_pct', 0), lvl)
            heal_flat = skill_sys.scale_int(sk.get('heal', 0), lvl)
            healed = min(int(p.max_hp * heal_pct / 100) + heal_flat, p.max_hp - p.hp)
            if healed > 0:
                p.hp += healed
                self.add_msg(f'你回复了 {healed} 点生命。', 'bright_green')
        dmg_type = sk.get('dmg_type', 'physical')
        for m in targets:
            self._record_bestiary(m)
            skill_ranged = dmg_type == 'physical' and sk.get('kind') == 'nearest' and \
                max(abs(m.x - p.x), abs(m.y - p.y)) > 1
            total, crit, healed, dodged = self._strike_monster(
                m, mult=skill_sys.scale_mult(sk.get('mult', 1.0), lvl),
                bonus=skill_sys.scale_int(sk.get('bonus', 0), lvl),
                dmg_type=dmg_type, elemental=bool(sk.get('element')),
                hits=sk.get('hits', 1), drain=sk.get('drain', 0),
                def_scale=sk.get('def_scale', 0), skill=True, ranged=skill_ranged)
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
            if sk.get('stun'):
                m.stun = max(m.stun, sk['stun'])
                self.add_msg(f'{m.name} 被眩晕了!', 'bright_cyan')
            if sk.get('dot'):
                m.dot_turns, m.dot_dmg = skill_sys.scale_dot(sk['dot'], lvl)
                self.add_msg(f'{m.name} 陷入持续伤害!', 'bright_green')
        self._end_player_turn()

    def _end_player_turn(self):
        """玩家行动后的统一结算: 怪物行动 → 玩家持续伤害 → 增益倒计时 → 回蓝/回血。"""
        if self.status == 'running':
            self.monster_turn()
        if self.status != 'running':
            return
        self._tick_player_dot()
        if self.status != 'running':
            return
        p = self.player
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

    def _tick_player_dot(self):
        p = self.player
        if p.dot_turns > 0:
            p.hp -= p.dot_dmg
            p.dot_turns -= 1
            self.add_msg(f'你受到持续伤害 {p.dot_dmg} 点!', 'red')
            if p.hp <= 0:
                self._handle_player_death('持续伤害', '你被持续伤害击倒了……')

    # ---------- 界面交互 (转职 / 技能选择 / 商店 / 铸造 / 属性 / 图鉴) ----------

    def _handle_overlay(self, key):
        ov = self.overlay
        k = key if len(key) > 1 else key.lower()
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
                ov['note'] = f'按 1/2/3 选择技能 (还可学习 {ov["picks"]} 个), r 重新随机, q 跳过。'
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
        elif ov['type'] in (OVERLAY_CHARACTER, OVERLAY_BESTIARY):
            # 页数由渲染时计算并写回 overlay (ov['pages'])
            pages = max(1, ov.get('pages', 1))
            if k in ('q', 'c', 'b', '\r', '\n') or key == 'ESC':
                self._close_overlay()
            elif k in ('d', 'n', 'RIGHT', 'DOWN'):
                ov['page'] = (ov.get('page', 0) + 1) % pages
            elif k in ('a', 'p', 'LEFT', 'UP'):
                ov['page'] = (ov.get('page', 0) - 1) % pages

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
        if k == 'r':
            cost = shop_sys.refresh_cost(self.depth, ov['refreshes'])
            if self.player.gold >= cost:
                self.player.gold -= cost
                ov['refreshes'] += 1
                ov['stock'] = shop_sys.generate_stock(self.player, self.depth, self.rng)
                ov['note'] = f'花费 {cost} 金币, 商品已刷新!'
            else:
                ov['note'] = f'金币不足! 刷新商品需要 {cost} 金币。'
            return
        if k == 'u':
            options = shop_sys.forge_options(self.player)
            if not options:
                ov['note'] = '没有可铸造升级的装备 (史诗/传说/神器可在商店铸造)。'
            else:
                self.overlay = {'type': OVERLAY_FORGE, 'options': options, 'note': ''}
            return
        if k == 's':
            if not self.player.bag_items:
                ov['note'] = '背包里没有可以出售的装备。'
            else:
                self.overlay = {'type': OVERLAY_SELL, 'note': ''}
            return
        if k.isdigit():
            idx = int(k) - 1
            if not (0 <= idx < len(ov['stock'])):
                ov['note'] = '没有这件商品。'
                return
            item = ov['stock'][idx]
            reason = shop_sys.purchase_block_reason(self.player, item)
            if reason:
                ov['note'] = reason
            elif item['kind'] == 'equipment' and self.player.equipment.get(item['item']['slot']):
                self._open_compare(item['item'], source='shop', stock_item=item)
            elif (item['kind'] == 'skill' and item['sid'] not in self.player.skills
                  and progression.skill_slots_used(self.player) >= MAX_SKILLS):
                self._open_replace(item['sid'], source='shop', stock_item=item)
            else:
                ov['note'] = shop_sys.buy(self.player, item)
        else:
            ov['note'] = '数字键购买  u 铸造升级  s 出售背包装备  r 刷新  q 离开'

    # ---------- 装备对比 / 背包 / 出售 ----------

    def _open_compare(self, item, source, stock_item=None, bag_index=None):
        """打开装备对比面板 (与当前同部位装备比较, 决定是否换下)。"""
        old = self.player.equipment.get(item['slot'])
        self.overlay = {'type': OVERLAY_COMPARE, 'item': item, 'old': old, 'source': source,
                        'stock': stock_item, 'bag_index': bag_index, 'note': ''}

    def _pay_shop_item(self, stock_item):
        """购买确认时扣金币并把商品标记为已售出。"""
        p = self.player
        if p.gold < stock_item['price']:
            return False
        p.gold -= stock_item['price']
        stock_item['sold'] = True
        return True

    def _after_compare(self, ov):
        """对比结束: 商店购买回到商店面板, 其余回到地图。"""
        if ov['source'] == 'shop':
            self.overlay = self.shop
            if self.shop is not None:
                self.shop['note'] = f'已购买 {ov["item"]["name"]}!'
        else:
            self.overlay = None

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
                self.overlay = {'type': OVERLAY_BAG, 'page': 0, 'note': ''}
            else:
                self.add_msg(f'你丢弃了 {equip_sys.full_name(item)}。', 'gray')
                self.overlay = None
            return
        if source == 'bag':
            if k == '1':
                equipped = p.bag_remove_item(ov['bag_index'])
                old_eq = equip_sys.equip_item(p, equipped)
                if old_eq is not None:
                    p.bag_add_item(old_eq)
                msg = f'装备了 {equip_sys.full_name(item)}!'
                if old_eq is not None:
                    msg += f' {old_eq["name"]} 放回背包。'
                self.add_msg(msg, 'bright_cyan')
                self.overlay = {'type': OVERLAY_BAG, 'page': 0, 'note': ''}
            elif k == 'x':
                p.bag_remove_item(ov['bag_index'])
                self.add_msg(f'丢弃了 {equip_sys.full_name(item)}。', 'gray')
                self.overlay = {'type': OVERLAY_BAG, 'page': 0, 'note': ''}
            else:
                ov['note'] = '1 装备  x 丢弃  q 返回背包'
            return
        need_pay = source == 'shop'
        price = ov['stock']['price'] if need_pay else 0
        if k == '1':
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
        if k.isdigit():
            idx = int(k) - 1
            if 0 <= idx < len(p.bag_items):
                self._open_compare(p.bag_items[idx], source='bag', bag_index=idx)
            else:
                ov['note'] = '没有这件装备。'
        else:
            ov['note'] = '数字键查看装备, q 关闭'

    def _handle_sell_key(self, k, raw_key, ov):
        p = self.player
        if k in ('q', 's', '\r', '\n') or raw_key == 'ESC':
            self.overlay = self.shop
            return
        if k.isdigit():
            idx = int(k) - 1
            if 0 <= idx < len(p.bag_items):
                item = p.bag_items.pop(idx)
                gold = equip_sys.sell_value(item)
                p.gold += gold
                ov['note'] = f'卖出 {equip_sys.full_name(item)}, 获得 {gold} 金币!'
                if self.shop is not None:
                    self.shop['note'] = ov['note']
            else:
                ov['note'] = '没有这件装备。'
        else:
            ov['note'] = '数字键出售装备, q 返回商店。'

    def _handle_forge_key(self, k, raw_key, ov):
        if k in ('q', 'u') or raw_key == 'ESC' or k in ('\r', '\n'):
            self.overlay = self.shop
            return
        if k.isdigit():
            idx = int(k) - 1
            if not (0 <= idx < len(ov['options'])):
                ov['note'] = '没有可升级的装备。'
                return
            item = ov['options'][idx]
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
            if it.kind in ('potion', 'mana'):
                stack = 'potion' if it.kind == 'potion' else 'mana'
                label = '治疗药水' if it.kind == 'potion' else '法力药水'
                if p.bag_add(stack, 1) == 0:
                    self.add_msg(f'背包放不下{label}了 (每种药水占 1 格, 每格最多 {POTION_STACK} 个)。',
                                 'gray')
                    continue
                self.items.remove(it)
                self.add_msg(f'你捡到一瓶{label} ({p.bag_count(stack)}/{POTION_STACK})。',
                             'bright_magenta' if stack == 'potion' else 'bright_blue')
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
                    equip_sys.equip_item(p, item)
                    self.add_msg(f'装备了 {equip_sys.full_name(item)} ({equip_sys.mods_text(item)})!',
                                 'bright_cyan')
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
            dist = max(abs(m.x - p.x), abs(m.y - p.y))
            # 怪物视野 (索敌距离) 随层数提升
            aggro_range = min(AGGRO_MAX, AGGRO_BASE + self.depth // AGGRO_DEPTH_STEP)
            if m.kind == 'hidden_boss':
                aggro_range = max(4, aggro_range - 3)
            if not m.aggro and dist <= aggro_range and self.has_los(m.x, m.y, p.x, p.y):
                m.aggro = True
                self._record_bestiary(m)
                self.add_msg(f'{m.name} 发现了你!', 'yellow')
            if not m.aggro:
                if self.rng.random() < 0.25:
                    self._monster_wander(m)
                self._tick_monster(m)
                continue
            if dist == 1:
                self._monster_act(m)
            elif dist <= m.attack_range and self.has_los(m.x, m.y, p.x, p.y):
                self._monster_act(m)      # 远程攻击
            else:
                self._monster_chase(m)
            self._tick_monster(m)

    def _tick_monster(self, m):
        for sid in list(m.cooldowns):
            if m.cooldowns[sid] > 0:
                m.cooldowns[sid] -= 1
        if m.atk_buff_turns > 0:
            m.atk_buff_turns -= 1
            if m.atk_buff_turns == 0:
                m.atk_buff_pct = 0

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
                heal = min(m.max_hp - m.hp, max(1, int(m.max_hp * ab.get('pct', 10) / 100)))
                m.hp += heal
                self.add_msg(f'{m.name} 使用【{ab["name"]}】, 恢复了 {heal} 点生命!', 'bright_green')
                return
            if kind == 'buff' and m.atk_buff_turns <= 0:
                m.cooldowns[ab['id']] = ab.get('cooldown', 5)
                m.atk_buff_pct = ab.get('atk_pct', 25)
                m.atk_buff_turns = ab.get('turns', 3) + 1
                self.add_msg(f'{m.name} 使用【{ab["name"]}】, 攻击力大幅提升!', 'yellow')
                return
        self._monster_attack(m)

    def _monster_chase(self, m):
        p = self.player
        options = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                nx, ny = m.x + dx, m.y + dy
                if self._is_blocked(nx, ny):
                    continue
                d = max(abs(nx - p.x), abs(ny - p.y))
                options.append((d, self.rng.random(), nx, ny))
        if options:
            options.sort()
            _, _, nx, ny = options[0]
            m.x, m.y = nx, ny

    def _monster_wander(self, m):
        dirs = [(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx, dy) != (0, 0)]
        self.rng.shuffle(dirs)
        for dx, dy in dirs:
            nx, ny = m.x + dx, m.y + dy
            if not self._is_blocked(nx, ny):
                m.x, m.y = nx, ny
                return

    def _monster_attack(self, m, mult=1.0, skill_name=None, dot=None, drain=None, weaken=None,
                        mana_burn=None):
        p = self.player
        if m.enrage_pct and not m.enraged and m.hp <= m.max_hp * m.enrage_pct:
            m.enraged = True
            m.atk = int(m.atk * (1 + m.enrage_atk_pct / 100))
            self.add_msg(f'{m.name} 愤怒了! 攻击力大幅提升!', 'bright_red')
        self._record_bestiary(m)
        if combat.roll_dodge(p.mod('dodge'), self.rng):
            self.add_msg(f'你闪避了 {m.name} 的攻击!', 'bright_cyan')
            return
        eff_atk = m.atk * (1 + m.atk_buff_pct / 100)
        crit = False
        if m.crit > 0 and self.rng.randint(1, 100) <= min(60, m.crit):
            crit = True
            mult *= 1.6
        dist = max(abs(m.x - p.x), abs(m.y - p.y))
        dmg, mp_spent, absorbed = combat.monster_damage(
            int(eff_atk), p.df, self.rng, dmg_reduce=p.mod('dmg_reduce'),
            mana_shield=p.mod('mana_shield'), mp=p.mp, mult=mult)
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
        if self._handle_player_death(m.name):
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
            m.hp -= tdmg
            self.add_msg(f'荆棘反弹对 {m.name} 造成 {tdmg} 点伤害!', 'bright_green')
            if m.hp <= 0:
                self._on_monster_killed(m)

    # ---------- 渲染入口 (兼容便捷调用) ----------

    def build_screen(self, end=None):
        from .ui.render import render_screen
        return render_screen(self, end)
