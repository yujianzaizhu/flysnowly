# -*- coding: utf-8 -*-
"""几何与基础坐标工具。"""

from dataclasses import dataclass

DIRS = {
    'w': (0, -1), 'UP': (0, -1), 'k': (0, -1),
    's': (0, 1), 'DOWN': (0, 1), 'j': (0, 1),
    'a': (-1, 0), 'LEFT': (-1, 0), 'h': (-1, 0),
    'd': (1, 0), 'RIGHT': (1, 0), 'l': (1, 0),
}


def bresenham(x0, y0, x1, y1):
    """返回 (x0, y0) 到 (x1, y1) 的完整整数格点列表 (含两端)。"""
    points = []
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    while True:
        points.append((x0, y0))
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x0 += sx
        if e2 < dx:
            err += dx
            y0 += sy
    return points


def chebyshev(x0, y0, x1, y1):
    return max(abs(x1 - x0), abs(y1 - y0))


def manhattan(x0, y0, x1, y1):
    return abs(x1 - x0) + abs(y1 - y0)


@dataclass
class Room:
    x: int
    y: int
    w: int
    h: int

    def center(self):
        return (self.x + self.w // 2, self.y + self.h // 2)

    def intersects(self, other):
        return not (self.x + self.w + 1 <= other.x or other.x + other.w + 1 <= self.x or
                    self.y + self.h + 1 <= other.y or other.y + other.h + 1 <= self.y)

    def contains(self, x, y):
        return self.x <= x < self.x + self.w and self.y <= y < self.y + self.h
