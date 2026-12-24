# -*- coding: utf-8 -*-
"""命令行应用入口: 标题页 → 游戏主循环 → 结算 / 重开。"""

import argparse
import sys

from .game import Game
from .systems import leaderboard
from .ui import terminal
from .ui.render import render_screen, render_title
from .ui.text import display_width

MAX_NAME_WIDTH = 16


def play_game(game):
    """运行一局游戏直到结束 (死亡 / 胜利 / 退出), 返回最终状态。"""
    while game.status == 'running':
        terminal.draw(render_screen(game))
        game.step(terminal.read_key())
    return game.status


def prompt_signature(game):
    """通关后请玩家输入署名 (回车确认, 留空则使用默认署名)。"""
    typed = ''
    while True:
        terminal.draw(render_screen(game, end='won', prompt=typed))
        key = terminal.read_key()
        if key in ('\r', '\n'):
            break
        if key in ('ESC', '\x1b', '\x03'):
            break
        if key in ('\x08', '\x7f'):
            typed = typed[:-1]
        elif len(key) == 1 and key.isprintable() and display_width(typed) < MAX_NAME_WIDTH:
            typed += key
    return typed.strip()


def main(argv=None):
    parser = argparse.ArgumentParser(description='简易终端肉鸽 (Roguelike) 游戏')
    parser.add_argument('--seed', type=int, default=None, help='随机种子 (用于复现地图)')
    parser.add_argument('--no-color', action='store_true', help='关闭彩色输出')
    args = parser.parse_args(argv)

    terminal.setup_terminal(terminal.is_tty(sys.stdout), terminal.is_tty(sys.stdin), no_color=args.no_color)
    try:
        terminal.clear_terminal()
        terminal.draw(render_title())
        if terminal.read_key() in ('q', 'Q', '\x03'):
            return 0
        seed = args.seed
        while True:
            game = Game(seed=seed)
            seed = None
            result = play_game(game)
            if result == 'quit':
                break
            if result == 'won':
                name = prompt_signature(game)
                entry, board = leaderboard.record_win(game, name)
                terminal.draw(render_screen(game, end='won', entry=entry, leaderboard=board))
            else:
                terminal.draw(render_screen(game, end=result))
            if terminal.read_key() not in ('r', 'R'):
                break
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        terminal.restore_terminal()
