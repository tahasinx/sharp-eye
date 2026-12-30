"""
Draws products on a conveyor, good ones and damaged ones, with the place of the damage.

Four invented products stand for four kinds of work: a printed cap (round, shiny, small print), a carton label
(lots of print), a machined plate (holes and edges) and woven cloth (no place of its own, only a pattern).
"""

from collections.abc import Callable
from dataclasses import dataclass, field

import cv2
import numpy as np

SIZE = 480
Rng = np.random.Generator


@dataclass
class Shot:
    picture: np.ndarray  # RGB
    damage: np.ndarray  # where it is damaged
    kind: str | None = None
    extra: dict = field(default_factory=dict)


def _canvas(color: tuple[int, int, int]) -> np.ndarray:
    return np.full((SIZE * 2, SIZE * 2, 3), color, np.uint8)


def _text(
    a: np.ndarray, text: str, x: int, y: int, size: float, color: tuple[int, int, int], thick: int = 4, font: int = cv2.FONT_HERSHEY_DUPLEX
) -> None:
    (w, _), _ = cv2.getTextSize(text, font, size, thick)
    cv2.putText(a, text, (x - w // 2, y), font, size, color, thick, cv2.LINE_AA)


def cap() -> tuple[np.ndarray, np.ndarray]:
    a, mask, c = _canvas((0, 0, 0)), np.zeros((SIZE * 2, SIZE * 2), np.uint8), (SIZE, SIZE)
    cv2.circle(mask, c, 372, 255, -1, cv2.LINE_AA)
    cv2.circle(a, c, 372, (18, 92, 150), -1, cv2.LINE_AA)
    for i in range(72):
        t = i * np.pi / 36
        p, q = (int(SIZE + r * np.cos(t)) for r in (338, 370)), (int(SIZE + r * np.sin(t)) for r in (338, 370))
        (x1, x2), (y1, y2) = tuple(p), tuple(q)
        cv2.line(a, (x1, y1), (x2, y2), (10, 62, 108), 7, cv2.LINE_AA)
    cv2.circle(a, c, 332, (26, 112, 178), -1, cv2.LINE_AA)
    cv2.circle(a, c, 300, (238, 243, 246), 6, cv2.LINE_AA)
    cv2.ellipse(a, (SIZE, SIZE - 40), (120, 120), 0, 200, 340, (238, 243, 246), 16, cv2.LINE_AA)
    drop = np.array([[SIZE, SIZE - 150], [SIZE - 62, SIZE - 30], [SIZE + 62, SIZE - 30]])
    cv2.fillPoly(a, [drop], (238, 243, 246), cv2.LINE_AA)
    cv2.circle(a, (SIZE, SIZE - 8), 66, (238, 243, 246), -1, cv2.LINE_AA)
    _text(a, "SURMA", SIZE, SIZE + 160, 2.6, (238, 243, 246), 9)
    _text(a, "SPRING WATER", SIZE, SIZE + 214, 1.05, (238, 243, 246), 3)
    return a, mask


def label() -> tuple[np.ndarray, np.ndarray]:
    a, mask = _canvas((0, 0, 0)), np.zeros((SIZE * 2, SIZE * 2), np.uint8)
    cv2.rectangle(mask, (90, 190), (870, 770), 255, -1)
    cv2.rectangle(a, (90, 190), (870, 770), (244, 240, 230), -1)
    cv2.rectangle(a, (90, 190), (870, 330), (196, 62, 38), -1)
    _text(a, "NODI BISCUITS", SIZE, 286, 2.1, (250, 246, 236), 7)
    _text(a, "Ginger & Cardamom", 350, 408, 1.35, (70, 44, 30), 4)
    for i, w in enumerate((420, 470, 380, 440, 300)):
        for x in range(130, 130 + w, 46):
            cv2.rectangle(a, (x, 446 + i * 30), (x + 34, 456 + i * 30), (110, 92, 78), -1)
    cv2.circle(a, (735, 450), 84, (222, 158, 44), -1, cv2.LINE_AA)
    _text(a, "250 g", 735, 466, 1.5, (70, 44, 30), 5)
    bars, x = np.random.default_rng(5), 590
    while x < 830:
        w = int(bars.integers(3, 11))
        cv2.rectangle(a, (x, 600), (x + w, 710), (20, 20, 20), -1)
        x += w + int(bars.integers(4, 11))
    _text(a, "BEST BEFORE 06.2027", 300, 706, 1.05, (30, 26, 24), 3)
    return a, mask


def plate() -> tuple[np.ndarray, np.ndarray]:
    a, mask = _canvas((0, 0, 0)), np.zeros((SIZE * 2, SIZE * 2), np.uint8)
    body = np.array([[170, 230], [690, 230], [810, 350], [810, 740], [170, 740]])
    cv2.fillPoly(mask, [body], 255, cv2.LINE_AA)
    cv2.fillPoly(a, [body], (158, 164, 168), cv2.LINE_AA)
    grain = np.random.default_rng(3).normal(0, 1, (SIZE * 2, 1)).repeat(SIZE * 2, 1)
    a = np.clip(a + (cv2.GaussianBlur(grain, (1, 5), 0) * 5)[..., None], 0, 255).astype(np.uint8)
    cv2.polylines(a, [body], True, (205, 210, 212), 6, cv2.LINE_AA)
    for x, y, r in ((260, 320, 34), (260, 650, 34), (720, 650, 34), (640, 320, 34), (490, 485, 92)):
        cv2.circle(a, (x, y), r + 9, (196, 201, 204), -1, cv2.LINE_AA)
        cv2.circle(a, (x, y), r, (38, 40, 44), -1, cv2.LINE_AA)
    cv2.rectangle(a, (335, 636), (640, 664), (52, 54, 58), -1)
    _text(a, "KM-24", 490, 350, 1.2, (96, 100, 104), 5)
    return a, mask


def cloth(rng: Rng) -> tuple[np.ndarray, np.ndarray]:
    y, x = np.mgrid[0 : SIZE * 2, 0 : SIZE * 2].astype(np.float32)
    step, sx, sy = 26.0, float(rng.uniform(0, 100)), float(rng.uniform(0, 100))
    over = ((np.floor((x + sx) / step) + np.floor((y + sy) / step)) % 3) == 0
    warp = np.abs(np.sin((x + sx) * np.pi / step))
    weft = np.abs(np.sin((y + sy) * np.pi / step))
    light = np.where(over, 0.62 + 0.38 * warp, 0.42 + 0.34 * weft)
    a = light[..., None] * np.array([64, 104, 168], np.float32) + np.where(over, 14, 0)[..., None]
    a += cv2.GaussianBlur(rng.normal(0, 1, (SIZE * 2, SIZE * 2)).astype(np.float32), (0, 0), 1.2)[..., None] * 9
    return np.clip(a, 0, 255).astype(np.uint8), np.full((SIZE * 2, SIZE * 2), 255, np.uint8)


# What can go wrong. Each draws on the product and returns where.
def scratch(a: np.ndarray, mask: np.ndarray, rng: Rng) -> np.ndarray:
    x, y = _inside(mask, rng, 60)
    way, points = float(rng.uniform(0, 2 * np.pi)), [(x, y)]
    for _ in range(int(rng.integers(5, 11))):
        way += float(rng.normal(0, 0.16))
        x, y = x + int(26 * np.cos(way)), y + int(26 * np.sin(way))
        points.append((x, y))
    where = np.zeros(mask.shape, np.uint8)
    cv2.polylines(where, [np.array(points)], False, 255, int(rng.integers(4, 9)), cv2.LINE_AA)
    where = cv2.bitwise_and(where, mask)
    under = a[where > 0].mean() if (where > 0).any() else 128
    tone = np.array([225, 228, 230]) if under < 150 else np.array([92, 90, 88])
    _mix(a, where, tone, 0.85)
    return where


def stain(a: np.ndarray, mask: np.ndarray, rng: Rng) -> np.ndarray:
    x, y = _inside(mask, rng, 50)
    where = np.zeros(mask.shape, np.uint8)
    for _ in range(int(rng.integers(2, 6))):
        cv2.ellipse(
            where,
            (x + int(rng.normal(0, 16)), y + int(rng.normal(0, 16))),
            tuple(int(v) for v in rng.integers(12, 40, 2)),
            float(rng.uniform(0, 180)),
            0,
            360,
            255,
            -1,
        )
    where = cv2.bitwise_and(cv2.GaussianBlur(where, (0, 0), 5), mask)
    _mix(a, where, np.array([(74, 52, 30), (30, 34, 30), (120, 86, 40)][int(rng.integers(3))]), float(rng.uniform(0.45, 0.8)))
    return where


def chip(a: np.ndarray, mask: np.ndarray, rng: Rng) -> np.ndarray:
    """A piece broken off the edge."""
    edge = cv2.morphologyEx(mask, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    ys, xs = np.nonzero(edge > 100)
    i = int(rng.integers(len(xs)))
    where = np.zeros(mask.shape, np.uint8)
    r = float(rng.uniform(22, 48))
    ring = [
        (int(xs[i] + r * rng.uniform(0.6, 1.2) * np.cos(t)), int(ys[i] + r * rng.uniform(0.6, 1.2) * np.sin(t)))
        for t in np.linspace(0, 2 * np.pi, 11)[:-1]
    ]
    cv2.fillPoly(where, [np.array(ring)], 255, cv2.LINE_AA)
    where = cv2.bitwise_and(where, mask)
    mask[where > 127] = 0
    return where


def faded(a: np.ndarray, mask: np.ndarray, rng: Rng) -> np.ndarray:
    """Print that did not come out: the ink is missing in a patch that has some."""
    grey = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)
    busy = cv2.blur(cv2.Canny(grey, 60, 160), (90, 90)) * (cv2.erode(mask, np.ones((40, 40), np.uint8)) > 0)
    ys, xs = np.nonzero(busy > 0.55 * busy.max())
    i = int(rng.integers(len(xs)))
    where = np.zeros(mask.shape, np.uint8)
    cv2.ellipse(
        where, (int(xs[i]), int(ys[i])), (int(rng.integers(38, 80)), int(rng.integers(28, 60))), float(rng.uniform(0, 180)), 0, 360, 255, -1
    )
    where = cv2.GaussianBlur(where, (0, 0), 6)
    around = a[(where > 100) & (mask > 0)]
    # The colour under the print is the commonest one there.
    values, counts = np.unique(around // 24, axis=0, return_counts=True)
    ground = around[(around // 24 == values[counts.argmax()]).all(1)].mean(0)
    _mix(a, cv2.bitwise_and(where, mask), ground, 0.95)
    return where


def blocked(a: np.ndarray, mask: np.ndarray, rng: Rng) -> np.ndarray:
    """A hole that was never drilled."""
    x, y = [(260, 320), (260, 650), (720, 650), (640, 320)][int(rng.integers(4))]
    where = np.zeros(mask.shape, np.uint8)
    cv2.circle(where, (x, y), 44, 255, -1, cv2.LINE_AA)
    _mix(a, where, np.array([160, 166, 170]), 1.0)
    return where


def broken(a: np.ndarray, mask: np.ndarray, rng: Rng) -> np.ndarray:
    """A thread that is missing over some length."""
    where = np.zeros(mask.shape, np.uint8)
    at, start, long = int(rng.integers(140, 820)), int(rng.integers(120, 560)), int(rng.integers(150, 340))
    box = (at, start, at + 20, start + long) if rng.random() < 0.5 else (start, at, start + long, at + 20)
    cv2.rectangle(where, box[:2], box[2:], 255, -1)
    _mix(a, cv2.GaussianBlur(where, (0, 0), 3), np.array([24, 32, 50]), 0.85)
    return where


def hole(a: np.ndarray, mask: np.ndarray, rng: Rng) -> np.ndarray:
    x, y = _inside(mask, rng, 60)
    where = np.zeros(mask.shape, np.uint8)
    cv2.ellipse(
        where, (x, y), (int(rng.integers(14, 34)), int(rng.integers(12, 26))), float(rng.uniform(0, 180)), 0, 360, 255, -1, cv2.LINE_AA
    )
    _mix(a, where, np.array([16, 17, 20]), 1.0)
    return where


def _inside(mask: np.ndarray, rng: Rng, margin: int) -> tuple[int, int]:
    ys, xs = np.nonzero(cv2.erode(mask, np.ones((margin, margin), np.uint8), borderValue=0) > 200)
    i = int(rng.integers(len(xs)))
    return int(xs[i]), int(ys[i])


def _mix(a: np.ndarray, where: np.ndarray, tone: np.ndarray, much: float) -> None:
    w = (where.astype(np.float32) / 255 * much)[..., None]
    a[:] = np.clip(a * (1 - w) + np.asarray(tone, np.float32) * w, 0, 255).astype(np.uint8)


GOODS: dict[str, tuple[Callable, dict[str, Callable], tuple[int, int, int]]] = {
    "cap": (cap, {"scratch": scratch, "stain": stain, "chip": chip, "faded": faded}, (62, 66, 70)),
    "label": (label, {"scratch": scratch, "stain": stain, "chip": chip, "faded": faded}, (70, 78, 74)),
    "plate": (plate, {"scratch": scratch, "stain": stain, "chip": chip, "blocked": blocked}, (34, 38, 46)),
    "cloth": (cloth, {"stain": stain, "broken": broken, "hole": hole, "scratch": scratch}, (0, 0, 0)),
}


def shoot(rng: Rng, name: str, damage: str | None = None, *, light: float | None = None, blur: float = 0.0, faint: bool = False) -> Shot:
    """One photo: the product never lies quite the same, and the light is never quite the same."""
    draw, damages, belt = GOODS[name]
    a, mask = draw(rng) if name == "cloth" else draw()
    clean = a.copy()
    where = damages[damage](a, mask, rng) if damage else np.zeros(mask.shape, np.uint8)
    if faint:
        # Hardly there: what a tired person would let through.
        a = cv2.addWeighted(clean, 1 - (much := float(rng.uniform(0.2, 0.45))), a, much, 0)
    big = SIZE * 2
    turn = cv2.getRotationMatrix2D((SIZE, SIZE), float(rng.normal(0, 2.2)), float(rng.normal(0.98, 0.008)))
    turn[:, 2] += rng.normal(0, 9, 2)
    if name == "cloth":
        turn = cv2.getRotationMatrix2D((SIZE, SIZE), float(rng.normal(0, 1.0)), 1.06)
    a, mask, where = (cv2.warpAffine(v, turn, (big, big), flags=cv2.INTER_AREA) for v in (a, mask, where))
    floor = (
        np.full((big, big, 3), belt, np.float32)
        + cv2.resize(rng.normal(0, 3.2, (big // 6, big // 6)).astype(np.float32), (big, big))[..., None]
    )
    shade = (
        cv2.GaussianBlur(cv2.warpAffine(mask, np.array([[1, 0, 12], [0, 1, 14]], np.float32), (big, big)), (0, 0), 13).astype(np.float32)
        / 255
    )
    floor *= 1 - 0.55 * shade[..., None]
    m = mask.astype(np.float32)[..., None] / 255
    out = floor * (1 - m) + a * m
    y, x = np.mgrid[0:big, 0:big].astype(np.float32) / big
    way = float(rng.normal(0.8, 0.12))
    gleam = 1 + 0.13 * (np.cos(way) * (0.5 - x) + np.sin(way) * (0.5 - y))
    out *= (gleam * (light if light is not None else float(rng.normal(1.0, 0.045))))[..., None]
    out = cv2.resize(out, (SIZE, SIZE), interpolation=cv2.INTER_AREA)
    if blur:
        out = cv2.GaussianBlur(out, (0, 0), blur)
    out += rng.normal(0, 2.6, out.shape)
    return Shot(np.clip(out, 0, 255).astype(np.uint8), cv2.resize(where, (SIZE, SIZE), interpolation=cv2.INTER_AREA) > 60, damage)
