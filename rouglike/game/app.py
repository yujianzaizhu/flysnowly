# -*- coding: utf-8 -*-
"""命令行应用入口: 标题页 → 游戏主循环 → 结算 / 重开。"""

import argparse
import sys

from .game import Game
from .ui import terminal
from .ui.render import render_screen, render_title


def play_game(game):
    """运行一局游戏直到结束 (死亡 / 胜利 / 退出), 返回最终状态。"""
    while game.status == 'running':
        terminal.draw(render_screen(game))
        game.step(terminal.read_key())
    return game.status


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
            terminal.draw(render_screen(game, end=result))
            if terminal.read_key() not in ('r', 'R'):
                break
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        terminal.restore_terminal()
