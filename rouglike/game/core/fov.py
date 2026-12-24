# -*- coding: utf-8 -*-
"""视野 (FOV) 计算。"""

from ..config import MAP_W, MAP_H, WALL
from .geometry import bresenham


def has_los(grid, x0, y0, x1, y1):
    """两点之间是否有视线 (中间格不能是墙; 目标格本身可以是墙)。"""
    for x, y in bresenham(x0, y0, x1, y1)[1:-1]:
        if grid[y][x] == WALL:
            return False
    return True


def compute_visible(grid, px, py, radius):
    """以 (px, py) 为中心, 返回半径内可见格集合。"""
    vis = set()
    for y in range(max(0, py - radius), min(MAP_H, py + radius + 1)):
        for x in range(max(0, px - radius), min(MAP_W, px + radius + 1)):
            if (x - px) ** 2 + (y - py) ** 2 <= radius * radius and has_los(grid, px, py, x, y):
                vis.add((x, y))
    return vis
