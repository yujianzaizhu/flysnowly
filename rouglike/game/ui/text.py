# -*- coding: utf-8 -*-
"""终端文本宽度与排版工具 (兼容中文全角字符)。"""

import re
import unicodedata

_ANSI_RE = re.compile(r'\x1b\[[0-9;]*m')


def _char_width(ch):
    return 2 if unicodedata.east_asian_width(ch) in ('W', 'F') else 1


def display_width(text):
    return sum(_char_width(ch) for ch in text)


def strip_ansi(text):
    return _ANSI_RE.sub('', text)


def wrap_text(text, width):
    """按显示宽度折行。"""
    lines = []
    cur = ''
    cur_w = 0
    for ch in text:
        w = _char_width(ch)
        if cur_w + w > width and cur:
            lines.append(cur)
            cur, cur_w = '', 0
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
