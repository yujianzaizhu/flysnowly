# -*- coding: utf-8 -*-
"""Game: 游戏状态机与回合编排。

Game 只负责维护状态并把规则组合起来:
    - 关卡/视野: core.dungeon / core.fov
    - 战斗与数值: systems.combat
    - 成长与转职: systems.progression
    - 技能目标选择: systems.skills
    - 商店: systems.shop
    - 界面渲染: ui.render (通过 build_screen 委托)
"""

import random
from collections import deque

from .config import (FOV_RADIUS, LOG_LINES, MAP_H, MAP_W, STAIRS, WALL,
                     exp_for_level)
from .core.dungeon import generate_level
from .core.entities import Player
from .core.fov import compute_visible, has_los as _has_los
from .core.geometry import DIRS
from .data.classes import CLASSES
from .data.skills import SKILLS
from .systems import combat, progression, skills as skill_sys, shop as shop_sys

OVERLAY_CLASS = 'class'
OVERLAY_SKILL = 'skill'
OVERLAY_SHOP = 'shop'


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
        level = generate_level(self.rng, depth)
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
        else:
            self.add_msg('找到楼梯 (>) 继续深入。', 'gray')
        self.update_fov()

    def has_los(self, x0, y0, x1, y1):
        return _has_los(self.grid, x0, y0, x1, y1)

    def update_fov(self):
        p = self.player
        self.visible = compute_visible(self.grid, p.x, p.y, FOV_RADIUS)
        self.explored |= self.visible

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
        total, crit, healed = self._strike_monster(m, mult=1.0)
        mark = '暴击! ' if crit else ''
        self.add_msg(f'{mark}你攻击 {m.name}, 造成 {total} 点伤害。', 'bright_yellow' if crit else 'bright_white')
        if healed > 0:
            self.add_msg(f'你吸取了 {healed} 点生命。', 'bright_green')
        if m.hp <= 0:
            self._on_monster_killed(m)

    def _strike_monster(self, m, mult=1.0, bonus=0, spell=False, hits=1, drain=0, def_scale=0):
        """对单个怪物进行一次或多次攻击结算, 返回 (总伤害, 是否暴击, 吸血回复量)。"""
        p = self.player
        total = 0
        crit = False
        for _ in range(hits):
            if m.hp <= 0:
                break
            dmg, is_crit = combat.roll_hit(
                p.atk, m.df, self.rng, mult=mult, bonus=bonus + p.df * def_scale,
                spell_pct=p.mod('spell_pct') if spell else 0,
                execute=p.mod('execute'), target_low=m.hp * 100 <= m.max_hp * 30,
                crit=p.mod('crit'), crit_mult=p.mod('crit_mult'))
            crit = crit or is_crit
            m.hp -= dmg
            total += dmg
        healed = 0
        pct = drain + p.mod('lifesteal_hit')
        if total > 0 and pct > 0 and p.hp < p.max_hp:
            healed = min(max(1, int(total * pct / 100)), p.max_hp - p.hp)
            p.hp += healed
        return total, crit, healed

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
        else:
            self._gain_exp(m.xp)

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
        sk = progression.learn_skill(self.player, sid)
        if sk['type'] == 'passive':
            self.add_msg(f'你学会了被动技能【{sk["name"]}】: {sk["desc"]}', 'bright_green')
        else:
            self.add_msg(f'你学会了主动技能【{sk["name"]}】(按数字键使用, 法力 {sk["cost"]}): {sk["desc"]}', 'bright_cyan')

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
        p.mp -= sk['cost']
        self.add_msg(f'你使用了【{name}】!', 'bright_cyan')
        for bkey, bval, bturns in sk.get('buffs', ()):
            self._apply_buff(bkey, bval, bturns)
        if sk.get('heal_pct') or sk.get('heal'):
            healed = min(int(p.max_hp * sk.get('heal_pct', 0) / 100) + sk.get('heal', 0), p.max_hp - p.hp)
            if healed > 0:
                p.hp += healed
                self.add_msg(f'你回复了 {healed} 点生命。', 'bright_green')
        for m in targets:
            total, crit, healed = self._strike_monster(
                m, mult=sk.get('mult', 1.0), bonus=sk.get('bonus', 0), spell=sk.get('spell', False),
                hits=sk.get('hits', 1), drain=sk.get('drain', 0), def_scale=sk.get('def_scale', 0))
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
                m.dot_turns, m.dot_dmg = sk['dot']
                self.add_msg(f'{m.name} 陷入持续伤害!', 'bright_green')
        self._end_player_turn()

    def _end_player_turn(self):
        """玩家行动后的统一结算: 怪物行动 → 增益倒计时 → 回蓝/回血。"""
        if self.status == 'running':
            self.monster_turn()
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

    # ---------- 界面交互 (转职 / 技能选择 / 商店) ----------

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
                shop_sys.buy(self.player, item)
                ov['note'] = f'你购买了 {item["name"]}!'
        else:
            ov['note'] = '按数字键购买, r 刷新商品, q 离开。'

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
            elif it.kind == 'sword':
                p.mods['atk'] += it.value
                self.add_msg(f'你捡到一把利剑, 攻击 +{it.value}!', 'bright_cyan')
            elif it.kind == 'armor':
                p.mods['df'] += it.value
                self.add_msg(f'你捡到一件护甲, 防御 +{it.value}!', 'bright_blue')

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
                continue
            p = self.player
            dist = max(abs(m.x - p.x), abs(m.y - p.y))
            if not m.aggro and dist <= 8 and self.has_los(m.x, m.y, p.x, p.y):
                m.aggro = True
                self.add_msg(f'{m.name} 发现了你!', 'yellow')
            if not m.aggro:
                if self.rng.random() < 0.25:
                    self._monster_wander(m)
                continue
            if dist == 1:
                self._monster_attack(m)
            else:
                self._monster_chase(m)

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

    def _monster_attack(self, m):
        p = self.player
        if m.is_boss and not m.enraged and m.hp * 2 <= m.max_hp:
            m.enraged = True
            m.atk = int(m.atk * 1.35)
            self.add_msg(f'{m.name} 愤怒了! 攻击力大幅提升!', 'bright_red')
        if combat.roll_dodge(p.mod('dodge'), self.rng):
            self.add_msg(f'你闪避了 {m.name} 的攻击!', 'bright_cyan')
            return
        dmg, mp_spent, absorbed = combat.monster_damage(
            m.atk, p.df, self.rng, dmg_reduce=p.mod('dmg_reduce'),
            mana_shield=p.mod('mana_shield'), mp=p.mp)
        if absorbed > 0:
            p.mp -= mp_spent
            self.add_msg(f'魔力护盾吸收了 {absorbed} 点伤害。', 'bright_cyan')
        p.hp -= dmg
        self.add_msg(f'{m.name} 攻击你, 造成 {dmg} 点伤害!', 'red')
        if p.hp <= 0:
            p.hp = 0
            self.status = 'dead'
            self.add_msg(f'你被 {m.name} 击败了……', 'bright_red')
            return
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
