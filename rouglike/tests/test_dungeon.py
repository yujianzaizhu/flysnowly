# -*- coding: utf-8 -*-
"""地牢生成、指数难度缩放与 Boss 机制数据测试。"""

import random
import unittest
from collections import deque

from game.config import MAP_H, MAP_W, MAX_DEPTH, STAIRS, WALL
from game.core.dungeon import generate_level, make_monster
from game.data.monsters import (GRADES, MONSTER_SKILLS, MONSTER_TEMPLATES, grade_chances)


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
        for seed in range(10):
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
                        self.assertGreater(m.hp, 0)
                    for it in level.items:
                        self.assertNotEqual(level.grid[it.y][it.x], WALL)
                        self.assertIn((it.x, it.y), reach)
                    if depth < MAX_DEPTH:
                        self.assertEqual(level.grid[level.stairs[1]][level.stairs[0]], STAIRS)
                        self.assertIn(level.stairs, reach)
                        self.assertFalse(any(m.is_boss for m in level.monsters))

    def test_no_entity_overlap(self):
        for seed in range(8):
            level = generate_level(random.Random(seed), 5)
            positions = [level.start, level.merchant]
            positions += [(m.x, m.y) for m in level.monsters]
            positions += [(it.x, it.y) for it in level.items]
            self.assertEqual(len(positions), len(set(positions)))

    def test_growth_grows_with_depth(self):
        from game.data.monsters import depth_atk, depth_hp
        tpl = MONSTER_TEMPLATES[0]  # 老鼠, min_depth = 1
        rng = random.Random(1)
        m1 = make_monster(rng, tpl, 1, 0, 0)
        m2 = make_monster(rng, tpl, 2, 0, 0)
        m3 = make_monster(rng, tpl, 3, 0, 0)
        self.assertEqual(m1.hp, tpl[3])
        self.assertEqual(m2.hp, int(round(tpl[3] * depth_hp(2) / depth_hp(1))))
        self.assertEqual(m3.hp, int(round(tpl[3] * depth_hp(3) / depth_hp(1))))
        self.assertGreater(m3.hp, m1.hp)
        self.assertEqual(m3.atk, int(round(tpl[4] * depth_atk(3) / depth_atk(1))))
        # 曲线整体随层数严格增长, 且 30 层比 1 层强很多
        self.assertEqual([depth_hp(d) for d in range(1, MAX_DEPTH + 1)],
                         sorted(depth_hp(d) for d in range(1, MAX_DEPTH + 1)))
        self.assertGreater(depth_hp(MAX_DEPTH) / depth_hp(1), 20)
        self.assertGreater(depth_atk(MAX_DEPTH) / depth_atk(1), 15)

    def test_grades(self):
        tpl = MONSTER_TEMPLATES[2]
        rng = random.Random(2)
        normal = make_monster(rng, tpl, 3, 0, 0, 'normal')
        elite = make_monster(rng, tpl, 3, 0, 0, 'elite')
        head = make_monster(rng, tpl, 3, 0, 0, 'head')
        self.assertGreater(elite.hp, normal.hp)
        self.assertGreater(head.hp, elite.hp)
        self.assertGreater(head.atk, elite.atk)
        self.assertTrue(head.name.startswith('头领'))
        self.assertEqual(GRADES['head']['drop_chance'] > 0, True)
        self.assertEqual(GRADES['elite']['drop_chance'], 0.0)
        self.assertEqual(grade_chances(1), (0.0, 0.0))

    def test_grades_only_appear_from_depth_3(self):
        for seed in range(6):
            rng = random.Random(seed)
            for depth in (1, 2):
                level = generate_level(rng, depth)
                self.assertTrue(all(m.grade == 'normal' for m in level.monsters))

    def test_mid_boss_every_three_depths(self):
        from game.data.monsters import MID_BOSSES
        expected = {d for d in range(3, MAX_DEPTH, 3)}
        self.assertEqual(set(MID_BOSSES), expected)
        for depth in range(1, MAX_DEPTH + 1):
            level = generate_level(random.Random(depth), depth)
            mids = [m for m in level.monsters if m.kind == 'midboss']
            if depth in expected:
                self.assertEqual(len(mids), 1, f'depth {depth}')
                boss = mids[0]
                self.assertEqual(boss.grade, 'lord')
                self.assertFalse(boss.is_boss)
                self.assertGreaterEqual(len(boss.abilities), 1)
                self.assertGreater(boss.enrage_pct, 0)
                self.assertTrue(boss.profile, f'depth {depth} 的 Boss 应有抗性档案')
            else:
                self.assertEqual(len(mids), 0, f'depth {depth}')

    def test_hidden_boss_only_above_depth_3(self):
        found = 0
        for seed in range(30):
            rng = random.Random(seed)
            for depth in range(1, MAX_DEPTH):
                level = generate_level(rng, depth)
                hiddens = [m for m in level.monsters if m.kind == 'hidden_boss']
                if depth <= 3:
                    self.assertEqual(hiddens, [])
                elif hiddens:
                    found += 1
                    self.assertEqual(hiddens[0].grade, 'lord')
                    self.assertFalse(hiddens[0].is_boss)
        self.assertGreater(found, 0)

    def test_final_boss(self):
        level = generate_level(random.Random(1), MAX_DEPTH)
        bosses = [m for m in level.monsters if m.is_boss]
        self.assertEqual(len(bosses), 1)
        boss = bosses[0]
        self.assertEqual(boss.kind, 'final_boss')
        self.assertEqual(boss.grade, 'lord')
        self.assertGreaterEqual(len(boss.summons), 1)
        self.assertGreater(boss.enrage_pct, 0)
        self.assertGreaterEqual(len(boss.abilities), 1)

    def test_monster_skills_applied(self):
        rng = random.Random(3)
        spider = next(t for t in MONSTER_TEMPLATES if t[0] == '巨型蜘蛛')
        m = make_monster(rng, spider, 3, 0, 0)
        self.assertTrue(any(a['id'] == 'venom_bite' for a in m.abilities))
        from game.data.monsters import monster_skill_level, scale_monster_passive
        self.assertEqual(m.skill_level, monster_skill_level(3))
        # 被动技能数值按怪物技能等级 (Lv.1~Lv.30) 缩放, 不再固定为 Lv.1 基础值
        expected_crit = scale_monster_passive('spider_sense', m.skill_level)['crit']
        self.assertEqual(m.crit, expected_crit)
        self.assertGreater(m.crit, MONSTER_SKILLS['spider_sense']['crit'])
        self.assertEqual(m.species_skill, 'venom_bite')
        self.assertEqual(m.race_skill, 'spider_sense')
        self.assertEqual(m.drop_skill, 'race_spider')
        for sk_id in (m.species_skill, m.race_skill):
            self.assertIn(sk_id, MONSTER_SKILLS)

    def test_equipment_ground_items_respect_owned_names(self):
        rng = random.Random(7)
        seen_equip = False
        for _ in range(12):
            level = generate_level(rng, 3, owned_names={'铁剑', '匕首', '短杖'})
            for it in level.items:
                if it.kind == 'equip':
                    seen_equip = True
                    self.assertNotIn(it.payload['name'], {'铁剑', '匕首', '短杖'})
                    self.assertEqual(it.payload['kind'], 'equipment')
        self.assertTrue(seen_equip)

    def test_monster_density_grows_with_depth(self):
        from game.core.dungeon import MONSTER_MAX, monster_count
        counts = [monster_count(d) for d in range(1, MAX_DEPTH)]
        self.assertEqual(counts, sorted(counts))
        self.assertLess(counts[0], counts[-1])
        self.assertEqual(max(counts), MONSTER_MAX)
        # 普通层的实际怪物数量不低于设定值 (含 Boss 只会更多)
        for depth in (1, 5, 9):
            level = generate_level(random.Random(depth), depth)
            normal = [m for m in level.monsters if m.grade in ('normal', 'elite', 'head')]
            self.assertGreaterEqual(len(normal), monster_count(depth))

    def test_grade_chances_scale_with_depth(self):
        elite3, head3 = grade_chances(3)
        elite9, head9 = grade_chances(9)
        elite30, head30 = grade_chances(30)
        self.assertGreater(elite9, elite3)
        self.assertGreater(head9, head3)
        self.assertGreaterEqual(elite30, elite9)
        self.assertLessEqual(elite30, 0.45)
        self.assertLessEqual(head30, 0.18)

    def test_lord_grade_only_in_deep_levels(self):
        from game.data.monsters import LORD_GRADE_MIN_DEPTH
        for seed in range(4):
            for depth in (1, 5, LORD_GRADE_MIN_DEPTH - 1):
                level = generate_level(random.Random(seed), depth)
                self.assertFalse(any(m.grade == 'lord' for m in level.monsters
                                     if m.kind == 'normal'), f'depth {depth}')

    def test_thirty_depths_with_final_boss_at_bottom(self):
        from game.config import MAX_DEPTH as MAX_D
        self.assertEqual(MAX_D, 30)
        for depth in range(1, MAX_D + 1):
            level = generate_level(random.Random(depth), depth)
            self.assertTrue(level.monsters, f'depth {depth} 应有怪物')
        final = generate_level(random.Random(1), MAX_D)
        self.assertTrue(final.is_final)
        self.assertTrue(any(m.is_boss for m in final.monsters))


if __name__ == '__main__':
    unittest.main()
