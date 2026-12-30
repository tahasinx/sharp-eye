"""
Learns what good looks like from a few photos, and finds what does not fit.

No photo of a defect is needed. The picture is laid over the first good one, cut into small cells, and each cell is
described by its colour, edges and texture. For every cell the eye knows the usual values and how they move together,
so a gleam that is always there is no surprise and a faint scratch where nothing ever changes is a big one. For cloth
and other surfaces without a fixed place it compares every cell with all kinds of good cells instead.
"""

import io
from dataclasses import dataclass, field

import cv2
import numpy as np

from .errors import RuleError

SIDE = 384
STEP = 4
CELLS = SIDE // STEP
FEW, MANY = 10, 60
Picture = np.ndarray


@dataclass
class Region:
    """A damaged place, in shares of the picture."""

    x: float
    y: float
    w: float
    h: float
    score: float
    looks: list[float] = field(default_factory=list)


@dataclass
class Look:
    verdict: str  # good, bad, unsure
    score: float  # 1.0 is the limit
    reason: str | None = None  # why it cannot say: dark, bright, blurred, other
    regions: list[Region] = field(default_factory=list)
    heat: np.ndarray | None = None  # cells, 1.0 is the limit
    picture: Picture | None = None  # laid straight


def open_picture(content: bytes) -> Picture:
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        picture = Image.open(io.BytesIO(content))
        if picture.format not in ("JPEG", "PNG", "WEBP", "BMP"):
            raise RuleError("picture.type")
        picture.draft("RGB", (SIDE * 3, SIDE * 3))
        return np.asarray(ImageOps.exif_transpose(picture).convert("RGB"))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError) as e:
        raise RuleError("picture.broken") from e


def square(picture: Picture) -> Picture:
    """The middle of the picture, always the same size."""
    height, width = picture.shape[:2]
    side = min(height, width)
    top, left = (height - side) // 2, (width - side) // 2
    cut = picture[top : top + side, left : left + side]
    return cv2.resize(cut, (SIDE, SIDE), interpolation=cv2.INTER_AREA if side > SIDE else cv2.INTER_CUBIC)


def _grey(picture: Picture) -> np.ndarray:
    return cv2.GaussianBlur(cv2.cvtColor(picture, cv2.COLOR_RGB2GRAY), (0, 0), 1.2)


def sharpness(picture: Picture) -> float:
    return float(cv2.Laplacian(cv2.GaussianBlur(cv2.cvtColor(picture, cv2.COLOR_RGB2GRAY), (0, 0), 1.0), cv2.CV_32F).var())


def lay_over(picture: Picture, model: np.ndarray) -> tuple[Picture, float, np.ndarray]:
    """Moves and turns the picture until it covers the first good one. Gives how well it fits, and the cells it fills."""
    small = cv2.resize(_grey(picture), None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA).astype(np.float32)
    goal = cv2.resize(model, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA).astype(np.float32)
    best, fit = np.eye(2, 3, dtype=np.float32), -1.0
    starts = [np.eye(2, 3, dtype=np.float32)]
    (dx, dy), _ = cv2.phaseCorrelate(goal, small, cv2.createHanningWindow((small.shape[1], small.shape[0]), cv2.CV_32F))
    if abs(dx) + abs(dy) > 4:
        starts.append(np.array([[1, 0, dx], [0, 1, dy]], np.float32))
    for angle in (-12, 12):
        starts.append(cv2.getRotationMatrix2D((SIDE / 4, SIDE / 4), angle, 1).astype(np.float32))
    stop = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-4)
    for start in starts:
        try:
            found, warp = cv2.findTransformECC(goal, small, start.copy(), cv2.MOTION_AFFINE, stop, None, 5)
        except cv2.error:
            continue
        if found > fit:
            best, fit = warp, found
        if fit > 0.93:
            break
    a, b = best[0, 0], best[1, 0]
    # A product does not shrink to half its size. Such an answer means that something else lies there.
    if not (0.8 < float(np.hypot(a, b)) < 1.25):
        return picture, -1.0, np.ones((CELLS, CELLS), bool)
    full = best.copy()
    full[:, 2] *= 2
    laid = cv2.warpAffine(picture, full, (SIDE, SIDE), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    there = cv2.warpAffine(np.full((SIDE, SIDE), 255, np.uint8), full, (SIDE, SIDE), flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP)
    there = cv2.erode(there, np.ones((17, 17), np.uint8), borderValue=0)[STEP // 2 :: STEP, STEP // 2 :: STEP] > 0
    return laid, fit, there


def describe(picture: Picture, balance: np.ndarray | None = None) -> np.ndarray:
    """Cells x cells x 15: colour near and wide, edges in four directions, roughness."""
    lab = cv2.cvtColor(picture, cv2.COLOR_RGB2LAB).astype(np.float32)
    if balance is not None:
        # The lamp gets older and the day gets darker. Only the overall light is evened out, not a dark patch.
        lab[..., 0] *= balance[0] / max(float(np.median(lab[..., 0])), 1.0)
    layers = [cv2.GaussianBlur(lab, (0, 0), 2.0), cv2.GaussianBlur(lab, (0, 0), 6.0)]
    light = cv2.GaussianBlur(lab[..., 0], (0, 0), 0.8)
    gx, gy = cv2.Sobel(light, cv2.CV_32F, 1, 0) / 4, cv2.Sobel(light, cv2.CV_32F, 0, 1) / 4
    edges = [np.abs(gx), np.abs(gy), np.abs(gx + gy) * 0.7, np.abs(gx - gy) * 0.7]
    fine = np.abs(light - cv2.GaussianBlur(lab[..., 0], (0, 0), 3.0))
    # The strongest edge in a cell, because a hairline fills only a small part of it.
    strong = cv2.dilate(np.maximum(edges[0], edges[1]), np.ones((5, 5), np.uint8))
    maps = [*(cv2.GaussianBlur(e, (0, 0), 2.5) for e in edges), cv2.GaussianBlur(fine, (0, 0), 2.5), cv2.GaussianBlur(strong, (0, 0), 1.5)]
    spread = cv2.GaussianBlur(lab[..., 0] ** 2, (0, 0), 5) - cv2.GaussianBlur(lab[..., 0], (0, 0), 5) ** 2
    maps += [np.sqrt(np.maximum(spread, 0)), cv2.GaussianBlur(strong, (0, 0), 6), cv2.GaussianBlur(fine, (0, 0), 6)]
    stack = np.dstack([*layers, *maps])
    return stack[STEP // 2 :: STEP, STEP // 2 :: STEP]


# Smallest change that counts, by feature. Below this it is the noise of the camera.
FLOOR = np.array([2.2, 1.6, 1.6, 1.8, 1.4, 1.4, 0.8, 0.8, 0.8, 0.8, 0.8, 1.8, 1.4, 1.4, 0.7], np.float32)


class Eye:
    def __init__(self, parts: dict[str, np.ndarray]) -> None:
        self.parts = parts
        self.surface = bool(parts["surface"])
        self.limit = float(parts["limit"])

    # Learning

    @classmethod
    def learn(cls, pictures: list[Picture], surface: bool) -> "Eye":
        if len(pictures) < FEW:
            raise RuleError("teach.few", FEW)
        squares = [square(p) for p in pictures[:MANY]]
        model = _grey(squares[0])
        balance = np.array([np.median([float(np.median(cv2.cvtColor(p, cv2.COLOR_RGB2LAB)[..., 0])) for p in squares])], np.float32)
        fits = []
        if not surface:
            laid = [lay_over(p, model) for p in squares]
            fits = [f for _, f, _ in laid]
            if sorted(fits)[len(fits) // 4] < 0.6:
                raise RuleError("teach.different")
            squares = [p for p, _, _ in laid]
        found = np.stack([describe(p, balance) for p in squares])
        sharp = [sharpness(p) for p in squares]
        light = [float(np.median(cv2.cvtColor(p, cv2.COLOR_RGB2LAB)[..., 0])) for p in squares]
        parts = {
            "surface": np.array(surface),
            "model": model,
            "balance": balance,
            "sharp": np.array(np.median(sharp)),
            "light": np.array(np.median(light)),
            "fit": np.array(min(fits) if fits else 0.0),
            "count": np.array(len(squares)),
        }
        # Every photo is judged by an eye that has not seen it. That shows how much good ones differ.
        folds = np.arange(len(found)) % min(len(found), 6)
        own = np.zeros(len(found))
        for fold in np.unique(folds):
            rest = _usual(found[folds != fold], surface)
            for i in np.nonzero(folds == fold)[0]:
                own[i] = _peak(_strange(found[i], rest, surface, None if surface else laid[i][2]))
        parts |= _usual(found, surface)
        centre, width = float(np.median(own)), float(np.median(np.abs(own - np.median(own))) * 1.4826)
        limit = max(centre + 6.0 * max(width, 0.05 * centre), float(own.max()) * 1.2)
        parts |= {"limit": np.array(limit), "own": own / limit}
        return cls(parts)

    # Looking

    def look(self, picture: Picture, strict: float = 1.0) -> Look:
        """`strict` above 1 finds fainter damage and stops more good ones."""
        cut = square(picture)
        light, usual = float(np.median(cv2.cvtColor(cut, cv2.COLOR_RGB2LAB)[..., 0])), float(self.parts["light"])
        if light < 0.6 * usual:
            return Look("unsure", 0.0, "dark", picture=cut)
        if light > 1.5 * usual + 20 or float((cut.min(2) > 250).mean()) > 0.35 > float((self.parts["model"] > 250).mean()):
            return Look("unsure", 0.0, "bright", picture=cut)
        if sharpness(cut) < 0.35 * float(self.parts["sharp"]):
            return Look("unsure", 0.0, "blurred", picture=cut)
        there = None
        if not self.surface:
            cut, fit, there = lay_over(cut, self.parts["model"])
            if fit < min(0.75, float(self.parts["fit"]) - 0.12):
                return Look("unsure", 0.0, "other", picture=cut)
        described = describe(cut, self.parts["balance"])
        heat = _strange(described, self.parts, self.surface, there) / self.limit * strict
        score = _peak(heat)
        if self.surface and float((heat > 1).mean()) > 0.6:
            return Look("unsure", score, "other", picture=cut)
        regions = _regions(heat, described, self.parts) if score > 1 else []
        return Look("bad" if score > 1 else "good", round(score, 3), None, regions, heat, cut)

    def pack(self) -> bytes:
        out = io.BytesIO()
        np.savez_compressed(out, **{k: v.astype(np.float32) if v.dtype == np.float64 else v for k, v in self.parts.items()})
        return out.getvalue()

    @classmethod
    def unpack(cls, content: bytes) -> "Eye":
        with np.load(io.BytesIO(content), allow_pickle=False) as file:
            return cls({k: file[k] for k in file.files})


def _usual(found: np.ndarray, surface: bool) -> dict[str, np.ndarray]:
    n, rows, cols, size = found.shape
    if surface:
        cells = found.reshape(-1, size)
        mean = cells.mean(0)
        # Straightened out, so that a small change of colour counts where colour never changes.
        values, axes = np.linalg.eigh(np.cov(cells - mean, rowvar=False) + np.diag((0.5 * FLOOR) ** 2))
        spread = (axes / np.sqrt(values)).astype(np.float32)
        rng = np.random.default_rng(0)
        some = ((cells - mean) @ spread)[rng.permutation(len(cells))[:30_000]].astype(np.float32)
        _, _, kinds = cv2.kmeans(
            some, min(320, len(some)), None, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 10, 0.05), 1, cv2.KMEANS_PP_CENTERS
        )
        return {"mean": mean, "spread": spread, "kinds": kinds}
    # The neighbours count as well, because nothing is ever laid over to the last hair.
    near = [np.roll(found, (dy, dx), (1, 2)) for dy, dx in ((0, 0), (0, 1), (0, -1), (1, 0), (-1, 0))]
    samples = np.concatenate(near).transpose(1, 2, 0, 3).reshape(rows * cols, -1, size)
    mean = samples.mean(1)
    off = samples - mean[:, None]
    cov = np.einsum("cni,cnj->cij", off, off) / samples.shape[1] + np.diag(FLOOR**2)
    return {
        "mean": mean.reshape(rows, cols, size).astype(np.float32),
        "inverse": np.linalg.inv(cov).reshape(rows, cols, size, size).astype(np.float32),
    }


def _strange(described: np.ndarray, usual: dict[str, np.ndarray], surface: bool, there: np.ndarray | None = None) -> np.ndarray:
    """How far each cell is from what is usual there."""
    if surface:
        cells = (described - usual["mean"]).reshape(-1, described.shape[-1]) @ usual["spread"]
        kinds = usual["kinds"]
        apart = (cells**2).sum(1)[:, None] + (kinds**2).sum(1)[None] - 2 * cells @ kinds.T
        far = np.sqrt(np.maximum(apart.min(1), 0)).reshape(described.shape[:2])
    else:
        off = described - usual["mean"]
        far = np.sqrt(np.maximum(np.einsum("yxi,yxij,yxj->yx", off, usual["inverse"], off, optimize=True), 0))
        if there is not None:
            # The rim that was filled up after turning shows nothing.
            far[~there] = 0
    return cv2.GaussianBlur(far.astype(np.float32), (0, 0), 0.9)


def _peak(heat: np.ndarray) -> float:
    """The mean of the few strangest cells: one alone may be dust on the lens."""
    return float(np.sort(heat, axis=None)[-5:].mean())


def _regions(heat: np.ndarray, described: np.ndarray, parts: dict[str, np.ndarray]) -> list[Region]:
    top = float(heat.max())
    hot = (heat > max(0.75, min(1.0, 0.45 * top))).astype(np.uint8)
    hot = cv2.morphologyEx(hot, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    count, marks, stats, _ = cv2.connectedComponentsWithStats(hot, connectivity=8)
    found = []
    for i in range(1, count):
        x, y, w, h, area = (int(v) for v in stats[i])
        peak = float(heat[marks == i].max())
        if area < 3 or peak < 1:
            continue
        usual = parts["mean"] if parts["mean"].ndim == 1 else parts["mean"][marks == i].mean(0)
        off = (described[marks == i].mean(0) - usual) / FLOOR
        long = cv2.minAreaRect(np.argwhere(marks == i).astype(np.float32))[1]
        shape = [np.log(area), (max(long) + 1) / (min(long) + 1), area / max(w * h, 1)]
        found.append(Region(x / CELLS, y / CELLS, w / CELLS, h / CELLS, round(peak, 2), [round(float(v), 3) for v in (*off, *shape)]))
    return sorted(found, key=lambda r: -r.score)[:8]


def name_for(looks: list[float], known: list[tuple[list[float], str]]) -> tuple[str, float] | None:
    """What people called the damage that looked most like this. Needs three examples that agree."""
    if len(known) < 3 or not looks:
        return None
    table = np.array([k for k, _ in known], np.float32)

    # Colour changes count by their direction and, more softly, by their size.
    def bend(v: np.ndarray) -> np.ndarray:
        soft = np.sign(v[..., :-3]) * np.log1p(np.abs(v[..., :-3]))
        return np.concatenate([soft, v[..., -3:] * np.array([0.8, 0.6, 2.0])], -1)

    apart = np.linalg.norm(bend(table) - bend(np.array(looks, np.float32)), axis=1)
    order = np.argsort(apart)[:5]
    votes: dict[str, float] = {}
    for i in order:
        votes[known[i][1]] = votes.get(known[i][1], 0) + 1 / (0.5 + float(apart[i]))
    name = max(votes, key=lambda k: votes[k])
    sure = votes[name] / sum(votes.values())
    return (name, round(sure, 2)) if sum(known[i][1] == name for i in order) >= 2 and sure > 0.5 else None
