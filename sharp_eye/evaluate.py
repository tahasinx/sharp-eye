"""
Tests the eye on damage it has never seen: `python -m sharp_eye.evaluate`. Takes a few minutes.

For each product it learns from 24 photos of good ones, then judges others. The method to compare with lays the
picture over in the same way and takes the plain difference from the average good one, which is what many simple
vision systems do. Both set their limit by the same rule.
"""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from .eye import CELLS, STEP, Eye, _peak, lay_over, name_for, square
from .goods import GOODS, Shot, shoot

REPORT = Path(__file__).with_name("report.json")


class Difference:
    def __init__(self, pictures: list[np.ndarray], surface: bool, model: np.ndarray) -> None:
        self.surface, self.model = surface, model
        laid = np.stack([self._lay(p) for p in pictures])
        self.mean = laid.mean(0)
        own = np.array([self._raw(a) for a in laid])
        middle = float(np.median(own))
        width = float(np.median(np.abs(own - middle)) * 1.4826)
        self.limit = max(middle + 6 * max(width, 0.05 * middle), float(own.max()) * 1.2)

    def _lay(self, picture: np.ndarray) -> np.ndarray:
        cut = square(picture)
        return (cut if self.surface else lay_over(cut, self.model)[0]).astype(np.float32)

    def _raw(self, laid: np.ndarray) -> float:
        off = np.abs(laid - self.mean).max(2)
        return _peak(cv2.GaussianBlur(off, (0, 0), 2)[STEP // 2 :: STEP, STEP // 2 :: STEP])

    def score(self, picture: np.ndarray) -> float:
        return self._raw(self._lay(picture)) / self.limit


def _apart(good: np.ndarray, bad: np.ndarray) -> float:
    """How often a damaged one scores above a good one. 1.0 is perfect, 0.5 a coin."""
    return float((good[:, None] < bad[None]).mean() + 0.5 * (good[:, None] == bad[None]).mean())


def _hit(eye: Eye, shot: Shot, look) -> bool:  # type: ignore[no-untyped-def]
    """Whether one of the marked places touches the damage."""
    damage = shot.damage.astype(np.uint8)
    if not eye.surface:
        cut = square(shot.picture)
        # The damage has to be moved in the same way as the picture. Three marks on it show how that was.
        dots = cv2.resize(np.dstack([damage * 255] * 3), (cut.shape[1], cut.shape[0]), interpolation=cv2.INTER_NEAREST)
        damage = _follow(cut, dots, eye.parts["model"])
    small = cv2.resize(damage, (CELLS, CELLS), interpolation=cv2.INTER_AREA) > 0
    small = cv2.dilate(small.astype(np.uint8), np.ones((3, 3), np.uint8))
    return any(
        small[int(r.y * CELLS) : int((r.y + r.h) * CELLS) + 1, int(r.x * CELLS) : int((r.x + r.w) * CELLS) + 1].any() for r in look.regions
    )


def _follow(cut: np.ndarray, dots: np.ndarray, model: np.ndarray) -> np.ndarray:
    original = cv2.warpAffine

    seen: list = []

    def spy(picture, turn, *args, **more):  # type: ignore[no-untyped-def]
        seen.append((turn, args, more))
        return original(picture, turn, *args, **more)

    cv2.warpAffine = spy
    try:
        lay_over(cut, model)
    finally:
        cv2.warpAffine = original
    if not seen:
        return dots[..., 0] // 255
    turn, args, more = seen[0]
    return (original(dots, turn, *args, flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP)[..., 0] > 100).astype(np.uint8)


def _product(job: tuple[int, str, int, int]) -> tuple[str, dict, int, int]:
    number, name, count, seed = job
    kinds, named, asked = GOODS[name][1], 0, 0
    rng = np.random.default_rng([seed, number])
    surface = name == "cloth"
    taught = [shoot(rng, name).picture for _ in range(24)]
    eye = Eye.learn(taught, surface)
    plain = Difference(taught, surface, eye.parts["model"])
    good = [shoot(rng, name).picture for _ in range(count * 2)]
    good_scores, good_plain = np.array([eye.look(p).score for p in good]), np.array([plain.score(p) for p in good])
    clear, faint, clear_plain, faint_plain, places = [], [], [], [], 0
    examples: list[tuple[list[float], str]] = []
    for kind in kinds:
        for i in range(count):
            shot = shoot(rng, name, kind)
            look = eye.look(shot.picture)
            clear.append(look.score)
            clear_plain.append(plain.score(shot.picture))
            places += _hit(eye, shot, look)
            if kind != "chip":
                hard = shoot(rng, name, kind, faint=True).picture
                faint.append(eye.look(hard).score)
                faint_plain.append(plain.score(hard))
            if look.regions and i < 8:
                examples.append((look.regions[0].looks, kind))
    for kind in kinds:
        for _ in range(count // 4):
            regions = eye.look(shoot(rng, name, kind).picture).regions
            if regions:
                guess = name_for(regions[0].looks, examples)
                asked += 1
                named += guess is not None and guess[0] == kind
    c, f, p, q = (np.array(v) for v in (clear, faint, clear_plain, faint_plain))
    result = {
        "found": float((c > 1).mean()),
        "faint": float((f > 1).mean()),
        "false": float((good_scores > 1).mean()),
        "apart": _apart(good_scores, f),
        "place": places / len(clear),
        "plain_found": float((p > 1).mean()),
        "plain_faint": float((q > 1).mean()),
        "plain_false": float((good_plain > 1).mean()),
        "plain_apart": _apart(good_plain, q),
    }
    return name, result, named, asked


def evaluate(count: int = 100, seed: int = 900) -> dict:
    with ProcessPoolExecutor() as pool:
        done = list(pool.map(_product, [(i, name, count, seed) for i, name in enumerate(GOODS)]))
    products = {name: result for name, result, _, _ in done}
    return {
        "good": count * 2 * len(GOODS),
        "damaged": sum(len(k) for _, k, _ in GOODS.values()) * count,
        "faint_ones": sum(len(set(k) - {"chip"}) for _, k, _ in GOODS.values()) * count,
        "taught": 24,
        "named": sum(n for _, _, n, _ in done) / sum(n for _, _, _, n in done),
        "products": products,
        **{k: float(np.mean([p[k] for p in products.values()])) for k in next(iter(products.values()))},
    }


if __name__ == "__main__":
    report = evaluate()
    REPORT.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))
