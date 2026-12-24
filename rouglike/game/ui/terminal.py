# -*- coding: utf-8 -*-
"""终端底层: ANSI 颜色、屏幕刷新与键盘输入。"""

import os
import sys

COLORS = {
    'red': '31', 'green': '32', 'yellow': '33', 'blue': '34',
    'magenta': '35', 'cyan': '36', 'white': '37', 'gray': '90',
    'bright_red': '91', 'bright_green': '92', 'bright_yellow': '93',
    'bright_blue': '94', 'bright_magenta': '95', 'bright_cyan': '96',
    'bright_white': '97',
}

_COLOR = False
_VT = False
_TTY = False
_STDIN_TTY = False

_ARROW_CODES = {'H': 'UP', 'P': 'DOWN', 'K': 'LEFT', 'M': 'RIGHT'}


def c(text, color=None, bold=False):
    """给文本包裹 ANSI 颜色序列 (未开启颜色时原样返回)。"""
    if not _COLOR or color is None:
        return text
    code = COLORS[color]
    if bold:
        code = '1;' + code
    return '\x1b[%sm%s\x1b[0m' % (code, text)


def is_tty(stream):
    try:
        return stream.isatty()
    except Exception:
        return False


def _enable_windows_vt():
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


def setup_terminal(stdout_tty, stdin_tty, no_color=False):
    """初始化终端能力 (是否支持彩色/ANSI 控制序列)。"""
    global _TTY, _STDIN_TTY, _VT, _COLOR
    _TTY = stdout_tty
    _STDIN_TTY = stdin_tty
    if _TTY:
        _VT = _enable_windows_vt() if os.name == 'nt' else True
    else:
        _VT = False
    _COLOR = (not no_color) and _VT


def clear_terminal():
    if _VT:
        sys.stdout.write('\x1b[2J\x1b[H')
    elif _TTY:
        os.system('cls' if os.name == 'nt' else 'clear')


def draw(screen):
    """绘制一帧画面。

    VT 模式下回到左上角后逐行擦除到行尾 (\x1b[K), 避免上一帧较长行的残留字符
    (旧日志/旧数值) 留在新画面里; 全部写完后 \x1b[J 清掉下方多余的行。
    注意最后一帧行尾不能再额外换行, 否则当画面刚好占满窗口时每帧都会把整个屏幕滚动一行。
    """
    if _VT:
        body = '\r\n'.join(line + '\x1b[K' for line in screen.split('\n'))
        sys.stdout.write('\x1b[?25l\x1b[H' + body + '\x1b[J')
    elif _TTY:
        os.system('cls' if os.name == 'nt' else 'clear')
        sys.stdout.write(screen + '\n')
    else:
        sys.stdout.write(screen + '\n')
    sys.stdout.flush()


def terminal_width(default=120):
    """当前终端列数 (无法获取时返回 default)。"""
    try:
        import shutil
        return shutil.get_terminal_size((default, 30)).columns
    except Exception:
        return default


def restore_terminal():
    if _VT:
        sys.stdout.write('\x1b[?25h\x1b[0m\n')
        sys.stdout.flush()


def read_key():
    """读取一个按键, 返回字符或方向键名 ('UP'/'DOWN'/'LEFT'/'RIGHT')。"""
    if not _STDIN_TTY:
        ch = sys.stdin.read(1)
        return ch if ch else 'q'
    if os.name == 'nt':
        import msvcrt
        ch = msvcrt.getwch()
        if ch in ('\x00', '\xe0'):
            return _ARROW_CODES.get(msvcrt.getwch(), '')
        return ch
    import select
    import termios
    import tty
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        ch = sys.stdin.read(1)
        if ch == '\x1b':
            ready, _, _ = select.select([sys.stdin], [], [], 0.05)
            if ready:
                seq = sys.stdin.read(2)
                return {'[A': 'UP', '[B': 'DOWN', '[C': 'RIGHT', '[D': 'LEFT'}.get(seq, '')
            return 'ESC'
        return ch
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
