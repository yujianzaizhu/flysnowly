# -*- coding: utf-8 -*-
"""终端文本宽度与排版工具 (兼容中文全角字符)。"""

import re
import unicodedata

_ANSI_RE = re.compile(r'\x1b\[[0-9;]*m')
_NO_LINE_START = set('，。、；：！？）》」』】,.;:!?)]}')   # 折行时不让这些标点出现在行首


def _char_width(ch):
    return 2 if unicodedata.east_asian_width(ch) in ('W', 'F') else 1


def display_width(text):
    return sum(_char_width(ch) for ch in text)


def strip_ansi(text):
    return _ANSI_RE.sub('', text)


def wrap_text(text, width):
    """按显示宽度折行 (避免标点落在行首)。"""
    lines = []
    cur = ''
    cur_w = 0
    for ch in text:
        w = _char_width(ch)
        if cur_w + w > width and cur:
            carry = ''
            if ch in _NO_LINE_START and len(cur) > 1:
                carry, cur = cur[-1], cur[:-1]
            lines.append(cur)
            cur = carry + ch
            cur_w = display_width(cur)
            continue
        cur += ch
        cur_w += w
    if cur:
        lines.append(cur)
    return lines or ['']


def clip_text(text, width):
    """按显示宽度截断, 超出时以省略号结尾。"""
    if display_width(text) <= width:
        return text
    out = ''
    w = 0
    for ch in text:
        cw = _char_width(ch)
        if w + cw > width - 1:
            break
        out += ch
        w += cw
    return out + '…'
