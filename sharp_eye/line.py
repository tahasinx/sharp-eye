"""What happens on the line: photos to learn from, looks, people who say who was right, and notices to Quality Desk."""

import base64
import binascii
import io
import logging
from collections import Counter, OrderedDict
from datetime import UTC, date, datetime, timedelta
from threading import Event, Lock, Thread

import cv2
import httpx
import numpy as np
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import Database, LookRow, Notice, Photo, Product
from .errors import RuleError, missing
from .eye import MANY, SIDE, Eye, Look, name_for, open_picture

log = logging.getLogger("sharp_eye")
LARGEST = 12 * 1024 * 1024
KEEP_GOOD = 300
LAST = 20


def decoded(data: str) -> bytes:
    try:
        content = base64.b64decode(data, validate=True)
    except binascii.Error as e:
        raise RuleError("picture.broken") from e
    if not content:
        raise RuleError("picture.broken")
    if len(content) > LARGEST:
        raise RuleError("picture.large", LARGEST // 1024 // 1024)
    return content


def packed(picture: np.ndarray, quality: int = 80) -> bytes:
    out = io.BytesIO()
    Image.fromarray(picture).save(out, "WEBP", quality=quality, method=2)
    return out.getvalue()


def drawn(heat: np.ndarray) -> bytes:
    """The strange cells as a see-through picture: nothing below half the limit, solid from twice the limit."""
    big = cv2.resize(heat, (SIDE, SIDE), interpolation=cv2.INTER_CUBIC)
    much = np.clip((big - 0.55) / 1.6, 0, 1)
    red = np.dstack([np.full_like(much, 255), 190 * (1 - much), 20 * (1 - much), 235 * np.sqrt(much)])
    out = io.BytesIO()
    Image.fromarray(red.astype(np.uint8), "RGBA").save(out, "PNG", optimize=False)
    return out.getvalue()


class Eyes:
    """The last few eyes stay open, because opening one takes longer than looking."""

    def __init__(self, most: int = 12) -> None:
        self._most, self._open, self._lock = most, OrderedDict[tuple[int, datetime], Eye](), Lock()

    def get(self, product: Product) -> Eye:
        if product.taught_at is None or product.eye is None:
            raise RuleError("look.untaught")
        key = (product.id, product.taught_at)
        with self._lock:
            if key in self._open:
                self._open.move_to_end(key)
                return self._open[key]
        eye = Eye.unpack(product.eye)
        with self._lock:
            self._open[key] = eye
            while len(self._open) > self._most:
                self._open.popitem(last=False)
        return eye


def add_photo(s: Session, product: Product, content: bytes, by: str) -> Photo:
    if s.scalar(select(func.count(Photo.id)).where(Photo.product_id == product.id)) >= MANY:  # type: ignore[operator]
        raise RuleError("teach.many", MANY)
    photo = Photo(product_id=product.id, at=datetime.now(UTC), by=by, picture=packed(_cut(open_picture(content)), 88))
    s.add(photo)
    s.flush()
    return photo


def _cut(picture: np.ndarray) -> np.ndarray:
    """The middle square, not larger than needed."""
    height, width = picture.shape[:2]
    side = min(height, width)
    cut = picture[(height - side) // 2 : (height + side) // 2, (width - side) // 2 : (width + side) // 2]
    return cv2.resize(cut, (SIDE * 3 // 2, SIDE * 3 // 2), interpolation=cv2.INTER_AREA) if side > SIDE * 3 // 2 else cut


def teach(s: Session, product: Product) -> None:
    photos = [open_picture(p) for p in s.scalars(select(Photo.picture).where(Photo.product_id == product.id).order_by(Photo.id))]
    eye = Eye.learn(photos, product.surface)
    product.eye, product.taught_at, product.taught_with = eye.pack(), datetime.now(UTC), len(photos)
    product.own = sorted(round(float(v), 3) for v in eye.parts["own"])


def look(s: Session, eyes: Eyes, product: Product, content: bytes, by: str, batch: str, connected: bool = False) -> LookRow:
    if not product.active:
        raise RuleError("product.off")
    seen = eyes.get(product).look(open_picture(content), product.strict)
    row = keep(s, product, seen, by, batch.strip()[:60], datetime.now(UTC))
    if row.verdict == "bad":
        _notice(s, product, row, connected)
    _tidy(s, product, row)
    return row


def keep(s: Session, product: Product, seen: Look, by: str, batch: str, at: datetime) -> LookRow:
    assert seen.picture is not None
    guess = name_for(seen.regions[0].looks, examples(s, product)) if seen.regions else None
    row = LookRow(
        product_id=product.id,
        at=at,
        by=by,
        batch=batch,
        verdict=seen.verdict,
        reason=seen.reason,
        score=seen.score,
        regions=[r.__dict__ for r in seen.regions],
        guess=guess[0] if guess else None,
        picture=packed(seen.picture),
        heat=drawn(seen.heat) if seen.heat is not None and seen.verdict == "bad" else None,
    )
    s.add(row)
    s.flush()
    return row


def examples(s: Session, product: Product) -> list[tuple[list[float], str]]:
    rows = s.execute(
        select(LookRow.regions, LookRow.name)
        .where(LookRow.product_id == product.id, LookRow.truth == "bad", LookRow.name.is_not(None))
        .order_by(LookRow.id.desc())
        .limit(200)
    )
    # The same photo judged twice is one example.
    return list({tuple(regions[0]["looks"]): (regions[0]["looks"], name) for regions, name in rows if regions}.values())


def _tidy(s: Session, product: Product, row: LookRow) -> None:
    """Pictures of good ones are only kept for a while. Numbers and pictures of damage stay."""
    if row.verdict != "good" or row.id % 25:
        return
    kept = select(LookRow.id).where(LookRow.product_id == product.id, LookRow.verdict == "good", LookRow.picture.is_not(None))
    border = s.scalar(kept.order_by(LookRow.id.desc()).offset(KEEP_GOOD).limit(1))
    if border:
        for old in s.scalars(select(LookRow).where(LookRow.id.in_(kept.where(LookRow.id <= border)))):
            old.picture = None


def _notice(s: Session, product: Product, row: LookRow, connected: bool) -> None:
    if product.report_after < 1:
        return
    recent = list(
        s.scalars(
            select(LookRow.verdict)
            .where(
                LookRow.product_id == product.id,
                LookRow.batch == row.batch,
                LookRow.verdict != "unsure",
                LookRow.at > row.at - timedelta(hours=12),
            )
            .order_by(LookRow.id.desc())
            .limit(LAST)
        )
    )
    bad, day = recent.count("bad"), row.at.date()
    if bad < product.report_after or s.scalar(
        select(Notice.id).where(Notice.product_id == product.id, Notice.batch == row.batch, Notice.day == day)
    ):
        return
    s.add(
        Notice(
            product_id=product.id,
            batch=row.batch,
            day=day,
            at=row.at,
            bad=bad,
            seen=len(recent),
            look_id=row.id,
            sent=False if connected else None,
        )
    )


def judge(s: Session, row: LookRow, truth: str, name: str | None, by: str) -> None:
    row.truth, row.judged_by, row.judged_at = truth, by, datetime.now(UTC)
    row.name = (name or "").strip()[:60] or None if truth == "bad" else None


def learn_from(s: Session, row: LookRow, by: str) -> None:
    """A good one that was stopped by mistake becomes one more example of good."""
    if row.picture is None:
        raise RuleError("look.gone")
    product = s.get(Product, row.product_id)
    assert product is not None
    photo = add_photo(s, product, row.picture, by)
    photo.at = datetime.now(UTC)
    s.flush()
    teach(s, product)


def tally(s: Session, product_id: int | None, days: int, today: date | None = None) -> dict:
    today = today or datetime.now(UTC).date()
    start = today - timedelta(days=days - 1)
    rule = select(LookRow.at, LookRow.verdict, LookRow.batch, LookRow.truth, LookRow.name, LookRow.guess, LookRow.product_id).where(
        LookRow.at >= datetime(start.year, start.month, start.day, tzinfo=UTC)
    )
    if product_id:
        rule = rule.where(LookRow.product_id == product_id)
    by_day = {start + timedelta(days=i): Counter[str]() for i in range(days)}
    names, batches, truths = Counter[str](), OrderedDict[tuple[int, str], Counter[str]](), Counter[str]()
    for at, verdict, batch, truth, name, guess, product in s.execute(rule.order_by(LookRow.at.desc())):
        # What a person said counts for more than what the eye said.
        final = truth or verdict
        by_day.setdefault(at.date(), Counter())[final] += 1
        if final == "bad":
            names[name or guess or ""] += 1
        batches.setdefault((product, batch), Counter())[final] += 1
        if truth:
            truths[f"{verdict}-{truth}"] += 1
    return {
        "days": [{"day": d, "good": c["good"], "bad": c["bad"], "unsure": c["unsure"]} for d, c in sorted(by_day.items())],
        "names": [{"name": n, "count": c} for n, c in names.most_common(8)],
        "batches": [
            {"productId": p, "batch": b, "good": c["good"], "bad": c["bad"], "unsure": c["unsure"]}
            for (p, b), c in list(batches.items())[:12]
            if b
        ],
        "judged": {
            "right": truths["good-good"] + truths["bad-bad"],
            "falseAlarms": truths["bad-good"],
            "missed": truths["good-bad"],
            "all": sum(c for k, c in truths.items() if not k.startswith("unsure")),
        },
    }


class Messenger:
    """Hands notices to Quality Desk, which turns them into issues. Tries again until it has worked."""

    def __init__(self, db: Database, url: str, key: str) -> None:
        self._db, self._url, self._key, self._stop = db, url.rstrip("/"), key, Event()

    def start(self) -> None:
        Thread(target=self._run, name="messenger", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.wait(15):
            try:
                self.round(httpx.Client(timeout=20))
            except Exception:
                log.exception("Telling Quality Desk failed. Trying again.")

    def round(self, client: httpx.Client) -> int:
        done = 0
        with client, self._db.session() as s:
            for notice, product, row in s.execute(
                select(Notice, Product, LookRow)
                .join(Product, Product.id == Notice.product_id)
                .join(LookRow, LookRow.id == Notice.look_id)
                .where(Notice.sent.is_(False))
            ).all():
                photo = None
                if row.picture:
                    out = io.BytesIO()
                    Image.open(io.BytesIO(row.picture)).convert("RGB").save(out, "JPEG", quality=85)
                    photo = {"name": f"look-{row.id}.jpg", "data": base64.b64encode(out.getvalue()).decode()}
                batch = f" in batch {notice.batch}" if notice.batch else ""
                reply = client.post(
                    f"{self._url}/api/v1/issues",
                    headers={"Authorization": f"Bearer {self._key}"},
                    json={
                        "title": f"{product.name}: {notice.bad} of the last {notice.seen} damaged{batch}",
                        "description": f"Found by Sharp Eye at look {row.id}.{f' Probably: {row.name or row.guess}.' if row.name or row.guess else ''}",
                        "product": f"{product.code} {notice.batch}".strip(),
                        "quantity": notice.bad,
                        "severity": "major",
                        "photo": photo,
                    },
                )
                if reply.is_success or reply.status_code in (400, 422):
                    # 400 and 422 mean that this one will never be taken.
                    notice.sent = True
                    if reply.is_success:
                        notice.number, done = int(reply.json()), done + 1
                    else:
                        log.warning("Quality Desk did not take notice %s: %s", notice.id, reply.text[:200])
        return done


def find(s: Session, number: int) -> Product:
    if (row := s.get(Product, number)) is None:
        raise missing("product")
    return row
