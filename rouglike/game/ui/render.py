# -*- coding: utf-8 -*-
"""界面渲染: 主界面、覆盖面板 (转职/技能/商店/铸造/属性/图鉴) 与标题页。

所有函数只读取 Game 状态, 不修改游戏数据 (仅在渲染覆盖面板时把分页信息
(页数/当前页) 写回 overlay, 供按键翻页使用)。
"""

import unicodedata

from ..config import (AUTHOR_SIGNATURE, BAG_CAPACITY, BESTIARY_PAGE_SIZE, HAZARD, LEADERBOARD_SIZE,
                      LOG_LINES, MAP_H, MAP_W, MAX_DEPTH, MAX_SKILLS, POTION_STACK, SIDEBAR_W,
                      SKILL_CAT_LABELS, STAIRS, TOP_LOG_LINES, WALL)
from ..data.classes import CLASSES
from ..data.dungeons import DIVINE_BLOOM_GAIN, DUNGEONS
from ..data.equipment import SETS, SLOT_LABELS, SLOTS
from ..data.monsters import GRADES, MONSTER_SKILLS, display_color
from ..data.shop import BUFF_POTION_KEYS, CONSUMABLES
from ..data.skills import DMG_LABELS, ELEMENT_LABELS, SKILLS
from ..systems import (equipment as equip_sys, leaderboard as board_sys, progression,
                       skills as skill_sys, shop as shop_sys)
from .terminal import c, terminal_width
from .text import clip_text, display_width, strip_ansi, wrap_text

ITEM_STYLE = {
    'potion': ('!', 'magenta'),
    'mana': ('?', 'bright_blue'),
    'gold': ('$', 'yellow'),
    'equip': ('/', 'bright_cyan'),
    'elixir': ('!', 'bright_green'),
    'buff_potion': ('!', 'bright_yellow'),
    'hidden_potion': ('!', 'bright_magenta'),
    'portal': ('O', 'bright_magenta'),
}

BUFF_LABELS = {'atk_pct': '攻击', 'dmg_reduce': '减伤', 'atk': '攻击', 'df': '防御', 'crit': '暴击',
               'crit_mult': '暴伤', 'dodge': '闪避', 'phys_immune': '物理免疫', 'stealth': '潜行',
               'stealth_dmg': '潜行增伤', 'skill_crit': '技能暴击', 'elem_pen': '元素穿透',
               'spell_pct': '法术伤害', 'armor_pen': '护甲穿透', 'skill_dodge': '技能闪避',
               'true_dmg_pct': '真实伤害'}


def consumables_text(p, sep=' '):
    """背包中的其他药剂 (增益/属性药剂) 数量文本。"""
    parts = []
    for cid in BUFF_POTION_KEYS:
        n = p.bag_count(cid)
        if n > 0:
            key = BUFF_POTION_KEYS[cid]
            parts.append(f'{key}{CONSUMABLES[cid]["name"][:2]}{n}/{POTION_STACK}')
    for cid, n in p.consumables.items():
        if cid in BUFF_POTION_KEYS or not n:
            continue
        name = CONSUMABLES.get(cid, {}).get('name', cid)
        parts.append(f'{name}{n}/{POTION_STACK}')
    return sep.join(parts) if parts else '无'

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
            if visible and pos in monster_at and game.monster_revealed(monster_at[pos]):
                m = monster_at[pos]
                row.append(c(m.sym, display_color(m.grade, m.kind, m.color), bold=True))
            elif visible and pos in item_at:
                it = item_at[pos]
                sym, color = ITEM_STYLE.get(it.kind, ('!', 'white'))
                row.append(c(sym, color, bold=True))
            elif game.merchant and pos == game.merchant and (visible or game.merchant_seen):
                row.append(c('&', 'bright_yellow', bold=True))
            else:
                tile = game.grid[y][x]
                if tile == WALL:
                    row.append(c('#', 'bright_blue', bold=True) if visible else c('#', 'gray'))
                elif tile == STAIRS:
                    # 楼梯与商店一样: 探索过就常亮
                    row.append(c('>', 'bright_yellow', bold=True))
                elif tile == HAZARD:
                    row.append(c('~', 'bright_green', bold=True) if visible else c('~', 'gray'))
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
        if cls.get('feature'):
            content.extend(_panel_text('特色: ' + cls['feature'], 'bright_cyan', width=MAP_W - 4,
                                       indent='     '))
        special = cls.get('special', ())
        if special:
            sp_names = ', '.join(SKILLS[s]['name'] for s in special)
            content.extend(_panel_text('特色技能: ' + sp_names, 'bright_green', width=MAP_W - 4,
                                       indent='     '))
        sk_names = ', '.join(SKILLS[s]['name'] for s in cls['skills'])
        content.extend(_panel_text('技能池: ' + sk_names, 'gray', width=MAP_W - 4, indent='     '))
    content.append('')
    content.extend(_panel_text('转职后可学习该职业技能 (五选一, 每次转职学 2 个, 该职业的特色技能必定出现在'
                               '选项最前面; 可花金币重新随机; 技能栏满时会进入替换面板)',
                               'gray', width=MAP_W - 4, indent='  '))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_red', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov, footer_key='请按数字键选择')


def _skill_overlay_lines(ov, gold):
    cls = CLASSES[ov['cls']]
    picks = ov.get('picks', 1)
    special = set(cls.get('special', ()))
    content = [
        c(f'* {cls["name"]}: 选择技能 (还可学 {picks} 个)   金币: {gold}', 'bright_yellow', bold=True),
        '',
    ]
    for i, sid in enumerate(ov['options'], 1):
        sk = SKILLS[sid]
        label = skill_sys.skill_type_label(sk)
        cat_tag = ' [特色]' if sid in special else ''
        if sk.get('cat') == 'capstone':
            cat_tag = ' [满层职业技能]'
        elif sk.get('cat') == 'fused':
            cat_tag = ' [融合]'
        if sk['type'] == 'active':
            cost = skill_sys.skill_cost(sid, 1)
            head, color = f'  {i}. [主动·{label}]{cat_tag} {sk["name"]} (法力 {cost})', 'bright_cyan'
        else:
            head, color = f'  {i}. [被动]{cat_tag} {sk["name"]}', 'bright_green'
        content.append(c(head, color, bold=True))
        content.extend(_panel_text(sk['desc'], 'white', width=MAP_W - 4, indent='      '))
    cost = progression.skill_reroll_cost(ov['rerolls'])
    content.append(c(f'  r. 花费 {cost} 金币重新随机 (已随机 {ov["rerolls"]} 次)', 'bright_white'))
    content.append(c('  q. 跳过剩余技能选择', 'gray'))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_red', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov, footer_key=f'按 1-{max(1, len(ov["options"]))} 选择技能')


def _slot_key(i):
    """列表序号 -> 按键标签 (1..9, 第 10 项用 0)。"""
    return '0' if i == 10 else str(i)


def _replace_overlay_lines(ov, player):
    """技能栏已满时的替换面板: 显示每个可选技能的具体效果, 选择要遗忘的技能。"""
    p = player
    sid = ov['sid']
    sk = SKILLS[sid]
    content = [
        c(f'* 替换技能: 学习【{sk["name"]}】[{skill_sys.skill_type_label(sk)}]', 'bright_yellow', bold=True),
        c('  新技能效果 (Lv.1): ' + skill_sys.describe_skill(sid, 1), 'bright_white'),
        c('  技能栏已满, 请选择要遗忘的技能 (数字键, 0 = 第 10 个):', 'bright_white'),
    ]
    for i, osid in enumerate(progression.replaceable_skills(p), 1):
        osk = SKILLS[osid]
        lvl = progression.skill_level(p, osid)
        top = progression.max_skill_level(osid, p)
        cat = SKILL_CAT_LABELS.get(osk.get('cat', 'class'), '专属')
        kind = '主动' if osk['type'] == 'active' else '被动'
        content.append(c(f'  {_slot_key(i)}. [{cat}·{kind}] {osk["name"]} Lv.{lvl}/{top}', 'bright_cyan',
                         bold=True))
        content.extend(_panel_text('当前效果: ' + skill_sys.describe_skill(osid, lvl), 'gray',
                                   width=MAP_W - 4, indent='       '))
    content.append(c('  q. 取消 (不替换)', 'gray'))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_red', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov, footer_key='数字键遗忘并学习 a/d 翻页 q 取消')


def _fusion_overlay_lines(ov, player):
    """技能融合面板: 先选 1 个职业技能, 再选 1 个非职业技能, 融合成更强的融合技能。"""
    from ..systems import capstone
    p = player
    remain = capstone.fusion_remaining(p)
    content = [
        c(f'* 技能融合 (剩余可融合 {remain} 次)   a/d 翻页 q 取消', 'bright_yellow', bold=True),
    ]
    if ov.get('stage') == 'class':
        content.append(c('  第 1 步: 选择要融合的【职业技能】(数字键):', 'bright_white', bold=True))
        for i, sid in enumerate(ov.get('class_options', []), 1):
            sk = SKILLS[sid]
            lvl = progression.skill_level(p, sid)
            content.append(c(f'  {_slot_key(i)}. {sk["name"]} Lv.{lvl}/{progression.max_skill_level(sid, p)}',
                             'bright_cyan', bold=True))
            content.extend(_panel_text(skill_sys.describe_skill(sid, lvl), 'gray', width=MAP_W - 6,
                                       indent='       '))
    else:
        picked = ov.get('picked')
        if picked:
            content.append(c(f'  已选职业技能: {SKILLS[picked]["name"]}', 'bright_cyan', bold=True))
        content.append(c('  第 2 步: 选择要融合的【非职业技能】(通用/种族, 数字键; b 返回上一步):',
                         'bright_white', bold=True))
        for i, sid in enumerate(ov.get('other_options', []), 1):
            sk = SKILLS[sid]
            lvl = progression.skill_level(p, sid)
            content.append(c(f'  {_slot_key(i)}. {sk["name"]} Lv.{lvl}/{progression.max_skill_level(sid, p)}',
                             'bright_green', bold=True))
            content.extend(_panel_text(skill_sys.describe_skill(sid, lvl), 'gray', width=MAP_W - 6,
                                       indent='       '))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_red', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov, footer_key='数字键选择 a/d 翻页 q 取消')


def _shop_overlay_lines(ov, gold, depth):
    content = [
        c(f'& 地牢商人   (数字键购买, 金币: {gold})', 'bright_yellow', bold=True),
    ]
    for i, item in enumerate(ov['stock'], 1):
        hidden_tag = '[隐藏] ' if item.get('hidden') else ''
        name_color = 'bright_magenta' if item.get('hidden') else 'bright_white'
        if item.get('sold'):
            content.append(c(f'  {_slot_key(i)}. {hidden_tag}{item["name"]}  [已售出]', 'gray'))
        else:
            content.append(c(f'  {_slot_key(i)}. {hidden_tag}{item["name"]}', name_color, bold=True)
                           + c(f'   {item["price"]} 金币', 'yellow', bold=True))
            desc = item['desc']
            if item.get('req'):
                desc += f'  需求: {item["req"]}'
            content.extend(_panel_text(desc, 'gray', width=MAP_W - 4, indent='      '))
    cost = shop_sys.refresh_cost(depth, ov['refreshes'])
    left = shop_sys.refresh_remaining(ov['refreshes'], depth)
    refresh_txt = f'r.刷新({cost}金,余{left}次)' if left > 0 else 'r.刷新(已满)'
    content.append(c(f'  u.铸造 s.出售背包装备 {refresh_txt} q.离开', 'bright_white'))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_green', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov, footer_key='数字键购买 u 铸造 s 出售 r 刷新 q 离开')


def _compare_overlay_lines(ov, player):
    p = player
    item = ov['item']
    old = ov['old']
    source = ov['source']
    slot_label = SLOT_LABELS.get(item['slot'], item['slot'])
    if source == 'shop' and ov.get('stock'):
        src_txt = f'商店 {ov["stock"]["price"]} 金币'
    else:
        src_txt = {'pickup': '地图掉落', 'bag': '背包装备'}.get(source, source)
    content = [
        c(f'* 装备对比 ({slot_label})  [来源: {src_txt}]', 'bright_yellow', bold=True),
        c(f'  新: {equip_sys.full_name(item)}', 'bright_cyan', bold=True),
    ]
    content.extend(_panel_text(equip_sys.mods_text(item), 'gray', width=MAP_W - 4, indent='      '))
    req = equip_sys.req_text(item)
    fail = equip_sys.requirement_failure(p, item) if req else None
    if req:
        req_line = f'  属性需求: {req} ' + ('✔ 满足' if fail is None else f'✘ {fail}')
        content.append(c(req_line, 'bright_green' if fail is None else 'bright_red', bold=True))
    diff_text = equip_sys.compare_text(item, old)
    content.extend(_panel_text('  属性变化: ' + diff_text, 'bright_white', width=MAP_W - 4, indent='  '))
    if old is not None:
        content.append(c(f'  当前: {equip_sys.full_name(old)}', 'bright_white'))
        content.extend(_panel_text(equip_sys.mods_text(old), 'gray', width=MAP_W - 4, indent='      '))
    content.append(c(f'  背包占用 {p.bag_slots_used()}/{BAG_CAPACITY}', 'gray'))
    if source == 'bag':
        content.append(c('  1. 装备它 (换下的放回背包)', 'bright_green'))
        content.append(c('  x. 丢弃          q. 返回背包', 'bright_white'))
    else:
        content.append(c('  1. 换上 (换下的放入背包)', 'bright_green'))
        content.append(c('  2. 不换 (新装备放入背包)', 'bright_white'))
        content.append(c('  3. 换上并卖出换下的装备', 'yellow'))
        content.append(c('  q. 取消购买' if source == 'shop' else '  q. 丢弃新装备', 'gray'))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_red', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov, footer_key='请按键选择')


def _bag_overlay_lines(ov, player):
    p = player
    content = [c(f'* 背包 {p.bag_slots_used()}/{BAG_CAPACITY}   (数字键选择装备, s 神化-献祭, i/q 关闭)',
                 'bright_yellow', bold=True)]
    stacks = p.bag_stacks()
    if stacks:
        txt = ', '.join(f'{s["label"]} {s["count"]}/{POTION_STACK}' for s in stacks)
        content.extend(_panel_text('药水: ' + txt, 'bright_magenta', width=MAP_W - 4, indent='  '))
    if p.bag_items:
        content.append(c('  装备 (数字键查看对比 / 装备 / 丢弃):', 'bright_white'))
        for i, item in enumerate(p.bag_items, 1):
            name = equip_sys.full_name(item)
            sid = equip_sys.set_of(item)
            if sid:
                name += f' 〔{SETS[sid]["name"]}套〕'
            if equip_sys.req_text(item):
                name += f' (需 {equip_sys.req_text(item)})'
            content.extend(_panel_text(f'{_slot_key(i)}. {name}', 'bright_cyan', width=MAP_W - 4, indent='  '))
    else:
        content.append(c('  背包里没有装备。', 'gray'))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_green', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov,
                        footer_key='p治疗 m法力 g闪避 f暴击 t狂暴 v铁壁 数字键装备 s神化 q 关闭')


def _sell_overlay_lines(ov, player):
    p = player
    content = [c(f'* 出售背包装备 (半价回收)   金币: {p.gold}', 'bright_yellow', bold=True)]
    if not p.bag_items:
        content.append(c('  背包里没有可以出售的装备。', 'gray'))
    for i, item in enumerate(p.bag_items, 1):
        content.append(c(f'  {_slot_key(i)}. {equip_sys.full_name(item)}', 'bright_cyan', bold=True)
                       + c(f'  卖出 {equip_sys.sell_value(item)} 金币', 'yellow'))
    content.append(c('  q. 返回商店', 'bright_white'))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_green', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov, footer_key='数字键出售 q 返回')


def _forge_overlay_lines(ov, gold, depth):
    content = [
        c(f'* 铸造升级 (数字键选择, q 返回商店)  金币: {gold}', 'bright_yellow', bold=True),
    ]
    for i, item in enumerate(ov['options'], 1):
        cost = shop_sys.forge_cost(item, depth)
        content.append(c(f'  {_slot_key(i)}. {equip_sys.full_name(item)}', 'bright_cyan', bold=True)
                       + c(f'  {cost} 金币', 'yellow', bold=True))
        content.extend(_panel_text(equip_sys.mods_text(item), 'gray', width=MAP_W - 4, indent='      '))
    content.append(c('  q. 返回商店', 'bright_white'))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_green', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov, footer_key='数字键铸造 q 返回')


def _pack_blocks(blocks, height):
    """把内容块按行排入页面; new_page=True 的块强制从新的一页开始。"""
    pages, cur = [], []
    for block, new_page in blocks:
        if new_page and cur:
            pages.append(cur)
            cur = []
        for line in block:
            if len(cur) >= height:
                pages.append(cur)
                cur = []
            cur.append(line)
    if cur or not pages:
        pages.append(cur)
    return pages


def _skill_block_lines(p, sid):
    """角色面板中单个技能: 标题行 (等级/分类/类型/法力) + 当前等级效果说明 + 满层职业技能状态。"""
    sk = SKILLS[sid]
    cat = sk.get('cat', 'class')
    cat_label = SKILL_CAT_LABELS.get(cat, '专属')
    lvl = progression.skill_level(p, sid)
    top = progression.max_skill_level(sid, p)
    if sk['type'] == 'active':
        label = skill_sys.skill_type_label(sk)
        cost = skill_sys.skill_cost(sid, lvl)
        cd = skill_sys.skill_cooldown(sid, lvl, top)
        cd_txt = f'CD {cd}' if cd > 0 else '无冷却'
        color, head = ('bright_cyan',
                       f'  [主动·{label}] {sk["name"]} Lv.{lvl}/{top} (法力 {cost}, {cd_txt})')
    elif cat == 'heart':
        color, head = 'bright_magenta', f'  [{cat_label}] {sk["name"]} Lv.{lvl}/{top}'
    elif cat == 'capstone':
        color, head = 'bright_magenta', f'  [{cat_label}] {sk["name"]} Lv.{lvl}/{top}'
    else:
        color, head = 'bright_green', f'  [被动] {sk["name"]} Lv.{lvl}/{top}'
    lines = [c(head, color, bold=True)]
    effect = skill_sys.describe_skill(sid, lvl, range_bonus=p.mod('skill_range'), with_evolve=False)
    color2 = 'bright_magenta' if cat in ('heart', 'capstone') else 'white'
    lines.extend(_panel_text(effect, color2, width=MAP_W - 4, indent='      '))
    for milestone, note in skill_sys.evolution_notes(sid, lvl):
        lines.extend(_panel_text(f'质变 Lv.{milestone}: {note}', 'bright_yellow',
                                 width=MAP_W - 4, indent='      '))
    if cat == 'capstone':
        lines.extend(_panel_text(capstone_text(p, sid), 'bright_yellow', width=MAP_W - 4, indent='      '))
    return lines


def capstone_text(p, sid):
    """满层职业技能的当前状态说明 (充能/冷却/神力/熟练度/融合次数)。"""
    from ..systems import capstone
    sk = SKILLS[sid]
    kind = sk.get('capstone')
    st = capstone.state(p, sid)
    lvl = progression.skill_level(p, sid)
    if kind == 'revive':
        return (f'充能 {st["charge"]}/{capstone.revive_charge_max(sid, lvl)} '
                f'(每次击杀 +{capstone.revive_charge_per_kill(sid, lvl)}); '
                f'复活冷却 {capstone.revive_cooldown(sid, lvl)} 回合 '
                f'(当前剩余 {st["cd"]} 回合); 熟练度 {st["proficiency"]}/'
                f'{capstone.upgrade_proficiency_need(p, sid)} (充能次数)')
    if kind == 'hunt':
        return (f'充能 {st["charge"]}/{capstone.hunt_charge_max(sid, lvl)} '
                f'(每次暴击/击杀 +{capstone.hunt_charge_per_event(sid, lvl)}); '
                f'狂猎神力 {st["divinity"]}/{capstone.hunt_divinity_cap(sid, lvl)}'
                f'{" [下一击已增幅]" if st.get("empowered") else ""}; 熟练度 {st["proficiency"]}/'
                f'{capstone.upgrade_proficiency_need(p, sid)} (充能次数)')
    if kind == 'fusion':
        return (f'可融合 {capstone.fusion_remaining(p)}/{capstone.fusion_capacity(p)} 次 '
                f'(按 k 融合); 熟练度 {st["proficiency"]}/'
                f'{capstone.upgrade_proficiency_need(p, sid)} (技能使用次数)')
    return ''


def _attr_group_lines(title, rows, color='bright_white'):
    """人物属性分组: 首行带【分组名】, 后续行与首行内容左对齐 (超宽自动折行)。

    rows 的每项可以是字符串 (按显示宽度折行), 也可以是 (前缀, 条目列表) 元组
    (按条目折行, 不切断单个条目)。
    """
    head = f'  【{title}】'
    pad = ' ' * display_width(head)
    limit = max(16, MAP_W - 2 - display_width(head))
    out = []
    for row in rows:
        if isinstance(row, tuple):
            chunks = _wrap_items(row[0], row[1], limit, sep=' ', indent='', cont_indent='')
        else:
            chunks = wrap_text(row, limit)
        for chunk in chunks:
            if out:
                out.append(pad + c(chunk, color))
            else:
                out.append(c(head, 'bright_cyan', bold=True) + c(chunk, color))
    return out


def _character_attributes_lines(game):
    p = game.player
    cls_name = CLASSES[p.cls]['name'] if p.cls else '流浪者'
    basic = DMG_LABELS.get(p.basic_dmg_type, p.basic_dmg_type)
    lines = [
        c(f'* 人物属性  Lv.{p.lvl} {cls_name}   第 {game.depth} 层  (a/d 翻页 c/q 返回 s神化)',
          'bright_yellow', bold=True),
        '  ' + _bar_line(p, width=12),
    ]
    lines.extend(_attr_group_lines('基础', [
        f'力量 {p.attr("strength")}  敏捷 {p.attr("dexterity")}  智力 {p.attr("intellect")}',
        f'攻击 {p.atk}  法伤 {p.magic}  防御 {p.df}  普攻 {basic}·{p.attack_range}格',
    ]))
    resist_row = (f'抗性 折射 {p.mod("refract_resist")}% 反射 {p.mod("reflect_resist")}% '
                  f'技能闪避 {p.mod("skill_dodge")}% 真伤 +{p.mod("true_dmg_pct")}%')
    if p.all_res() or p.divine_amp():
        # 神器属性: 全抗性 (受伤/负面判定降低) 与 神力增幅 (伤害/判定/增益提升)
        resist_row += f' 全抗性 {p.all_res()}% 神力增幅 {p.divine_amp()}%'
    lines.extend(_attr_group_lines('战斗', [
        f'暴击 {p.crit_chance}%  暴伤 +{p.mod("crit_mult")}%  命中 {p.hit_chance}%  '
        f'闪避 {p.dodge_chance}%',
        f'减伤 {p.mod("dmg_reduce")}%  法术伤害 +{p.mod("spell_pct")}%  '
        f'法术暴击 {p.mod("spell_crit")}%  技能暴击 {p.mod("skill_crit")}%',
        f'穿透 物理 {p.mod("phys_pen")}% 护甲 {p.mod("armor_pen")}% '
        f'法术 {p.mod("magic_pen")}% 元素 {p.mod("elem_pen")}%',
        resist_row,
    ]))
    lines.extend(_attr_group_lines('进度', [
        f'技能栏 {progression.skill_slots_used(p)}/{progression.skill_cap(p)}  '
        f'经验 {p.exp}/{p.exp_next}  击杀 {p.kills}  金币 {p.gold}',
    ]))
    lines.extend(_attr_group_lines('物品', [
        f'背包 {p.bag_slots_used()}/{BAG_CAPACITY}: 治疗药水 {p.potions}/{POTION_STACK}  '
        f'法力药水 {p.mana_potions}/{POTION_STACK}',
        f'药剂 (p治疗 m法力 g闪避 f暴击 t狂暴 v铁壁): {consumables_text(p)}',
    ]))
    from ..systems import capstone
    status = []
    hunt_head, hunt_parts = capstone.hunt_bonus_parts(p)
    if hunt_head:
        status.append((f'{hunt_head}: ', hunt_parts) if hunt_parts else hunt_head)
    if p.elementals:
        elems = [f'{ELEMENT_LABELS.get(el.get("element", "fire"), "元素")}元素体'
                 f'({el["turns"]}回合,{el["pct"]}%)' for el in p.elementals]
        status.append(('元素体: ', elems))
    if status:
        lines.extend(_attr_group_lines('状态', status, color='bright_magenta'))
    return lines


def _character_skill_lines(game):
    p = game.player
    if not p.skills:
        return [c('  技能: 升到 5 级后转职学习技能', 'gray')]
    lines = [c(f'  技能 ({progression.skill_slots_used(p)}/{progression.skill_cap(p)}) 当前等级效果:',
               'bright_white', bold=True)]
    for title, sids in progression.skill_display_groups(p):
        lines.append(c(f'  ── {title} ({len(sids)}) ──', 'bright_cyan', bold=True))
        for sid in sids:
            lines.extend(_skill_block_lines(p, sid))
    return lines


def _character_equipment_lines(game):
    p = game.player
    lines = [c('  装备 (第 2 页起 a/d 翻页, 数字键替换背包装备, s 神化-献祭):', 'bright_white', bold=True)]
    for slot, label in SLOTS:
        item = p.equipment.get(slot)
        if item is None:
            lines.append(c(f'    {label}: (空)', 'gray'))
        else:
            mods = equip_sys.mods_text(item).split(', ')
            head = f'{label}: {equip_sys.full_name(item)}'
            if equip_sys.req_text(item):
                head += f' (需 {equip_sys.req_text(item)})'
            for line in _panel_text(head, 'bright_cyan', width=MAP_W - 4, indent='    '):
                lines.append(line)
            for line in _wrap_items('', mods, MAP_W - 4, indent='      ', cont_indent='        '):
                lines.append(c(line, 'bright_cyan'))
    set_lines = equip_sys.set_summary_lines(p)
    if set_lines:
        lines.append(c('  套装:', 'bright_white', bold=True))
        for text, color in set_lines:
            lines.extend(_panel_text(text, color, width=MAP_W - 4, indent='    '))
    bag = p.bag_items
    if bag:
        lines.append(c('  背包中的装备 (数字键选择, 可替换当前装备):', 'bright_white', bold=True))
        for i, item in enumerate(bag, 1):
            name = equip_sys.full_name(item)
            if equip_sys.req_text(item):
                name += f' (需 {equip_sys.req_text(item)})'
            fail = equip_sys.requirement_failure(p, item)
            color = 'bright_cyan' if fail is None else 'gray'
            lines.extend(_panel_text(f'{_slot_key(i)}. {name}' + ('' if fail is None else f' ✘{fail}'),
                                     color, width=MAP_W - 4, indent='    '))
    else:
        lines.append(c('  背包里没有可替换的装备。', 'gray'))
    return lines


def _character_overlay_lines(game):
    ov = game.overlay
    height = MAP_H - 1
    blocks = [
        (_character_attributes_lines(game) + _character_skill_lines(game), False),
        (_character_equipment_lines(game), True),
    ]
    pages = _pack_blocks(blocks, height)
    total = len(pages)
    page = ov.get('page', 0) % total
    ov['pages'] = total
    ov['page'] = page
    body = list(pages[page])
    if total > 1:
        body.append(c(f'-- 第 {page + 1}/{total} 页  a/d 翻页 c/q 返回 --', 'gray'))
    if ov.get('note'):
        body.extend(_panel_text(ov['note'], 'bright_red', width=MAP_W - 4, indent='  '))
    return _panel_lines(body)


def _bestiary_entry_lines(e):
    tag = e['kind'] or e['grade']
    title = f'{e["name"]} [{tag}] 生命 {e["hp"]} 攻 {e["atk"]} 防 {e["df"]} 经验 {e["xp"]}'
    wrapped = wrap_text(title, MAP_W - 8)
    lines = [c(e['sym'] + ' ', e['color'], bold=True) + c('  ' + wrapped[0], 'bright_white', bold=True)]
    for extra in wrapped[1:]:
        lines.append(c('      ' + extra, 'bright_white', bold=True))
    if not e['skills']:
        lines.extend(_panel_text('技能: 无', 'gray', width=MAP_W - 4, indent='    '))
    for i, sk in enumerate(e['skills']):
        head = ('技能: ' if i == 0 else '      ')
        if isinstance(sk, dict):
            text = f'{head}{sk["name"]}({sk["type"]}) - {sk["desc"]}'
        else:  # 兼容旧格式 (仅技能名)
            text = head + str(sk)
        lines.extend(_panel_text(text, 'gray', width=MAP_W - 4, indent='    '))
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


def _portal_overlay_lines(ov):
    """副本传送门面板: 询问是否进入副本。"""
    info = DUNGEONS.get(ov.get('dungeon'))
    name = info['name'] if info else '副本'
    content = [
        c(f'* 传送门: 通往【{name}】  (1 进入 / 2 暂不进入)', 'bright_magenta', bold=True),
    ]
    if info:
        content.extend(_panel_text(info['desc'], 'bright_white', width=MAP_W - 4, indent='  '))
        content.extend(_panel_text(f'入口层数: 第 {info["floor"]} 层', 'gray', width=MAP_W - 4,
                                   indent='  '))
    content.extend(_panel_text('副本为两层地图, 没有商店; 第 2 层的楼梯 (>) 是出口, 可提前离开。',
                               'bright_white', width=MAP_W - 4, indent='  '))
    content.extend(_panel_text('击败第 2 层全部首领即通关副本, 通关后传送门消失; 副本经验与金币减半。',
                               'bright_white', width=MAP_W - 4, indent='  '))
    content.append(c('  1. 进入副本 (第 1 层)', 'bright_green', bold=True))
    content.append(c('  2. 暂不进入 (传送门留在脚下, 走开再踩上来可再次进入)', 'bright_white'))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_red', width=MAP_W - 4, indent='  '))
    return _panel_lines(content)


def _sacrifice_overlay_lines(game):
    """神化-献祭面板: 先选神器, 再选要升级的技能。"""
    ov = game.overlay
    p = game.player
    content = [c('* 神化-献祭 (神器会被消耗, 换取永久奖励)   a/d 翻页 q 取消', 'bright_yellow', bold=True)]
    if ov.get('stage') == 'item':
        arts = game._owned_artifacts()
        equipped = {id(it) for it in p.equipment.values()}
        content.extend(_panel_text('请选择要献祭的神器 (数字键, 0 = 第 10 个):', 'bright_white',
                                   width=MAP_W - 4, indent='  '))
        for i, item in enumerate(arts, 1):
            info = equip_sys.sacrifice_info(item)
            head = f'  {_slot_key(i)}. {equip_sys.full_name(item)}'
            if id(item) in equipped:
                head += ' (已穿戴)'
            content.append(c(head, 'bright_cyan', bold=True))
            lv_txt = ('技能直接满级' if info['skill_levels'] == 'max'
                      else f'技能 +{info["skill_levels"]} 级')
            reward = (f'献祭可得: 随机属性 +{info["attr"]}, 永久全抗性 +{info["res"]}, '
                      f'神力增幅 +{info["amp"]}, {lv_txt}, 状态全满')
            content.extend(_panel_text(reward, 'gray', width=MAP_W - 4, indent='        '))
    else:
        arts = game._owned_artifacts()
        picked = ov.get('picked')
        item = arts[picked] if picked is not None and 0 <= picked < len(arts) else None
        if item is not None:
            info = equip_sys.sacrifice_info(item)
            up = '直接满级' if info['skill_levels'] == 'max' else f'+{info["skill_levels"]} 级'
            content.append(c(f'  已选神器: {equip_sys.full_name(item)}  (技能 {up})', 'bright_cyan',
                             bold=True))
        content.extend(_panel_text('请选择要升级的技能 (数字键, 0 = 第 10 个, b 返回上一步):',
                                   'bright_white', width=MAP_W - 4, indent='  '))
        for i, sid in enumerate(game._sacrifice_skill_options(), 1):
            sk = SKILLS[sid]
            lvl = progression.skill_level(p, sid)
            top = progression.max_skill_level(sid, p)
            content.append(c(f'  {_slot_key(i)}. {sk["name"]} Lv.{lvl}/{top}', 'bright_green',
                             bold=True))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_red', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov, footer_key='数字键选择 a/d 翻页 q 取消')


def _monster_traits_text(m):
    """副本情报面板中单个怪物的特性摘要。"""
    parts = [f'技能等级 Lv.{m.skill_level}']
    if m.all_res:
        parts.append(f'全抗性 {m.all_res}')
    if m.divine_amp:
        parts.append(f'神力增幅 {m.divine_amp}')
    if m.divine_bloom:
        parts.append(f'神性绽放 ×{m.divine_bloom}')
    if m.stealth:
        parts.append('隐身 (攻击范围内才显身)')
    if m.revives:
        parts.append(f'复活 ×{m.revives}')
    if m.attack_range > 1:
        parts.append(f'攻击距离 {m.attack_range} 格')
    if m.patrol_radius > 0:
        parts.append(f'区域内游荡 (半径 {m.patrol_radius}, 警戒=视野)')
    return ', '.join(parts)


def _monster_skill_names(m):
    """副本情报面板中怪物的技能名列表 (主动/被动)。"""
    names = []
    seen = set()
    for ab in m.abilities:
        sid = ab.get('id')
        sk = MONSTER_SKILLS.get(sid)
        if not sk or sid in seen:
            continue
        seen.add(sid)
        names.append(f'{sk["name"]}({"主动" if sk["type"] == "active" else "被动"})')
    return names


def _dungeon_info_overlay_lines(game):
    """进入副本时显示的「副本内部敌人信息」面板。"""
    ov = game.overlay
    d = game.dungeon or {}
    info = DUNGEONS.get(d.get('id'), {})
    layer = d.get('layer', 1)
    content = [
        c(f'* 副本【{info.get("name", "副本")}】第 {layer}/2 层 敌人情报 '
          f'(a/d 翻页, 其它键继续)', 'bright_yellow', bold=True),
    ]
    content.extend(_panel_text(info.get('desc', ''), 'cyan', width=MAP_W - 4, indent='  '))
    groups = {}
    for m in game.monsters:
        entry = groups.setdefault(m.name, {'count': 0, 'm': m})
        entry['count'] += 1
    for i, (name, entry) in enumerate(groups.items(), 1):
        m = entry['m']
        grade = GRADES.get(m.grade, {}).get('label', '')
        head = (f'  {i}. {name} ×{entry["count"]} [{grade}] '
                f'生命 {m.max_hp} 攻 {m.atk} 防 {m.df} 经验 {m.xp}')
        content.append(c(head, 'bright_cyan', bold=True))
        content.extend(_panel_text('特性: ' + _monster_traits_text(m), 'gray', width=MAP_W - 4,
                                   indent='       '))
        skills = _monster_skill_names(m)
        if skills:
            content.extend(_panel_text('技能: ' + ', '.join(skills), 'gray', width=MAP_W - 4,
                                       indent='       '))
    if d.get('id') == 'fallen_field':
        content.extend(_panel_text(
            '神性绽放: 每击败一个首领, 同层其余首领永久获得 全抗性/神力增幅 '
            f'+{DIVINE_BLOOM_GAIN[1]} (第 1 层) / +{DIVINE_BLOOM_GAIN[2]} (第 2 层) 并回复一半生命; '
            '首领随机在区域内游荡, 警戒范围 = 视野范围。',
            'bright_magenta', width=MAP_W - 4, indent='  '))
    content.extend(_panel_text(
        '副本没有商店, 第 2 层的楼梯是出口可提前离开; 副本怪物经验与金币减半; 击败第 2 层全部首领即通关。',
        'gray', width=MAP_W - 4, indent='  '))
    if ov.get('note'):
        content.extend(_panel_text(ov['note'], 'bright_red', width=MAP_W - 4, indent='  '))
    return _paged_panel(content, ov, footer_key='a/d 翻页 其它键继续')


def _build_overlay_lines(game):
    ov = game.overlay
    if ov['type'] == 'class':
        return _class_overlay_lines(ov)
    if ov['type'] == 'portal':
        return _portal_overlay_lines(ov)
    if ov['type'] == 'sacrifice':
        return _sacrifice_overlay_lines(game)
    if ov['type'] == 'dungeon_info':
        return _dungeon_info_overlay_lines(game)
    if ov['type'] == 'skill':
        return _skill_overlay_lines(ov, game.player.gold)
    if ov['type'] == 'replace':
        return _replace_overlay_lines(ov, game.player)
    if ov['type'] == 'forge':
        return _forge_overlay_lines(ov, game.player.gold, game.depth)
    if ov['type'] == 'character':
        return _character_overlay_lines(game)
    if ov['type'] == 'bestiary':
        return _bestiary_overlay_lines(game)
    if ov['type'] == 'compare':
        return _compare_overlay_lines(ov, game.player)
    if ov['type'] == 'bag':
        return _bag_overlay_lines(ov, game.player)
    if ov['type'] == 'sell':
        return _sell_overlay_lines(ov, game.player)
    if ov['type'] == 'fusion':
        return _fusion_overlay_lines(ov, game.player)
    return _shop_overlay_lines(ov, game.player.gold, game.depth)


def _depth_label(game):
    """深度显示: 普通层为 '深度 N/30', 副本中附带副本名与层数。"""
    if game.dungeon:
        info = DUNGEONS.get(game.dungeon.get('id'), {})
        return f'{info.get("name", "副本")} {game.dungeon.get("layer", 1)}/2'
    return f'深度 {game.depth}/{MAX_DEPTH}'


def _status_lines(game):
    p = game.player
    cls_name, cls_color = (CLASSES[p.cls]['name'], CLASSES[p.cls]['color']) if p.cls else ('流浪者', 'gray')
    line1 = ' '.join([
        c(_depth_label(game), 'cyan', bold=True),
        c(f'Lv.{p.lvl}', 'bright_yellow', bold=True),
        c(cls_name, cls_color, bold=True),
        _bar_line(p, width=8, gap=' '),
    ])
    line2 = '  '.join([
        c(f'力 {p.attr("strength")} 敏 {p.attr("dexterity")} 智 {p.attr("intellect")}', 'bright_white'),
        c(f'攻 {p.atk}', 'bright_white'),
        c(f'法伤 {p.magic}', 'bright_white'),
        c(f'防 {p.df}', 'bright_white'),
        c(f'金币 {p.gold}', 'yellow'),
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
        if sid is None:
            continue
        sk = SKILLS[sid]
        lvl = progression.skill_level(p, sid)
        cost = skill_sys.skill_cost(sid, lvl)
        cd_left = p.skill_cooldowns.get(sid, 0)
        color = 'bright_cyan' if (p.mp >= cost and cd_left <= 0) else 'gray'
        sep = '  ' if items else ''
        cd_txt = f' CD{cd_left}' if cd_left > 0 else ''
        items.append((f'{sep}[{_slot_key(i)}]{sk["name"]}({cost})Lv{lvl}{cd_txt}', color, False))
    passives = [f'{SKILLS[sid]["name"]}({progression.skill_level(p, sid)})' for sid in p.passive_skills()]
    if passives:
        prefix = '  被动: ' if items else '被动: '
        for i, name in enumerate(passives):
            items.append(((prefix if i == 0 else ', ') + name, 'bright_green', False))
    if p.buffs:
        prefix = '  状态: ' if items else '状态: '
        for i, b in enumerate(p.buffs):
            key = b['key']
            name = BUFF_LABELS.get(key, key)
            if key in ('phys_immune', 'stealth'):
                label = f'{name}({b["turns"]}回合)'
            else:
                label = f'{name}+{b["value"]}%({b["turns"]}回合)'
            items.append(((prefix if i == 0 else ', ') + label, 'bright_yellow', False))
    if p.dot_turns > 0:
        items.append((f'  中毒({p.dot_turns}回合,{p.dot_dmg}伤害)', 'red', False))
    if not items:
        return [c('技能: 升到 5 级后转职并学习技能', 'gray')]
    return _wrap_colored_items(items, MAP_W + 12)


def _monster_hp_lines(game):
    """狂猎之心: 视野内怪物的血条列表 (未拥有该职业技能时不显示)。"""
    p = game.player
    if not p.mod('see_monster_hp'):
        return []
    vis = sorted((m for m in game.monsters
                  if (m.x, m.y) in game.visible and game.monster_revealed(m)),
                 key=lambda m: max(abs(m.x - p.x), abs(m.y - p.y)))
    if not vis:
        return []
    items = []
    for m in vis:
        color = display_color(m.grade, m.kind, m.color)
        items.append((f'{m.name} [{_bar(m.hp, m.max_hp, 8)}] {m.hp}/{m.max_hp}  ', color, False))
    return _wrap_colored_items(items, MAP_W + 12)


def _win_lines(game, prompt=None, entry=None, leaderboard=None):
    """通关结算: 成绩 + 积分 + 署名 (输入/展示) + 积分排行榜 + 作者署名。"""
    p = game.player
    cls_name = CLASSES[p.cls]['name'] if p.cls else '流浪者'
    score = entry['score'] if entry else board_sys.compute_score(p, game.depth)
    out = [
        '',
        c('  ' + '=' * 46, 'bright_yellow'),
        c('    你击败了魔王, 赢得了胜利!', 'bright_yellow', bold=True),
        c('  ' + '=' * 46, 'bright_yellow'),
        c(f'  最终成绩: 等级 {p.lvl} {cls_name}  击杀 {p.kills}  金币 {p.gold}  '
          f'深度 {game.depth}/{MAX_DEPTH}', 'bright_white'),
        c(f'  通关积分: {score}', 'bright_cyan', bold=True),
    ]
    if prompt is not None:
        out.append('')
        out.append(c('  请输入你的署名 (回车确认, 留空 = 无名冒险者):', 'bright_yellow'))
        out.append(c(f'  署名: {prompt}_', 'bright_white', bold=True))
        out.append(' ' + c('直接输入名字后按回车; 退格键删除最后一个字', 'gray'))
        return out
    if entry:
        rank = f' (排行榜第 {entry["rank"]} 名)' if entry.get('rank') else ''
        out.append(c(f'  通关署名: {entry["name"]}{rank}', 'bright_yellow', bold=True))
    if leaderboard:
        out.append(c('  ---- 积分排行榜 ----', 'bright_yellow', bold=True))
        for i, e in enumerate(leaderboard[:LEADERBOARD_SIZE], 1):
            row = (f'  {i}. {e.get("name", "无名冒险者")}  {e.get("score", 0)} 分  '
                   f'Lv.{e.get("lvl", 0)} {e.get("cls", "")}  击杀 {e.get("kills", 0)}  {e.get("date", "")}')
            out.append(c(row, 'bright_green' if e is entry else 'bright_white'))
    out.append(c(f'  游戏署名: {AUTHOR_SIGNATURE}', 'gray'))
    out.append(' ' + c('按 r 重新开始, 按 Ctrl+Q 退出', 'bright_green'))
    return out


# ---------------- 右侧栏 (状态 + 日志): 终端足够宽时启用 ----------------

SIDEBAR_MIN_WIDTH = MAP_W + 2 + 1 + SIDEBAR_W


def _use_sidebar():
    """终端宽度足够时使用「地图在左 + 状态/日志在右」的布局。"""
    return terminal_width() >= SIDEBAR_MIN_WIDTH


def _sidebar_border(width, title=None):
    if title:
        label = f'-- {title} '
        fill = max(0, width - 2 - display_width(label))
        return c('+' + label + '-' * fill + '+', 'gray')
    return c('+' + '-' * (width - 2) + '+', 'gray')


def _sidebar_row(text, width):
    inner = width - 4
    pad = max(0, inner - display_width(strip_ansi(text)))
    return c('|', 'gray') + ' ' + text + ' ' * pad + ' ' + c('|', 'gray')


def _sidebar_bar(label, cur, mx, color, width=6):
    return (c(label + ' ', 'bright_white')
            + c(f'[{_bar(cur, mx, width)}] {cur}/{mx}', color, bold=True))


def _sidebar_bars(p, width=5):
    """血条与蓝条合在一行 (紧凑显示, 给日志留出更多行)。"""
    return (_sidebar_bar('HP', p.hp, p.max_hp, _hp_color(p), width)
            + ' ' + _sidebar_bar('MP', p.mp, p.max_mp, _mp_color(p), width))


def _sidebar_status_lines(game, inner):
    p = game.player
    cls_name, cls_color = (CLASSES[p.cls]['name'], CLASSES[p.cls]['color']) if p.cls else ('流浪者', 'gray')
    lines = [
        c(_depth_label(game), 'cyan', bold=True) + c(f'  Lv.{p.lvl}  ', 'bright_yellow', bold=True)
        + c(cls_name, cls_color, bold=True),
        c(f'力 {p.attr("strength")}  敏 {p.attr("dexterity")}  智 {p.attr("intellect")}', 'bright_white'),
        _sidebar_bars(p),
    ]
    items = [f'攻{p.atk}', f'法{p.magic}', f'防{p.df}', f'命{p.hit_chance}%', f'暴{p.crit_chance}%',
             f'暴伤+{p.mod("crit_mult")}%', f'闪{p.dodge_chance}%', f'减伤{p.mod("dmg_reduce")}%',
             f'法暴{p.mod("spell_crit")}%', f'技暴{p.mod("skill_crit")}%',
             f'法伤+{p.mod("spell_pct")}%', f'经验{p.exp}/{p.exp_next}', f'金币{p.gold}',
             f'药水{p.potions}/{POTION_STACK}', f'蓝药{p.mana_potions}/{POTION_STACK}',
             f'背包{p.bag_slots_used()}/{BAG_CAPACITY}']
    for cid in BUFF_POTION_KEYS:
        n = p.bag_count(cid)
        if n > 0:
            items.append(f'{CONSUMABLES[cid]["name"][:2]}{n}')
    for line in _wrap_items('', items, inner, sep=' '):
        lines.append(c(line.strip(), 'bright_white'))
    return lines


def _sidebar_log_lines(game, rows, inner):
    if rows <= 0:
        return []
    lines = []
    for text, color in list(game.messages):     # 旧 → 新, 最新的显示在下方
        for part in wrap_text(text, inner):
            lines.append(c(part, color))
    return lines[-rows:]


def _sidebar_lines(game):
    """构造右侧栏 (高度 = 地图边框高度): 上半部分状态, 下半部分日志。"""
    width = SIDEBAR_W
    inner = width - 4
    height = MAP_H + 2
    status = _sidebar_status_lines(game, inner)
    max_status = max(1, height - 4)             # 至少给日志留 1 行
    status = status[:max_status]
    log_rows = max(1, height - 3 - len(status))
    rows = [_sidebar_border(width, '状态')]
    for line in status:
        rows.append(_sidebar_row(line, width))
    rows.append(_sidebar_border(width, '日志'))
    logs = _sidebar_log_lines(game, log_rows, inner)
    pad = log_rows - len(logs)
    for i in range(log_rows):
        rows.append(_sidebar_row('' if i < pad else logs[i - pad], width))
    rows.append(_sidebar_border(width))
    return rows


def render_screen(game, end=None, prompt=None, entry=None, leaderboard=None):
    """渲染完整游戏画面。

    end 为 'won' / 'dead' 时附加结算信息; 通关时可用 prompt 显示署名输入,
    或用 entry + leaderboard 显示署名与积分排行榜 (失败不显示排行榜与署名)。

    终端宽度 >= SIDEBAR_MIN_WIDTH 时: 左侧地图/面板 + 右侧「状态 + 日志」侧栏;
    终端较窄时退回上下布局 (顶部状态栏 + 地图 + 地图下方少量日志)。
    """
    p = game.player
    cls_name = CLASSES[p.cls]['name'] if p.cls else '流浪者'
    out = []
    main_rows = list(_build_overlay_lines(game) if game.overlay is not None
                     else _build_map_lines(game))
    if _use_sidebar():
        side = _sidebar_lines(game)
        for i in range(max(len(main_rows), len(side))):
            left = main_rows[i] if i < len(main_rows) else ' ' * (MAP_W + 2)
            right = side[i] if i < len(side) else ' ' * SIDEBAR_W
            out.append(left + ' ' + right)
    else:
        line1, line2, _ = _status_lines(game)
        out.append(line1)
        out.append(line2)
        out.extend(main_rows)
        msgs = list(game.messages)[-TOP_LOG_LINES:]
        for i in range(TOP_LOG_LINES):
            if i < len(msgs):
                text, color = msgs[i]
                out.append(' ' + c(clip_text(text, MAP_W + 12), color))
            else:
                out.append('')

    out.extend(_monster_hp_lines(game))
    out.extend(_skill_lines(game))
    out.append(' ' + c('WASD移动 ~远程 1-9技能 k融合 p/m药水 >下楼 &商人 c属性 b图鉴 i背包 Ctrl+Q退出',
                       'gray'))

    if end == 'won':
        out.extend(_win_lines(game, prompt=prompt, entry=entry, leaderboard=leaderboard))
    elif end == 'dead':
        cause = getattr(game, 'death_cause', '') or '未知'
        out.append('')
        out.append(c('  ' + '=' * 46, 'bright_red'))
        out.append(c(f'    你倒在了地牢第 {game.depth} 层……', 'bright_red', bold=True))
        out.append(c(f'    死因: {cause}', 'bright_red', bold=True))
        out.append(c('  ' + '=' * 46, 'bright_red'))
        out.append(c(f'  最终成绩: 等级 {p.lvl} {cls_name}  击杀 {p.kills}  金币 {p.gold}  深度 {game.depth}/{MAX_DEPTH}', 'bright_white'))
        out.append(' ' + c('按 r 重新开始, 按 Ctrl+Q 退出', 'bright_green'))
    return '\n'.join(out)


def render_continue(game):
    """有存档时的继续游戏询问画面。"""
    p = game.player
    cls_name = CLASSES[p.cls]['name'] if p.cls else '流浪者'
    lines = [
        '',
        '  ' + c('发现存档', 'bright_yellow', bold=True),
        '  ' + c('=' * 40, 'gray'),
        '',
        c(f'  进度: 地牢第 {game.depth}/{MAX_DEPTH} 层   Lv.{p.lvl} {cls_name}   击杀 {p.kills}   '
          f'金币 {p.gold}', 'bright_white'),
        c(f'  生命 {p.hp}/{p.max_hp}   法力 {p.mp}/{p.max_mp}', 'bright_white'),
        '',
        '  ' + c('按 Enter 继续游戏', 'bright_green', bold=True),
        '  ' + c('按 n 放弃存档并开始新游戏', 'bright_white'),
        '  ' + c('按 Ctrl+Q 退出', 'gray'),
    ]
    return '\n'.join(lines)


def render_title():
    lines = [
        '',
        '  ' + c('肉鸽地牢 (Roguelike)', 'bright_yellow', bold=True),
        '  ' + c('=' * 40, 'gray'),
        '',
        '  目标: 深入 30 层地牢, 击败第 30 层的魔王!',
        '',
        '  移动: WASD / 方向键 / hjkl   (朝怪物移动 = 近战攻击)',
        '  远程普攻: ~ 键 (游侠 4 格 / 法师 3 格施法; 战士只能近战)',
        '  技能: 1-9 (0 为第 10 个)',
        '  药水: p 治疗 / m 法力 / g 闪避药剂 / f 暴击药剂 / t 狂暴药剂 / v 铁壁药剂',
        '  商店: 撞向地牢商人 (&)       下楼: > 或 Enter',
        '  属性: c   怪物图鉴: b   背包: i   技能融合: k (法师三转)   退出: Ctrl+Q',
        '',
        '  属性: 力量/敏捷/智力 (升级随机提升, 药剂与装备可加成), 各职业换算比例不同',
        '        生命与力量强相关, 法力/法伤与智力强相关, 防御/闪避/暴击与敏捷强相关',
        '        主属性还会提供命中, 用于抵消怪物的闪避',
        '  伤害: 物理 / 法术 / 真实 三种类型; 怪物有物理抗性、魔免、元素抗性、折射、反射等',
        '        可用 穿透/折射抵抗/反射抵抗 类技能与 碎甲 类技能对抗怪物抗性',
        '  装备: 6 个部位各 1 件; 等阶 白银/黄金/秘银/耀金/紫晶/神器(隐藏); 数值均为 0.5 的整倍数',
        '        越高等阶/品质/强化, 对主属性要求越高; 武器按种类要求不同属性',
        '        换装前会与当前装备对比; 不换的装备进背包, 多余的丢弃或在商店出售(半价)',
        '        可在属性面板装备页按数字键选择背包装备替换',
        '        套装(炎龙/磐石/疾风/奥术/夜影): 集齐 2/4/5 件触发额外属性与特殊效果',
        '  神器: 固定 5000 金币; 低级神器 (普通/优良/卓越) +5 全抗性与 +5 神力增幅,',
        '        高级神器 (完美/绝世) +10/+10; 10 层起出现低级神器, 20 层起出现高级神器;',
        '        拥有英雄后缀, 分通用/限定职业两种, 通关后身上装备的神器改为玩家署名',
        '        (遗失战场的专属职业神器保持英雄之名); 按 s 可神化-献祭: 消耗神器换随机属性、',
        '        永久全抗性/神力增幅与技能升级 (低级 +5 级 / 高级满级), 并回满状态',
        '  升级: 5/12/20 级转职 (每次五选一, 学 2 个技能, 技能栏满可替换); 技能栏 10 个, 技能最高 10 级',
        '        转职后升级属性点更偏向本职业主属性 (战士力量/游侠敏捷/法师智力)',
        '  技能: 达到 3/6/9 级会产生质变 (新词条或延长持续/范围), 同时法力消耗也会提高',
        '        主动技能有冷却: 低级 1 回合 / 高级 2 回合 / 终级 3 回合, 满级后各 -1 回合',
        '        三转 (20 级) 自动获得本系满层职业技能 (不占技能栏, 不可遗忘), 需熟练度 + 大量金币在商店升级',
        '  暴击: 暴击率上限 60%; 技能暴击伤害加成只有普通攻击的一半',
        '  职业: 5 级转职自动获得本命被动(战士/游侠/法师)并赠送视野(法师 +100%)',
        '        二阶/三阶转职解锁职业特色: 血祭技能(狂战士)/防御伤害(盾战士)/照明·净化(奥术师)',
        '        元素体·元素化·元素合体(元素师)/疾风(弓手)/潜行·暗杀(刺客)',
        '        三转自动获得满层职业技能: 复活(战士: 击杀充能后可复活, 冷却长)',
        '        技能融合(法师: 按 k 融合职业技能+非职业技能)/猎杀(游侠: 充能得狂猎神力, 主动消耗 1 点强化下一击)',
        '        主动类满层职业技能固定在 5 号键 (防误触); 转职选项优先给出该职业的特色技能',
        '  背包: 10 格 (每种药水/药剂占 1 格, 每格最多 10 个, 每件装备占 1 格)',
        '        怪物掉落属性药剂(低级/中级/高级)与增益药剂(闪避/暴击/狂暴/铁壁)',
        '  怪物: 技能等级 Lv.1~Lv.30 随层数成长, 每 10 级额外增强 (暴击/技能/全伤害减免)',
        '        远程怪会走位后撤, 近战怪发现后会加速包围; 领主/Boss 会召集同族围攻与持续召唤',
        '        高层怪物射程/视野更强, 会削弱/永久吸取属性/多条命/亡语/酸液地形(限时)',
        '        每 3 层有道中 Boss, Boss 有各自抗性(克制近战/法术/远程), 30 层为魔王',
        '        魔王拥有【魔王之心】: 所有伤害附带 30% 致死判定 + 10 全抗性 + 10 神力增幅',
        '  副本: 10/15/20/25 层的副本守门人被击败后掉落传送门 (踩上去选择是否进入):',
        '        亡灵古牢 / 灵魂之森 / 巨龙巢穴 / 遗失战场; 两层大地图, 无商店, 第 2 层楼梯是出口',
        '        副本怪物为 种族(亡灵/精灵/巨龙) + 职业(弓手/刺客/法师/骑兵/战士), 刺客会隐身',
        '        遗失战场: 堕落·泰坦 ×10 (泰坦种族技能) 与 魔化·传奇英雄 ×6 (传奇之心 + 传奇职业技能)',
        '        遗失战场首领在区域内游荡 (警戒=视野); 同层每陨落一个首领, 其余首领神性绽放:',
        '        全抗性/神力增幅 +2 (第 1 层) / +5 (第 2 层) 并回复一半生命; 进入副本会先显示敌人情报',
        '  商店: 商品按 技能→药剂→装备 排列; 隐藏商品 (神器装备/隐藏技能/隐藏药剂) 概率随层数提升 (30 层 2%)',
        '  探索: 每层行动回合有上限, 超时会流失生命与法力; 商店每层最多刷新次数 = 层数 (1~30 次)',
        '  存档: 每次进入新的一层 / 退出时自动存档, 下次启动可选择继续',
        '',
        '  图例: @ 你  & 商人  > 楼梯(探索后常亮)  O 传送门  ~ 酸液(限时)   r/b/g/x/s/o/G/w/T/d 怪物',
        '        怪物颜色代表难度: 本色=普通 亮青=精英 亮黄=头领 亮红=领主/Boss 亮紫=隐藏Boss',
        '        ! 药水  ? 法力药水  $ 金币  / 装备  C/L/W/P/D/G/T/L Boss 与副本怪物',
        '',
        '  ' + c('按任意键开始 (Ctrl+Q 退出)', 'bright_green'),
    ]
    return '\n'.join(lines)
