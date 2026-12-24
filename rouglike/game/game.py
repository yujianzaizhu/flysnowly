# -*- coding: utf-8 -*-
"""Game: 游戏状态机与回合编排。

Game 只负责维护状态并把规则组合起来:
    - 关卡/视野: core.dungeon / core.fov
    - 战斗与数值: systems.combat
    - 装备: systems.equipment
    - 成长与转职/技能等级: systems.progression
    - 技能目标选择与缩放: systems.skills
    - 商店/铸造: systems.shop
    - 界面渲染: ui.render (通过 build_screen 委托)
"""

import random
from collections import deque

from .config import (FOV_RADIUS, LOG_LINES, MAP_H, MAP_W, MAX_SKILLS,
                     SKILL_CAT_LABELS, STAIRS, WALL, exp_for_level)
from .core import dungeon
from .core.dungeon import generate_level
from .core.entities import Item, Player
from .core.fov import compute_visible, has_los as _has_los
from .core.geometry import DIRS
from .data.classes import CLASSES
from .data.monsters import GRADES, MONSTER_SKILLS, display_color
from .data.skills import SKILLS
from .systems import combat, equipment as equip_sys, progression, skills as skill_sys, shop as shop_sys

OVERLAY_CLASS = 'class'
OVERLAY_SKILL = 'skill'
OVERLAY_SHOP = 'shop'
OVERLAY_FORGE = 'forge'
OVERLAY_CHARACTER = 'character'
OVERLAY_BESTIARY = 'bestiary'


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
        self.shop = None  # 每层的商店库存独立, 进入该层后首次开店时生成
        self.explored = set()
        self.visible = set()

        p = self.player
        p.x, p.y = level.start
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
        self.visible = compute_visible(self.grid, p.x, p.y, FOV_RADIUS)
        self.explored |= self.visible
        for m in self.monsters:
            if (m.x, m.y) in self.visible:
                self._record_bestiary(m)

    def _record_bestiary(self, m):
        """记录交手过的怪物信息 (图鉴按种族归类, 保留更强的快照)。"""
        key = m.base_name or m.name
        skills = []
        for sid in (m.species_skill, m.race_skill):
            sk = MONSTER_SKILLS.get(sid)
            if sk:
                skills.append(f'{sk["name"]}({"主动" if sk["type"] == "active" else "被动"})')
        drop = SKILLS[m.drop_skill]['name'] if m.drop_skill else ''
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

    def step(self, key):
        """处理一次按键输入, 返回当前游戏状态。"""
        if self.status != 'running' or not key:
            return self.status
        if self.overlay is not None:
            self._handle_overlay(key)
            return self.status
        k = key if len(key) > 1 else key.lower()
        if k in ('q', '\x03'):
            self.status = 'quit'
            return self.status
        p = self.player
        if k == 'c':
            self.overlay = {'type': OVERLAY_CHARACTER, 'page': 0}
            return self.status
        if k == 'b':
            self.overlay = {'type': OVERLAY_BESTIARY, 'page': 0}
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
            self._pick_up()
            self.update_fov()
        else:
            return
        self._end_player_turn()

    # ---------- 玩家攻击与击杀 ----------

    def _player_attack(self, m):
        self._record_bestiary(m)
        total, crit, healed, dodged = self._strike_monster(m, mult=1.0)
        if dodged and total == 0:
            self.add_msg(f'{m.name} 闪避了你的攻击!', 'gray')
        else:
            mark = '暴击! ' if crit else ''
            self.add_msg(f'{mark}你攻击 {m.name}, 造成 {total} 点伤害。', 'bright_yellow' if crit else 'bright_white')
        if healed > 0:
            self.add_msg(f'你吸取了 {healed} 点生命。', 'bright_green')
        if m.hp <= 0:
            self._on_monster_killed(m)

    def _strike_monster(self, m, mult=1.0, bonus=0, spell=False, hits=1, drain=0, def_scale=0):
        """对单个怪物进行一次或多次攻击结算。

        返回 (总伤害, 是否暴击, 吸血回复量, 是否出现闪避)。
        """
        p = self.player
        total = 0
        crit = False
        dodged = False
        for _ in range(hits):
            if m.hp <= 0:
                break
            if m.dodge > 0 and self.rng.randint(1, 100) <= min(60, m.dodge):
                dodged = True
                continue
            dmg, is_crit = combat.roll_hit(
                p.atk, m.df, self.rng, mult=mult, bonus=bonus + p.df * def_scale,
                spell_pct=p.mod('spell_pct') if spell else 0,
                execute=p.mod('execute'), target_low=m.hp * 100 <= m.max_hp * 30,
                crit=p.mod('crit'), crit_mult=p.mod('crit_mult'))
            if m.dmg_reduce > 0:
                dmg = max(1, int(dmg * (100 - min(75, m.dmg_reduce)) / 100))
            crit = crit or is_crit
            m.hp -= dmg
            total += dmg
        healed = 0
        pct = drain + p.mod('lifesteal_hit')
        if total > 0 and pct > 0 and p.hp < p.max_hp:
            healed = min(max(1, int(total * pct / 100)), p.max_hp - p.hp)
            p.hp += healed
        return total, crit, healed, dodged

    def _on_monster_killed(self, m):
        if m in self.monsters:
            self.monsters.remove(m)
        p = self.player
        p.kills += 1
        p.gold += m.gold
        self.add_msg(f'{m.name} 被击败了! +{m.xp} 经验, +{m.gold} 金币。', 'bright_green')
        lk = p.mod('lifesteal_kill')
        if lk > 0 and p.hp < p.max_hp:
            healed = min(max(1, int(p.max_hp * lk / 100)), p.max_hp - p.hp)
            p.hp += healed
            self.add_msg(f'嗜血回复了 {healed} 点生命。', 'bright_green')
        if m.is_boss:
            self.add_msg('你击败了魔王, 地牢重获和平!', 'bright_yellow')
            self.status = 'won'
            return
        self._roll_drops(m)
        self._gain_exp(m.xp)

    def _roll_drops(self, m):
        """头领 / 领主 概率掉落装备, 小概率掉落该怪物的种族技能。"""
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
                self.add_msg(f'{m.name} 掉落了 {equip_sys.full_name(item)}!', 'bright_cyan')
        if m.drop_skill and self.rng.random() < g['skill_chance']:
            sk = SKILLS[m.drop_skill]
            if m.drop_skill in p.skills:
                result, _ = progression.learn_skill(p, m.drop_skill)
                if result == 'upgraded':
                    lvl = progression.skill_level(p, m.drop_skill)
                    self.add_msg(f'{m.name} 掉落了种族技能【{sk["name"]}】, 升到 Lv.{lvl}!', 'bright_green')
                else:
                    gold = 20 + self.depth * 10
                    p.gold += gold
                    self.add_msg(f'【{sk["name"]}】已满级, 折算为 {gold} 金币。', 'yellow')
            elif len(p.skills) < MAX_SKILLS:
                progression.learn_skill(p, m.drop_skill)
                self.add_msg(f'{m.name} 掉落了种族技能【{sk["name"]}】! {sk["desc"]}', 'bright_green')
            else:
                gold = 20 + self.depth * 10
                p.gold += gold
                self.add_msg(f'技能栏已满, 种族技能【{sk["name"]}】折算为 {gold} 金币。', 'yellow')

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
        p.cls = cid
        cls = CLASSES[cid]
        self.add_msg(f'你转职成为了【{cls["name"]}】! {cls["desc"]}', cls['color'])
        self.overlay_queue.append({'type': OVERLAY_SKILL, 'cls': cid,
                                   'options': progression.roll_skill_options(p, cid, self.rng),
                                   'rerolls': 0, 'note': ''})
        self._activate_next_overlay()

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
        targets, error = skill_sys.select_targets(sk, p, self.monsters, self.visible, self.rng)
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
        for m in targets:
            self._record_bestiary(m)
            total, crit, healed, dodged = self._strike_monster(
                m, mult=skill_sys.scale_mult(sk.get('mult', 1.0), lvl),
                bonus=skill_sys.scale_int(sk.get('bonus', 0), lvl),
                spell=sk.get('spell', False), hits=sk.get('hits', 1), drain=sk.get('drain', 0),
                def_scale=sk.get('def_scale', 0))
            if dodged and total == 0:
                self.add_msg(f'{m.name} 闪避了【{name}】!', 'gray')
            else:
                mark = '暴击! ' if crit else ''
                self.add_msg(f'{mark}{name} 对 {m.name} 造成 {total} 点伤害。', 'bright_yellow' if crit else 'bright_white')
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
        regen = p.mod('mp_regen')
        if regen and p.mp < p.max_mp:
            p.mp = min(p.max_mp, p.mp + regen)
        hp_regen = p.mod('hp_regen')
        if hp_regen and p.hp < p.max_hp:
            p.hp = min(p.max_hp, p.hp + hp_regen)

    def _tick_player_dot(self):
        p = self.player
        if p.dot_turns > 0:
            p.hp -= p.dot_dmg
            p.dot_turns -= 1
            self.add_msg(f'你受到持续伤害 {p.dot_dmg} 点!', 'red')
            if p.hp <= 0:
                p.hp = 0
                self.status = 'dead'
                self.add_msg('你被持续伤害击倒了……', 'bright_red')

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
            if not ov['options']:
                self._close_overlay()
                return
            if k.isdigit() and 1 <= int(k) <= len(ov['options']):
                sid = ov['options'][int(k) - 1]
                self._learn_skill(sid)
                self._close_overlay()
            elif k == 'r':
                self._reroll_skill_options(ov)
            else:
                ov['note'] = '按 1/2/3 选择技能, 按 r 重新随机。'
        elif ov['type'] == OVERLAY_SHOP:
            self._handle_shop_key(k, key, ov)
        elif ov['type'] == OVERLAY_FORGE:
            self._handle_forge_key(k, key, ov)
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
        if k.isdigit():
            idx = int(k) - 1
            if not (0 <= idx < len(ov['stock'])):
                ov['note'] = '没有这件商品。'
                return
            item = ov['stock'][idx]
            reason = shop_sys.purchase_block_reason(self.player, item)
            if reason:
                ov['note'] = reason
            else:
                ov['note'] = shop_sys.buy(self.player, item)
        else:
            ov['note'] = '数字键购买  u 铸造升级  r 刷新  q 离开'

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
            self.items.remove(it)
            if it.kind == 'potion':
                p.potions += 1
                self.add_msg('你捡到一瓶治疗药水 (按 p 使用)。', 'bright_magenta')
            elif it.kind == 'mana':
                p.mana_potions += 1
                self.add_msg('你捡到一瓶法力药水 (按 m 使用)。', 'bright_blue')
            elif it.kind == 'gold':
                p.gold += it.value
                self.add_msg(f'你捡到 {it.value} 枚金币。', 'yellow')
            elif it.kind == 'equip' and it.payload:
                item = it.payload
                if item['name'] in equip_sys.owned_names(p):
                    gold = max(1, equip_sys.price_of(item, self.depth) // 2)
                    p.gold += gold
                    self.add_msg(f'重复的 {item["name"]} 已折算为 {gold} 金币。', 'yellow')
                else:
                    old = equip_sys.equip_item(p, item)
                    if old is not None:
                        self.add_msg(f'装备了 {equip_sys.full_name(item)}, 替换了 {old["name"]}!', 'bright_cyan')
                    else:
                        self.add_msg(f'装备了 {equip_sys.full_name(item)} ({equip_sys.mods_text(item)})!', 'bright_cyan')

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
            aggro_range = 5 if m.kind == 'hidden_boss' else 8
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
                spawned = 0
                for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (1, -1), (-1, 1), (1, 1)):
                    if spawned >= s['count']:
                        break
                    nx, ny = m.x + dx, m.y + dy
                    if 0 <= nx < MAP_W and 0 <= ny < MAP_H and not self._is_blocked(nx, ny):
                        tpl_name = s['templates'][spawned % len(s['templates'])]
                        minion = dungeon.spawn_summon(self.rng, tpl_name, self.depth, nx, ny)
                        minion.aggro = True
                        self.monsters.append(minion)
                        spawned += 1
                if spawned:
                    self.add_msg(f'{m.name} 召唤了 {spawned} 个援军!', 'bright_red')

    def _monster_act(self, m):
        """怪物相邻时的行动: 优先使用冷却完毕的主动技能, 否则普通攻击。"""
        for ab in m.abilities:
            if m.cooldowns.get(ab['id'], 0) > 0:
                continue
            kind = ab.get('kind')
            if kind in ('heavy', 'poison'):
                m.cooldowns[ab['id']] = ab.get('cooldown', 3)
                self._monster_attack(m, mult=ab.get('mult', 1.0), skill_name=ab['name'], dot=ab.get('dot'))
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

    def _monster_attack(self, m, mult=1.0, skill_name=None, dot=None):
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
        dmg, mp_spent, absorbed = combat.monster_damage(
            int(eff_atk), p.df, self.rng, dmg_reduce=p.mod('dmg_reduce'),
            mana_shield=p.mod('mana_shield'), mp=p.mp, mult=mult)
        if absorbed > 0:
            p.mp -= mp_spent
            self.add_msg(f'魔力护盾吸收了 {absorbed} 点伤害。', 'bright_cyan')
        p.hp -= dmg
        mark = '暴击! ' if crit else ''
        if skill_name:
            self.add_msg(f'{mark}{m.name} 使用【{skill_name}】攻击你, 造成 {dmg} 点伤害!', 'red')
        else:
            self.add_msg(f'{mark}{m.name} 攻击你, 造成 {dmg} 点伤害!', 'red')
        if m.lifesteal > 0 and dmg > 0 and m.hp < m.max_hp:
            heal = min(m.max_hp - m.hp, max(1, int(dmg * m.lifesteal / 100)))
            m.hp += heal
        if p.hp <= 0:
            p.hp = 0
            self.status = 'dead'
            self.add_msg(f'你被 {m.name} 击败了……', 'bright_red')
            return
        if dot:
            p.dot_turns, p.dot_dmg = dot
            self.add_msg(f'你受到诅咒, 每回合损失 {dot[1]} 点生命!', 'red')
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
