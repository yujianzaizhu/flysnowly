# -*- coding: utf-8 -*-
"""命令行应用入口: 标题页 → (继续存档 / 新游戏) → 游戏主循环 → 结算 / 重开。"""

import argparse
import sys

from . import persistence as save
from .game import QUIT_KEY, Game
from .systems import equipment as equip_sys
from .systems import leaderboard
from .ui import terminal
from .ui.render import render_continue, render_screen, render_title
from .ui.text import display_width

MAX_NAME_WIDTH = 16


def ask_continue(saved_game):
    """有存档时询问: 返回 'continue' / 'new' / 'quit'。"""
    while True:
        terminal.draw(render_continue(saved_game))
        key = terminal.read_key()
        if key in ('\r', '\n'):
            return 'continue'
        if key in ('n', 'N'):
            return 'new'
        if key in (QUIT_KEY, '\x03', 'ESC'):
            return 'quit'


def play_game(game, save_path=None):
    """运行一局游戏直到结束 (死亡 / 胜利 / 退出), 返回最终状态。

    进入新的一层、关闭面板、或退出时自动存档 (有覆盖面板打开时跳过)。
    """
    while game.status == 'running':
        terminal.draw(render_screen(game))
        key = terminal.read_key()
        prev_depth = game.depth
        had_overlay = game.overlay is not None
        game.step(key)
        if game.status == 'quit':
            save.save_game(game, save_path)
        elif game.status == 'running' and game.overlay is None:
            if game.depth != prev_depth or had_overlay:
                save.save_game(game, save_path)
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
    parser.add_argument('--new', action='store_true', help='忽略存档, 开始新游戏')
    parser.add_argument('--save-path', default=None, help='存档文件路径 (默认 ~/.rouglike_save.json)')
    args = parser.parse_args(argv)
    save_path = args.save_path

    terminal.setup_terminal(terminal.is_tty(sys.stdout), terminal.is_tty(sys.stdin), no_color=args.no_color)
    try:
        terminal.clear_terminal()
        terminal.draw(render_title())
        if terminal.read_key() in (QUIT_KEY, '\x03'):
            return 0
        game = None
        if not args.new:
            saved = save.load_game(save_path)
            if saved is not None:
                choice = ask_continue(saved)
                if choice == 'quit':
                    return 0
                if choice == 'continue':
                    game = saved
        seed = args.seed
        while True:
            if game is None:
                save.clear_save(save_path)     # 新游戏: 旧存档作废
                game = Game(seed=seed)
            seed = None
            result = play_game(game, save_path)
            if result == 'quit':
                break
            save.clear_save(save_path)         # 死亡 / 通关: 本局存档结束
            if result == 'won':
                name = prompt_signature(game)
                # 通关后: 所有神器的英雄后缀改为玩家署名
                equip_sys.rename_artifacts(game.player, name)
                entry, board = leaderboard.record_win(game, name)
                terminal.draw(render_screen(game, end='won', entry=entry, leaderboard=board))
            else:
                terminal.draw(render_screen(game, end=result))
            if terminal.read_key() not in ('r', 'R'):
                break
            game = None
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        terminal.restore_terminal()
