# -*- coding: utf-8 -*-
"""界面渲染: 主界面、覆盖面板 (转职/技能/商店) 与标题页。

所有函数只读取 Game 状态, 不修改游戏数据。
"""

from ..config import LOG_LINES, MAP_H, MAP_W, MAX_DEPTH, STAIRS, WALL
from ..data.classes import CLASSES
from ..data.skills import SKILLS
from ..systems import progression, shop as shop_sys
from .terminal import c
from .text import clip_text, display_width, strip_ansi, wrap_text

ITEM_STYLE = {
    'potion': ('!', 'magenta'),
    'mana': ('?', 'bright_blue'),
    'gold': ('$', 'yellow'),
    'sword': ('/', 'bright_cyan'),
    'armor': ('[', 'blue'),
}

BUFF_LABELS = {'atk_pct': '攻击', 'dmg_reduce': '减伤', 'atk': '攻击', 'df': '防御', 'crit': '暴击', 'dodge': '闪避'}


def _build_map_lines(game):
    p = game.player
    rows = [c('+' + '-' * MAP_W + '+', 'gray')]
    monster_at = {(m.x, m.y): m for m in game.monsters}
    item_at = {(it.x, it.y): it for it in game.items}
    for y in range(MAP_H):
        row = []
        for x in range(MAP_W):
            pos = (x, y)
            if pos == (p.x, p.y):
                row.append(c('@', 'bright_yellow', bold=True))
                continue
            if pos not in game.explored:
                row.append(' ')
                continue
            visible = pos in game.visible
            if visible and pos in monster_at:
                m = monster_at[pos]
                row.append(c(m.sym, m.color, bold=True))
            elif visible and pos in item_at:
                it = item_at[pos]
                sym, color = ITEM_STYLE[it.kind]
                row.append(c(sym, color, bold=True))
            elif visible and game.merchant and pos == game.merchant:
                row.append(c('&', 'bright_yellow', bold=True))
            else:
                tile = game.grid[y][x]
                if tile == WALL:
                    row.append(c('#', 'bright_blue', bold=True) if visible else c('#', 'gray'))
                elif tile == STAIRS:
                    row.append(c('>', 'bright_yellow', bold=True) if visible else c('>', 'gray'))
                else:
                    row.append(c('.', 'bright_white') if visible else c('.', 'gray'))
        rows.append(c('|', 'gray') + ''.join(row) + c('|', 'gray'))
    rows.append(c('+' + '-' * MAP_W + '+', 'gray'))
    return rows


def _panel_lines(content):
    """把面板内容放入边框内, 不足 MAP_H 行时补空行。"""
    body = content[:MAP_H]
    while len(body) < MAP_H:
        body.append('')
    rows = [c('+' + '-' * MAP_W + '+', 'gray')]
    for line in body:
        pad = max(0, MAP_W - 1 - display_width(strip_ansi(line)))
        rows.append(c('|', 'gray') + ' ' + line + ' ' * pad + c('|', 'gray'))
    rows.append(c('+' + '-' * MAP_W + '+', 'gray'))
    return rows


def _class_overlay_lines(ov):
    content = [
        c('* 转职! 请选择你的新职业 (按数字键)', 'bright_yellow', bold=True),
        '',
    ]
    for i, cid in enumerate(ov['options'], 1):
        cls = CLASSES[cid]
        content.append(c(f'  {i}. ', 'bright_white', bold=True) + c(cls['name'], cls['color'], bold=True)
                       + c(f' - {cls["desc"]}', 'white'))
        sk_names = ', '.join(SKILLS[s]['name'] for s in cls['skills'])
        content.append(c('     ' + clip_text('技能池: ' + sk_names, MAP_W - 8), 'gray'))
    content.append('')
    content.append(c('  ' + clip_text('转职后可选择该职业的一项技能, 可花金币重新随机', MAP_W - 4), 'gray'))
    if ov.get('note'):
        content.append(c('  ' + ov['note'], 'bright_red'))
    return _panel_lines(content)


def _skill_overlay_lines(ov, gold):
    cls = CLASSES[ov['cls']]
    content = [
        c(f'* {cls["name"]}: 选择一项技能   (按数字键, 金币: {gold})', 'bright_yellow', bold=True),
        '',
    ]
    for i, sid in enumerate(ov['options'], 1):
        sk = SKILLS[sid]
        if sk['type'] == 'active':
            head, color = f'  {i}. [主动] {sk["name"]} (法力 {sk["cost"]})', 'bright_cyan'
        else:
            head, color = f'  {i}. [被动] {sk["name"]}', 'bright_green'
        content.append(c(head, color, bold=True))
        for line in wrap_text(sk['desc'], MAP_W - 6):
            content.append('      ' + line)
    cost = progression.skill_reroll_cost(ov['rerolls'])
    content.append(c(f'  r. 花费 {cost} 金币重新随机 (已随机 {ov["rerolls"]} 次)', 'bright_white'))
    if ov.get('note'):
        content.append(c('  ' + ov['note'], 'bright_red'))
    return _panel_lines(content)


def _shop_overlay_lines(ov, gold, depth):
    content = [
        c(f'& 地牢商人   (按数字键购买, 金币: {gold})', 'bright_yellow', bold=True),
        '',
    ]
    for i, item in enumerate(ov['stock'], 1):
        if item.get('sold'):
            content.append(c(f'  {i}. {item["name"]}  [已售出]', 'gray'))
        else:
            content.append(c(f'  {i}. {item["name"]}', 'bright_white', bold=True)
                           + c(f'   {item["price"]} 金币', 'yellow', bold=True))
            for line in wrap_text(item['desc'], MAP_W - 6):
                content.append(c('      ' + line, 'gray'))
    cost = shop_sys.refresh_cost(depth, ov['refreshes'])
    content.append(c(f'  r. 刷新商品 ({cost} 金币)    q. 离开商店', 'bright_white'))
    if ov.get('note'):
        content.append(c('  ' + ov['note'], 'bright_green'))
    return _panel_lines(content)


def _build_overlay_lines(game):
    ov = game.overlay
    if ov['type'] == 'class':
        return _class_overlay_lines(ov)
    if ov['type'] == 'skill':
        return _skill_overlay_lines(ov, game.player.gold)
    return _shop_overlay_lines(ov, game.player.gold, game.depth)


def _status_lines(game):
    p = game.player
    ratio = p.hp / p.max_hp if p.max_hp > 0 else 0
    hp_color = 'bright_green' if ratio > 0.5 else ('yellow' if ratio > 0.25 else 'bright_red')
    cls_name, cls_color = (CLASSES[p.cls]['name'], CLASSES[p.cls]['color']) if p.cls else ('流浪者', 'gray')
    line1 = '  '.join([
        c(f'深度 {game.depth}/{MAX_DEPTH}', 'cyan', bold=True),
        c(f'Lv.{p.lvl}', 'bright_yellow', bold=True),
        c(cls_name, cls_color, bold=True),
        c(f'HP {p.hp}/{p.max_hp}', hp_color, bold=True),
        c(f'MP {p.mp}/{p.max_mp}', 'bright_blue' if p.mp > 0 else 'gray'),
    ])
    line2 = '  '.join([
        c(f'攻 {p.atk}', 'bright_white'),
        c(f'防 {p.df}', 'bright_white'),
        c(f'经验 {p.exp}/{p.exp_next}', 'bright_magenta'),
        c(f'金币 {p.gold}', 'yellow'),
        c(f'药水 {p.potions}', 'bright_green' if p.potions > 0 else 'gray'),
        c(f'蓝药 {p.mana_potions}', 'bright_blue' if p.mana_potions > 0 else 'gray'),
    ])
    return line1, line2, cls_name


def _skill_line(game):
    p = game.player
    actives = p.active_skills()
    sk_parts = []
    for i, sid in enumerate(actives, 1):
        sk = SKILLS[sid]
        color = 'bright_cyan' if p.mp >= sk['cost'] else 'gray'
        sk_parts.append(c(f'[{i}]{sk["name"]}({sk["cost"]})', color))
    line = '  '.join(sk_parts)
    passives = [SKILLS[sid]['name'] for sid in p.passive_skills()]
    if passives:
        line += ('  ' if line else '') + c('被动: ' + ', '.join(passives), 'bright_green')
    if p.buffs:
        buff_parts = [f'{BUFF_LABELS.get(b["key"], b["key"])}+{b["value"]}%({b["turns"]}回合)' for b in p.buffs]
        line += '  ' + c('状态: ' + ', '.join(buff_parts), 'bright_yellow')
    if not line:
        line = c('技能: 升到 5 级后转职并学习技能', 'gray')
    return line


def render_screen(game, end=None):
    """渲染完整游戏画面; end 为 'won' / 'dead' 时附加结算信息。"""
    p = game.player
    out = []
    line1, line2, cls_name = _status_lines(game)
    out.append(line1)
    out.append(line2)

    if game.overlay is not None:
        out.extend(_build_overlay_lines(game))
    else:
        out.extend(_build_map_lines(game))

    msgs = list(game.messages)
    for i in range(LOG_LINES):
        if i < len(msgs):
            text, color = msgs[i]
            out.append(' ' + c(text, color))
        else:
            out.append('')

    out.append(_skill_line(game))
    out.append(' ' + c('WASD 移动  1-5 技能  p 药水  m 蓝药  > 下楼  & 商人  q 退出', 'gray'))

    if end == 'won':
        out.append('')
        out.append(c('  ' + '=' * 46, 'bright_yellow'))
        out.append(c('    你击败了魔王, 赢得了胜利!', 'bright_yellow', bold=True))
        out.append(c('  ' + '=' * 46, 'bright_yellow'))
    elif end == 'dead':
        out.append('')
        out.append(c('  ' + '=' * 46, 'bright_red'))
        out.append(c(f'    你倒在了地牢第 {game.depth} 层……', 'bright_red', bold=True))
        out.append(c('  ' + '=' * 46, 'bright_red'))
    if end in ('won', 'dead'):
        out.append(c(f'  最终成绩: 等级 {p.lvl} {cls_name}  击杀 {p.kills}  金币 {p.gold}  深度 {game.depth}/{MAX_DEPTH}', 'bright_white'))
        out.append(' ' + c('按 r 重新开始, 按 q 退出', 'bright_green'))
    return '\n'.join(out)


def render_title():
    lines = [
        '',
        '  ' + c('肉鸽地牢 (Roguelike)', 'bright_yellow', bold=True),
        '  ' + c('=' * 40, 'gray'),
        '',
        '  目标: 深入 10 层地牢, 击败第 10 层的魔王!',
        '',
        '  移动: WASD / 方向键 / hjkl   (朝怪物移动 = 攻击)',
        '  技能: 1-5                   药水: p 治疗药水 / m 法力药水',
        '  商店: 撞向地牢商人 (&)       下楼: > 或 Enter',
        '  退出: q                     拾取: 走到物品上方自动拾取',
        '',
        '  升级: 普通等级随机提升两项属性; 5/10/15 级转职并学习技能,',
        '        技能选项不满意可以花金币重新随机 (r)',
        '  商店: 可购买技能 / 武器 / 药剂, 也能花金币刷新商品',
        '',
        '  图例: @ 你  & 商人  > 楼梯   r/b/g/x/s/o/G/w/T/d 怪物  D 魔王',
        '        ! 药水  ? 法力药水  $ 金币  / 武器  [ 护甲',
        '',
        '  ' + c('按任意键开始 (q 退出)', 'bright_green'),
    ]
    return '\n'.join(lines)
