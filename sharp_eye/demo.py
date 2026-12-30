"""Four lines of an invented factory, taught from photos when the demo starts, with two weeks behind them."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
from sqlalchemy import select

from . import line
from .auth import hash_password
from .db import Database, Notice, Photo, Product, User
from .eye import Eye, open_picture

PASSWORD = "camera-demo"
SHARED = ("inspector@demo.test", "viewer@demo.test")
FOLDER = Path(__file__).with_name("photos")
LINES = [
    ("CAP-28", "Bottle cap 28 mm", False),
    ("LBL-250", "Biscuit carton label", False),
    ("KM-24", "Machined plate KM-24", False),
    ("TWL-07", "Blue twill, roll", True),
]
NAMES = {
    "scratch": "Scratch",
    "stain": "Stain",
    "chip": "Broken edge",
    "faded": "Print missing",
    "blocked": "Hole not drilled",
    "broken": "Broken thread",
    "hole": "Hole",
}


def belt(code: str) -> list[str]:
    folder = FOLDER / code
    return sorted(p.name for p in folder.glob("belt-*.webp")) if code in {c for c, _, _ in LINES} else []


def fill(db: Database, days: int = 14) -> None:
    with db.session() as s:
        if s.scalar(select(User)):
            return
    good = {code: [open_picture(p.read_bytes()) for p in sorted((FOLDER / code).glob("good-*.webp"))] for code, _, _ in LINES}
    with ThreadPoolExecutor() as pool:
        eyes = dict(zip(good, pool.map(lambda c: Eye.learn(good[c], c == "TWL-07"), good), strict=True))
    truth = json.loads((FOLDER / "truth.json").read_text())
    now = datetime.now(UTC)
    with db.session() as s:
        s.add_all(
            [
                User(email=SHARED[0], name="Sadia Khan", role="inspector", password=hash_password(PASSWORD)),
                User(email=SHARED[1], name="Arif Hossain", role="viewer", password=hash_password(PASSWORD)),
            ]
        )
        rng = np.random.default_rng(3)
        for index, (code, name, surface) in enumerate(LINES):
            eye = eyes[code]
            product = Product(
                code=code, name=name, surface=surface, eye=eye.pack(), taught_at=now - timedelta(days=days + 1), taught_with=len(good[code])
            )
            product.own = sorted(round(float(v), 3) for v in eye.parts["own"])
            s.add(product)
            s.flush()
            for picture in sorted((FOLDER / code).glob("good-*.webp")):
                s.add(Photo(product_id=product.id, at=now - timedelta(days=days + 1), by="Sadia Khan", picture=picture.read_bytes()))
            past = sorted((FOLDER / code).glob("past-*.webp"))
            seen = {p.name: eye.look(open_picture(p.read_bytes())) for p in past}
            fine = [p for p in past if truth[f"{code}/{p.name}"] is None]
            hurt = [p for p in past if truth[f"{code}/{p.name}"] is not None]
            turn = 0
            for day in range(days, -1, -1):
                at = (now - timedelta(days=day)).replace(minute=0, second=0, microsecond=0) - timedelta(hours=3)
                batch = f"{code.split('-')[0]}-{(now - timedelta(days=day)):%m%d}"
                for i in range(int(rng.integers(5, 9))):
                    damaged = hurt and rng.random() < (0.42 if (day + index) % 6 == 2 else 0.17)
                    picture = hurt[(turn := turn + 1) * 7 % len(hurt)] if damaged else fine[int(rng.integers(len(fine)))]
                    row = line.keep(s, product, seen[picture.name], "Camera 1", batch, at + timedelta(minutes=9 * i))
                    kind = truth[f"{code}/{picture.name}"]
                    # The newest ones still wait for somebody.
                    if row.verdict == "bad" and day > 0:
                        line.judge(s, row, "bad" if kind else "good", NAMES.get(kind or ""), "Sadia Khan")
                        row.judged_at = row.at + timedelta(minutes=30)
                if day == 5 and index == 1:
                    s.add(
                        Notice(
                            product_id=product.id, batch=batch, day=at.date(), at=at, bad=3, seen=8, look_id=row.id, sent=True, number=21
                        )
                    )
