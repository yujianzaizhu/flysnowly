# -*- coding: utf-8 -*-
"""地牢生成不变量测试。"""

import random
import unittest
from collections import deque

from game.config import MAP_H, MAP_W, MAX_DEPTH, STAIRS, WALL
from game.core.dungeon import generate_level, make_monster
from game.data.monsters import DEPTH_SCALE, MONSTER_TEMPLATES


def _reachable(grid, start):
    seen = {start}
    q = deque([start])
    while q:
        x, y = q.popleft()
        for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            nx, ny = x + dx, y + dy
            if (nx, ny) in seen:
                continue
            if 0 <= nx < MAP_W and 0 <= ny < MAP_H and grid[ny][nx] != WALL:
                seen.add((nx, ny))
                q.append((nx, ny))
    return seen


class DungeonTest(unittest.TestCase):
    def test_level_invariants_across_seeds(self):
        for seed in range(15):
            rng = random.Random(seed)
            for depth in range(1, MAX_DEPTH + 1):
                level = generate_level(rng, depth)
                with self.subTest(seed=seed, depth=depth):
                    self.assertNotEqual(level.grid[level.start[1]][level.start[0]], WALL)
                    reach = _reachable(level.grid, level.start)
                    self.assertIn(level.merchant, reach)
                    for m in level.monsters:
                        self.assertNotEqual(level.grid[m.y][m.x], WALL)
                        self.assertIn((m.x, m.y), reach)
                        self.assertGreater(m.gold, 0)
                    for it in level.items:
                        self.assertNotEqual(level.grid[it.y][it.x], WALL)
                        self.assertIn((it.x, it.y), reach)
                    if depth < MAX_DEPTH:
                        self.assertNotEqual(level.grid[level.stairs[1]][level.stairs[0]], WALL)
                        self.assertIn(level.stairs, reach)
                        self.assertFalse(any(m.is_boss for m in level.monsters))
                        self.assertGreaterEqual(len(level.monsters), 3)
                    else:
                        self.assertTrue(level.is_final)
                        bosses = [m for m in level.monsters if m.is_boss]
                        self.assertEqual(len(bosses), 1)
                        self.assertIn((bosses[0].x, bosses[0].y), reach)

    def test_no_entity_overlap(self):
        for seed in range(10):
            level = generate_level(random.Random(seed), 5)
            positions = [level.start, level.merchant]
            positions += [(m.x, m.y) for m in level.monsters]
            positions += [(it.x, it.y) for it in level.items]
            self.assertEqual(len(positions), len(set(positions)))

    def test_stairs_tile_marked(self):
        rng = random.Random(3)
        for _ in range(5):
            level = generate_level(rng, 2)
            sx, sy = level.stairs
            self.assertEqual(level.grid[sy][sx], STAIRS)

    def test_depth_scaling(self):
        tpl = MONSTER_TEMPLATES[0]  # min_depth = 1
        rng = random.Random(1)
        m1 = make_monster(rng, tpl, 1, 0, 0)
        m3 = make_monster(rng, tpl, 3, 0, 0)
        self.assertEqual(m1.hp, tpl[3])
        self.assertEqual(m3.hp, int(tpl[3] * (1 + DEPTH_SCALE * 2)))
        self.assertEqual(m3.atk, int(tpl[4] * (1 + DEPTH_SCALE * 2)))


if __name__ == '__main__':
    unittest.main()
