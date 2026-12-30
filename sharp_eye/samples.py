"""Takes the photos of the demo: `python -m sharp_eye.samples`."""

import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

from .goods import GOODS, shoot

FOLDER = Path(__file__).with_name("photos")
CODES = {"cap": "CAP-28", "label": "LBL-250", "plate": "KM-24", "cloth": "TWL-07"}


def build() -> None:
    shutil.rmtree(FOLDER, ignore_errors=True)
    truth = {}
    for number, (name, code) in enumerate(CODES.items()):
        rng = np.random.default_rng([42, number])
        (FOLDER / code).mkdir(parents=True)

        def save(stem: str, picture: np.ndarray, code: str = code) -> None:
            Image.fromarray(picture).save(FOLDER / code / f"{stem}.webp", quality=82, method=6)

        for i in range(18):
            save(f"good-{i:02}", shoot(rng, name).picture)
        kinds = list(GOODS[name][1])
        # The belt: mostly good ones, some damaged ones, one that is too dark to say.
        plan = [None, None, kinds[0], None, kinds[1], None, None, kinds[2], None, "dark", None, kinds[3], None, None]
        for i, kind in enumerate(plan):
            dark = kind == "dark"
            shot = shoot(rng, name, None if dark else kind, light=0.4 if dark else None)
            save(f"belt-{i:02}", shot.picture)
            truth[f"{code}/belt-{i:02}.webp"] = kind
        # What was seen in the days before.
        for i, kind in enumerate([None] * 12 + kinds * 5):
            save(f"past-{i:02}", shoot(rng, name, kind).picture)
            truth[f"{code}/past-{i:02}.webp"] = kind
    (FOLDER / "truth.json").write_text(json.dumps(truth, indent=0))


if __name__ == "__main__":
    build()
