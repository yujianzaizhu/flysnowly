# -*- coding: utf-8 -*-
"""界面渲染: 主界面、覆盖面板 (转职/技能/商店/铸造/属性/图鉴) 与标题页。

所有函数只读取 Game 状态, 不修改游戏数据 (仅在渲染覆盖面板时把分页信息
(页数/当前页) 写回 overlay, 供按键翻页使用)。
"""

import unicodedata

from ..config import (BESTIARY_PAGE_SIZE, LOG_LINES, MAP_H, MAP_W, MAX_DEPTH, SKILL_CAT_LABELS,
                      STAIRS, WALL)
from ..data.classes import CLASSES
from ..data.equipment import SLOTS
from ..data.monsters import display_color
from ..data.skills import SKILLS
from ..systems import equipment as equip_sys, progression, shop as shop_sys
from .terminal import c
from .text import clip_text, display_width, strip_ansi, wrap_text

ITEM_STYLE = {
    'potion': ('!', 'magenta'),
    'mana': ('?', 'bright_blue'),
    'gold': ('$', 'yellow'),
    'equip': ('/', 'bright_cyan'),
}

BUFF_LABELS = {'atk_pct': '攻击', 'dmg_reduce': '减伤', 'atk': '攻击', 'df': '防御', 'crit': '暴击', 'dodge': '闪避'}

BAR_WIDTH = 10


def _bar(cur, mx, width=BAR_WIDTH):
    """生成进度条 (█ 已填充, ░ 空缺)。"""
    ratio = 0.0 if mx <= 0 else max(0.0, min(1.0, cur / mx))
    filled = int(round(ratio * width))
    return '█' * filled + '░' * (width - filled)


def _hp_color(p):
    ratio = p.hp / p.max_hp if p.max_hp > 0 else 0
    return 'bright_green' if ratio > 0.5 else ('yellow' if ratio > 0.25 else 'bright_red')


def _mp_color(p):
    return 'bright_blue' if p.mp > 0 else 'gray'


def _bar_line(p, width=BAR_WIDTH, gap='  '):
    """血条 + 蓝条文本 (带颜色)。"""
    return (c('HP ', 'bright_white') + c(f'[{_bar(p.hp, p.max_hp, width)}] {p.hp}/{p.max_hp}',
                                         _hp_color(p), bold=True)
            + gap + c('MP ', 'bright_white') + c(f'[{_bar(p.mp, p.max_mp, width)}] {p.mp}/{p.max_mp}',
                                                  _mp_color(p), bold=True))


def _wrap_items(prefix, items, width, sep=', ', indent='', cont_indent=None):
    """按条目折行 (不切断单个条目), 返回已加缩进的文本行。"""
    cont_indent = indent if cont_indent is None else cont_indent
    lines = []
    cur = prefix
    cur_indent = indent
    joined = False
    for item in items:
        candidate = cur + (sep if joined else '') + item
        if joined and display_width(candidate) + display_width(cur_indent) > width:
            lines.append(cur_indent + cur)
            cur, cur_indent, joined = item, cont_indent, True
            candidate = cur
        if display_width(candidate) + display_width(cur_indent) > width:
            limit = max(8, width - display_width(cur_indent))
            chunks = wrap_text(cur + ('' if joined else '') + item, limit)
            for k, chunk in enumerate(chunks):
                lines.append((cur_indent if k == 0 else cont_indent) + chunk)
            cur, cur_indent, joined = '', cont_indent, False
            continue
        cur = candidate
        joined = True
    if cur:
        lines.append(cur_indent + cur)
    return lines or [indent + prefix]


def _panel_text(text, color=None, bold=False, width=None, indent='', wrap=True):
    """把一段文本 (可能含中文) 折行后加上颜色与缩进, 保证不超出面板宽度。"""
    limit = max(8, (width or MAP_W - 3) - display_width(indent))
    lines = wrap_text(text, limit) if wrap else [text]
    return [c(indent + line, color, bold) for line in lines]


def _wrap_segments(segments, width):
    """把 (文本, 颜色, 加粗) 片段序列按显示宽度折行, 返回带 ANSI 颜色的行列表。"""
    lines = []
    cur = ''
    cur_w = 0
    for text, color, bold in segments:
        for ch in text:
            w = 2 if unicodedata.east_asian_width(ch) in ('W', 'F') else 1
            if cur_w + w > width and cur:
                lines.append(cur)
                cur, cur_w = '', 0
                if ch == ' ':
                    continue
            cur += c(ch, color, bold)
            cur_w += w
    if cur:
        lines.append(cur)
    return lines or ['']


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
                row.append(c(m.sym, display_color(m.grade, m.kind, m.color), bold=True))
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
    body = list(content[:MAP_H])
    while len(body) < MAP_H:
        body.append('')
    rows = [c('+' + '-' * MAP_W + '+', 'gray')]
    for line in body:
        pad = max(0, MAP_W - 1 - display_width(strip_ansi(line)))
        rows.append(c('|', 'gray') + ' ' + line + ' ' * pad + c('|', 'gray'))
    rows.append(c('+' + '-' * MAP_W + '+', 'gray'))
    return rows


def _paged_panel(content, ov, height=MAP_H, footer_key='a/d 翻页 q 返回'):
    """内容超出面板高度时按行分页, 并把页数/当前页写回 overlay。"""
    if len(content) <= height:
        ov['pages'] = 1
        ov['page'] = 0
        return _panel_lines(content)
    rows = height - 1
    pages = max(1, (len(content) + rows - 1) // rows)
    page = ov.get('page', 0) % pages
    ov['pages'] = pages
    ov['page'] = page
    body = content[page * rows:(page + 1) * rows]
    footer = c(f'-- 第 {page + 1}/{pages} 页  {footer_key} --', 'gray')
    return _panel_lines(body + [footer])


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
        content.extend(_panel_text('技能池: ' + sk_names, 'gray', width=MAP_W - 4, indent='     '))
    content.append('')
    content.extend(_panel_text('转职后可选择该职业的一项技能, 可花金币重新随机', 'gray',
                               width=MAP_W - 4, indent='  '))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_red', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov, footer_key='请按数字键选择')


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
        content.extend(_panel_text(sk['desc'], 'white', width=MAP_W - 4, indent='      '))
    cost = progression.skill_reroll_cost(ov['rerolls'])
    content.append(c(f'  r. 花费 {cost} 金币重新随机 (已随机 {ov["rerolls"]} 次)', 'bright_white'))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_red', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov, footer_key='按 1/2/3 选择技能')


def _shop_overlay_lines(ov, gold, depth):
    content = [
        c(f'& 地牢商人   (数字键购买, 金币: {gold})', 'bright_yellow', bold=True),
    ]
    for i, item in enumerate(ov['stock'], 1):
        if item.get('sold'):
            content.append(c(f'  {i}. {item["name"]}  [已售出]', 'gray'))
        else:
            content.append(c(f'  {i}. {item["name"]}', 'bright_white', bold=True)
                           + c(f'   {item["price"]} 金币', 'yellow', bold=True))
            content.extend(_panel_text(item['desc'], 'gray', width=MAP_W - 4, indent='      '))
    cost = shop_sys.refresh_cost(depth, ov['refreshes'])
    content.append(c(f'  u. 铸造升级  r. 刷新({cost}金)  q. 离开', 'bright_white'))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_green', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov, footer_key='数字键购买 u 铸造 r 刷新 q 离开')


def _forge_overlay_lines(ov, gold, depth):
    content = [
        c(f'* 铸造升级 (数字键选择, q 返回商店)  金币: {gold}', 'bright_yellow', bold=True),
    ]
    for i, item in enumerate(ov['options'], 1):
        cost = shop_sys.forge_cost(item, depth)
        content.append(c(f'  {i}. {equip_sys.full_name(item)}', 'bright_cyan', bold=True)
                       + c(f'  {cost} 金币', 'yellow', bold=True))
        content.extend(_panel_text(equip_sys.mods_text(item), 'gray', width=MAP_W - 4, indent='      '))
    content.append(c('  q. 返回商店', 'bright_white'))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_green', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov, footer_key='数字键铸造 q 返回')


def _skill_summary(p):
    """角色面板中的技能列表 (名称 + 分类 + 等级/上限, 主动技能标注法力消耗)。"""
    parts = []
    for sid in p.skills:
        sk = SKILLS[sid]
        cat = SKILL_CAT_LABELS.get(sk.get('cat', 'class'), '专属')
        lvl = progression.skill_level(p, sid)
        top = progression.max_skill_level(sid)
        if sk['type'] == 'active':
            parts.append(f'{sk["name"]}({cat}{lvl}/{top} 法力{sk["cost"]})')
        else:
            parts.append(f'{sk["name"]}({cat}{lvl}/{top})')
    return parts


def _character_content(game):
    p = game.player
    cls_name = CLASSES[p.cls]['name'] if p.cls else '流浪者'
    content = [
        c(f'* 人物属性  Lv.{p.lvl} {cls_name}   (a/d 翻页 c/q 返回)', 'bright_yellow', bold=True),
        '  ' + _bar_line(p, width=14),
        c(f'  攻 {p.atk}  防 {p.df}  暴击 {p.mod("crit")}%  暴伤 +{p.mod("crit_mult")}%', 'bright_white'),
        c(f'  闪避 {p.mod("dodge")}%  减伤 {p.mod("dmg_reduce")}%  法伤 {p.mod("spell_pct")}%', 'bright_white'),
        c(f'  经验 {p.exp}/{p.exp_next}  击杀 {p.kills}  金币 {p.gold}  药水 {p.potions}  '
          f'蓝药 {p.mana_potions}', 'bright_white'),
    ]
    if p.skills:
        for line in _wrap_items('技能: ', _skill_summary(p), MAP_W - 4, indent='  ', cont_indent='    '):
            content.append(c(line, 'bright_green'))
    else:
        content.append(c('  技能: 升到 5 级后转职学习技能', 'gray'))
    content.append(c('  装备:', 'bright_white', bold=True))
    for slot, label in SLOTS:
        item = p.equipment.get(slot)
        if item is None:
            content.append(c(f'    {label}: (空)', 'gray'))
        else:
            mods = equip_sys.mods_text(item).split(', ')
            for line in _wrap_items(f'{label}: {equip_sys.full_name(item)} - ', mods, MAP_W - 4,
                                    indent='    ', cont_indent='      '):
                content.append(c(line, 'bright_cyan'))
    return content


def _character_overlay_lines(game):
    return _paged_panel(_character_content(game), game.overlay)


def _bestiary_entry_lines(e):
    tag = e['kind'] or e['grade']
    title = f'{e["name"]} [{tag}] 生命 {e["hp"]} 攻 {e["atk"]} 防 {e["df"]} 经验 {e["xp"]}'
    wrapped = wrap_text(title, MAP_W - 8)
    lines = [c(e['sym'] + ' ', e['color'], bold=True) + c('  ' + wrapped[0], 'bright_white', bold=True)]
    for extra in wrapped[1:]:
        lines.append(c('      ' + extra, 'bright_white', bold=True))
    skill_txt = '技能: ' + (' '.join(e['skills']) if e['skills'] else '无')
    lines.extend(_panel_text(skill_txt, 'gray', width=MAP_W - 4, indent='    '))
    drop_txt = f'掉落种族技能: {e["drop"]}' if e['drop'] else '无掉落技能'
    if e['desc']:
        drop_txt += f' · {e["desc"]}'
    lines.extend(_panel_text(drop_txt, 'gray', width=MAP_W - 4, indent='    '))
    return lines


def _bestiary_overlay_lines(game):
    ov = game.overlay
    entries = list(game.player.bestiary.values())
    header = c(f'* 怪物图鉴 ({len(entries)}种)  (a/d 翻页 q 返回)', 'bright_yellow', bold=True)
    if not entries:
        ov['pages'] = 1
        ov['page'] = 0
        return _panel_lines([header, c('  还没有交手过任何怪物。', 'gray')])
    capacity = MAP_H - 2
    pages = []
    cur, count = [], 0
    for e in entries:
        lines = _bestiary_entry_lines(e)
        if cur and (len(cur) + len(lines) > capacity or count >= BESTIARY_PAGE_SIZE):
            pages.append(cur)
            cur, count = [], 0
        cur.extend(lines)
        count += 1
    if cur:
        pages.append(cur)
    page = ov.get('page', 0) % len(pages)
    ov['pages'] = len(pages)
    ov['page'] = page
    header = c(f'* 怪物图鉴 ({len(entries)}种)  第 {page + 1}/{len(pages)} 页  (a/d 翻页 q 返回)',
               'bright_yellow', bold=True)
    return _panel_lines([header] + pages[page])


def _build_overlay_lines(game):
    ov = game.overlay
    if ov['type'] == 'class':
        return _class_overlay_lines(ov)
    if ov['type'] == 'skill':
        return _skill_overlay_lines(ov, game.player.gold)
    if ov['type'] == 'forge':
        return _forge_overlay_lines(ov, game.player.gold, game.depth)
    if ov['type'] == 'character':
        return _character_overlay_lines(game)
    if ov['type'] == 'bestiary':
        return _bestiary_overlay_lines(game)
    return _shop_overlay_lines(ov, game.player.gold, game.depth)


def _status_lines(game):
    p = game.player
    cls_name, cls_color = (CLASSES[p.cls]['name'], CLASSES[p.cls]['color']) if p.cls else ('流浪者', 'gray')
    line1 = ' '.join([
        c(f'深度 {game.depth}/{MAX_DEPTH}', 'cyan', bold=True),
        c(f'Lv.{p.lvl}', 'bright_yellow', bold=True),
        c(cls_name, cls_color, bold=True),
        _bar_line(p, width=8, gap=' '),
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


def _wrap_colored_items(items, width):
    """按条目折行带颜色的片段 (不切断条目), width 为显示宽度上限。"""
    lines = []
    cur = ''
    cur_w = 0
    for text, color, bold in items:
        if cur and cur_w + display_width(text) > width:
            lines.append(cur)
            cur, cur_w = '  ', 2
            text = text.lstrip(' ,')
        w = display_width(text)
        if cur_w + w > width:
            parts = _wrap_segments([(text, color, bold)], width - cur_w)
            lines.extend(parts[:-1])
            cur += parts[-1]
            cur_w = display_width(strip_ansi(cur))
            continue
        cur += c(text, color, bold)
        cur_w += w
    if cur:
        lines.append(cur)
    return lines or ['']


def _skill_lines(game):
    """底部的技能/状态栏 (技能较多时自动折行, 保证全部可见)。"""
    p = game.player
    items = []
    for i, sid in enumerate(p.active_skills(), 1):
        sk = SKILLS[sid]
        color = 'bright_cyan' if p.mp >= sk['cost'] else 'gray'
        lvl = progression.skill_level(p, sid)
        sep = '' if i == 1 else '  '
        items.append((f'{sep}[{i}]{sk["name"]}({sk["cost"]})Lv{lvl}', color, False))
    passives = [f'{SKILLS[sid]["name"]}({progression.skill_level(p, sid)})' for sid in p.passive_skills()]
    if passives:
        prefix = '  被动: ' if items else '被动: '
        for i, name in enumerate(passives):
            items.append(((prefix if i == 0 else ', ') + name, 'bright_green', False))
    if p.buffs:
        prefix = '  状态: ' if items else '状态: '
        for i, b in enumerate(p.buffs):
            label = f'{BUFF_LABELS.get(b["key"], b["key"])}+{b["value"]}%({b["turns"]}回合)'
            items.append(((prefix if i == 0 else ', ') + label, 'bright_yellow', False))
    if p.dot_turns > 0:
        items.append((f'  中毒({p.dot_turns}回合,{p.dot_dmg}伤害)', 'red', False))
    if not items:
        return [c('技能: 升到 5 级后转职并学习技能', 'gray')]
    return _wrap_colored_items(items, MAP_W + 16)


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
            out.append(' ' + c(clip_text(text, MAP_W + 14), color))
        else:
            out.append('')

    out.extend(_skill_lines(game))
    out.append(' ' + c('WASD 移动 1-5 技能 p/m 药水 > 下楼 & 商人 c 属性 b 图鉴 q 退出', 'gray'))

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
        '  属性: c   怪物图鉴: b   退出: q',
        '',
        '  装备: 6 个部位各 1 件; 等阶(白银/黄金/史诗/传说/神器)定词缀条数,',
        '        品质(普通/优良/卓越/完美/绝世)定数值; 史诗+可在商店铸造升级',
        '  升级: 5/10/15 级转职; 技能分 通用/专属/隐藏/种族, 可升级强化',
        '  怪物: 难度逐层指数上升; 3/6/9 层有道中 boss, 3 层后有隐藏 boss',
        '',
        '  图例: @ 你  & 商人  > 楼梯   r/b/g/x/s/o/G/w/T/d 怪物  C/L/W/P/D Boss',
        '        怪物颜色代表难度: 本色=普通 亮青=精英 亮黄=头领 亮红=领主/Boss 亮紫=隐藏Boss',
        '        ! 药水  ? 法力药水  $ 金币  / 装备',
        '',
        '  ' + c('按任意键开始 (q 退出)', 'bright_green'),
    ]
    return '\n'.join(lines)
