# -*- coding: utf-8 -*-
"""通关积分排行榜与署名 (输入 / 展示 / 落盘) 测试。"""

import json
import os
import tempfile
import unittest
from unittest import mock

from game import Game
from game.config import AUTHOR_SIGNATURE
from game.systems import leaderboard
from game.ui import render, terminal
from game.ui.text import strip_ansi


class LeaderboardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, 'scores.json')

    def tearDown(self):
        for name in os.listdir(self.tmp):
            os.remove(os.path.join(self.tmp, name))
        os.rmdir(self.tmp)
        terminal._COLOR = False

    def _win_game(self, seed=1):
        g = Game(seed=seed)
        g.depth = 10
        g.player.lvl = 19
        g.player.kills = 90
        g.player.gold = 500
        g.player.cls = 'wargod'
        return g

    def test_compute_score_rewards_progress(self):
        g = self._win_game(1)
        base = leaderboard.compute_score(g.player, g.depth)
        self.assertGreater(base, 0)
        g.player.kills += 10
        self.assertGreater(leaderboard.compute_score(g.player, g.depth), base)

    def test_save_and_load_ranking(self):
        entry, board = leaderboard.record_win(self._win_game(1), '阿尔法', path=self.path)
        self.assertEqual(entry['name'], '阿尔法')
        self.assertEqual(entry['rank'], 1)
        self.assertEqual(board[0]['name'], '阿尔法')

        g2 = self._win_game(2)
        g2.player.kills = 10   # 分数更低
        entry2, board2 = leaderboard.record_win(g2, '', path=self.path)
        self.assertEqual(entry2['name'], leaderboard.DEFAULT_NAME)
        self.assertEqual(entry2['rank'], 2)
        self.assertEqual(board2[0]['name'], '阿尔法')

        loaded = leaderboard.load_scores(self.path)
        self.assertEqual([e['name'] for e in loaded[:2]], ['阿尔法', leaderboard.DEFAULT_NAME])
        with open(self.path, encoding='utf-8') as f:
            self.assertIsInstance(json.load(f), list)

    def test_corrupt_or_missing_file_yields_empty_board(self):
        with open(self.path, 'w', encoding='utf-8') as f:
            f.write('{oops')
        self.assertEqual(leaderboard.load_scores(self.path), [])
        self.assertEqual(leaderboard.load_scores(os.path.join(self.tmp, 'missing.json')), [])

    def test_win_screen_shows_signature_and_board(self):
        g = self._win_game(3)
        entry, board = leaderboard.record_win(g, '测试勇者', path=self.path)
        frame = strip_ansi(render.render_screen(g, end='won', entry=entry, leaderboard=board))
        self.assertIn('赢得了胜利', frame)
        self.assertIn('通关积分:', frame)
        self.assertIn('通关署名: 测试勇者', frame)
        self.assertIn('积分排行榜', frame)
        self.assertIn('游戏署名: ' + AUTHOR_SIGNATURE, frame)
        self.assertIn('按 r 重新开始', frame)

    def test_win_prompt_screen(self):
        g = self._win_game(4)
        frame = strip_ansi(render.render_screen(g, end='won', prompt='勇者'))
        self.assertIn('请输入你的署名', frame)
        self.assertIn('署名: 勇者_', frame)

    def test_dead_screen_has_no_board_or_signature(self):
        g = Game(seed=5)
        g.status = 'dead'
        frame = strip_ansi(render.render_screen(g, end='dead'))
        self.assertIn('你倒在了地牢', frame)
        self.assertIn('最终成绩', frame)
        self.assertNotIn('积分排行榜', frame)
        self.assertNotIn('游戏署名', frame)
        self.assertNotIn('通关署名', frame)

    def test_prompt_signature_reads_keys(self):
        from game import app
        g = self._win_game(5)
        keys = iter(['a', 'b', '\x7f', 'c', '\r'])
        with mock.patch.object(terminal, 'read_key', lambda: next(keys)), \
                mock.patch.object(terminal, 'draw', lambda screen: None):
            name = app.prompt_signature(g)
        self.assertEqual(name, 'ac')

    def test_prompt_signature_default_when_empty(self):
        from game import app
        g = self._win_game(6)
        keys = iter(['\r'])
        with mock.patch.object(terminal, 'read_key', lambda: next(keys)), \
                mock.patch.object(terminal, 'draw', lambda screen: None):
            name = app.prompt_signature(g)
        entry, _board = leaderboard.record_win(g, name, path=self.path)
        self.assertEqual(entry['name'], leaderboard.DEFAULT_NAME)


if __name__ == '__main__':
    unittest.main()
