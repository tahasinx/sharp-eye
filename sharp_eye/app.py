import json
import logging
import os
import re
from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import auth, demo, line
from .db import ApiKey, Database, LookRow, Notice, Photo, Product, User, default_url
from .errors import RuleError, missing
from .eye import FEW, MANY

log = logging.getLogger("sharp_eye")
REPORT = Path(__file__).with_name("report.json")
WEB = Path(os.environ.get("WEB_FOLDER") or Path(__file__).parent.parent / "web" / "dist")
# Base64 makes a file a third longer.
LARGEST = line.LARGEST * 4 // 3 + 10_000
CONTENT_POLICY = (
    "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


class Shape(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


class LoginIn(Shape):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class PasswordIn(Shape):
    current: str = Field(max_length=200)
    next: str = Field(max_length=200)


class Me(Shape):
    id: int
    name: str
    email: str
    role: str


class PictureIn(Shape):
    """A photo, with its content in Base64."""

    data: str


class LookIn(PictureIn):
    batch: str = Field("", max_length=60)


class ProductIn(Shape):
    code: str
    name: str
    surface: bool = False
    strict: float = Field(1.0, ge=0.5, le=2.0)
    report_after: int = Field(3, ge=0, le=20)
    active: bool = True


class TruthIn(Shape):
    truth: Literal["good", "bad"]
    name: str | None = Field(None, max_length=60)
    learn: bool = False


class ProductRow(Shape):
    id: int
    code: str
    name: str
    surface: bool
    strict: float
    report_after: int
    active: bool
    taught_at: datetime | None
    taught_with: int
    own: list[float]
    photos: list[int]
    good: int
    bad: int
    unsure: int
    last: int | None  # the newest look that still has a picture


class RegionOut(Shape):
    x: float
    y: float
    w: float
    h: float
    score: float


class LookOut(Shape):
    id: int
    product_id: int
    product: str
    at: datetime
    by: str
    batch: str
    verdict: str
    reason: str | None
    score: float
    regions: list[RegionOut]
    guess: str | None
    truth: str | None
    name: str | None
    judged_by: str | None
    picture: bool
    heat: bool


class UserIn(Shape):
    email: str = Field(max_length=200)
    name: str = Field(max_length=100)
    role: Literal["inspector", "viewer"]
    password: str = Field("", max_length=200)
    active: bool = True


class NameIn(Shape):
    name: str


class UserOut(Shape):
    id: int
    email: str
    name: str
    role: str
    active: bool


class KeyOut(Shape):
    id: int
    name: str
    start: str
    made_at: datetime
    used_at: datetime | None
    revoked: bool


def text(value: str, most: int, code: str) -> str:
    value = value.strip()
    if not 0 < len(value) <= most:
        raise RuleError(code, most)
    return value


def create_app(database_url: str | None = None, *, with_demo: bool | None = None, strict: int = 20) -> FastAPI:
    db = Database(database_url or default_url())
    is_demo = with_demo if with_demo is not None else os.environ.get("DEMO", "true").lower() == "true"
    eyes = line.Eyes()
    other = os.environ.get("QUALITY_DESK_URL"), os.environ.get("QUALITY_DESK_KEY")
    messenger = line.Messenger(db, other[0], other[1]) if other[0] and other[1] else None
    tries = auth.Limit(strict)

    @asynccontextmanager
    async def life(_: FastAPI):  # type: ignore[no-untyped-def]
        db.migrate()
        if is_demo:
            demo.fill(db)
        else:
            _first_user(db)
        if messenger:
            messenger.start()
        yield
        if messenger:
            messenger.stop()
        db.engine.dispose()

    app = FastAPI(title="Sharp Eye", version="1.0.0", lifespan=life, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    app.state.db, app.state.messenger = db, messenger

    def session() -> Iterator[Session]:
        with db.session() as s:
            yield s

    Db = Annotated[Session, Depends(session, scope="function")]

    def signed_in(s: Db, sharp_eye: Annotated[str | None, Cookie()] = None) -> User:
        user = auth.who(s, sharp_eye)
        if user is None:
            raise RuleError("signedOut", status=401)
        return user

    def inspector(user: Annotated[User, Depends(signed_in)]) -> User:
        if user.role != "inspector":
            raise RuleError("forbidden", status=403)
        return user

    Someone, Inspector = Annotated[User, Depends(signed_in)], Annotated[User, Depends(inspector)]

    def cookie(response: Response, request: Request, token: str) -> None:
        response.set_cookie(
            auth.COOKIE, token, max_age=int(auth.LASTS.total_seconds()), httponly=True, samesite="lax", secure=request.url.scheme == "https"
        )

    api = APIRouter(prefix="/api")

    @api.get("/status")
    def status() -> dict:
        return {"demo": is_demo, "connected": messenger is not None, "few": FEW, "many": MANY}

    @api.post("/auth/login")
    def login(body: LoginIn, s: Db, request: Request, response: Response) -> Me:
        tries.check(request.client.host if request.client else "")
        user, token = auth.sign_in(s, body.email, body.password)
        cookie(response, request, token)
        return Me.model_validate(user)

    @api.post("/auth/logout", status_code=204)
    def logout(s: Db, response: Response, sharp_eye: Annotated[str | None, Cookie()] = None) -> None:
        auth.sign_out(s, token=sharp_eye)
        response.delete_cookie(auth.COOKIE)

    @api.get("/auth/me")
    def me(s: Db, sharp_eye: Annotated[str | None, Cookie()] = None) -> Me | None:
        user = auth.who(s, sharp_eye)
        return Me.model_validate(user) if user else None

    @api.post("/auth/password", status_code=204)
    def password(body: PasswordIn, user: Someone, s: Db, request: Request, response: Response) -> None:
        tries.check(request.client.host if request.client else "")
        if is_demo and user.email in demo.SHARED:
            raise RuleError("user.demo")
        if not auth.matches(body.current, user.password):
            raise RuleError("user.current")
        user.password = auth.hash_password(body.next)
        auth.sign_out(s, user=user)
        cookie(response, request, auth.open_login(s, user))

    def row_of(s: Session, p: Product) -> ProductRow:
        # Counted since midnight, or on the last day that had any.
        newest = s.scalar(select(func.max(LookRow.at)).where(LookRow.product_id == p.id))
        counts: dict[str, int] = {}
        if newest:
            since = newest.replace(hour=0, minute=0, second=0, microsecond=0)
            counts = dict(
                s.execute(
                    select(LookRow.verdict, func.count(LookRow.id))
                    .where(LookRow.product_id == p.id, LookRow.at >= since)
                    .group_by(LookRow.verdict)
                ).all()
            )  # type: ignore[arg-type]
        return ProductRow(
            id=p.id,
            code=p.code,
            name=p.name,
            surface=p.surface,
            strict=p.strict,
            report_after=p.report_after,
            active=p.active,
            taught_at=p.taught_at,
            taught_with=p.taught_with,
            own=p.own,
            photos=list(s.scalars(select(Photo.id).where(Photo.product_id == p.id).order_by(Photo.id))),
            good=counts.get("good", 0),
            bad=counts.get("bad", 0),
            unsure=counts.get("unsure", 0),
            last=s.scalar(
                select(LookRow.id).where(LookRow.product_id == p.id, LookRow.picture.is_not(None)).order_by(LookRow.id.desc()).limit(1)
            ),
        )

    def out(row: LookRow, product: str) -> LookOut:
        return LookOut(
            id=row.id,
            product_id=row.product_id,
            product=product,
            at=row.at,
            by=row.by,
            batch=row.batch,
            verdict=row.verdict,
            reason=row.reason,
            score=row.score,
            regions=[RegionOut.model_validate(r) for r in row.regions],
            guess=row.guess,
            truth=row.truth,
            name=row.name,
            judged_by=row.judged_by,
            picture=True,
            heat=row.verdict == "bad",
        )

    def values(body: ProductIn) -> dict:
        code = text(body.code, 40, "product.code").upper()
        # The code is part of the address that cameras send to.
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9._-]*", code):
            raise RuleError("product.codeLetters")
        return body.model_dump() | {"code": code, "name": text(body.name, 100, "product.name")}

    @api.get("/products")
    def products(_: Someone, s: Db) -> list[ProductRow]:
        return [row_of(s, p) for p in s.scalars(select(Product).order_by(Product.active.desc(), Product.id))]

    @api.get("/products/{number}")
    def product(number: int, _: Someone, s: Db) -> ProductRow:
        return row_of(s, line.find(s, number))

    @api.post("/products")
    def add_product(body: ProductIn, _: Inspector, s: Db) -> int:
        p = Product(**values(body), own=[])
        s.add(p)
        try:
            s.flush()
        except IntegrityError as e:
            raise RuleError("product.taken") from e
        return p.id

    @api.put("/products/{number}")
    def change_product(number: int, body: ProductIn, _: Inspector, s: Db) -> int:
        p, new = line.find(s, number), values(body)
        new.pop("code")
        if new["surface"] != p.surface and p.taught_at is not None:
            # An eye for shapes cannot judge a surface. It has to be taught again.
            p.taught_at, p.eye, p.own = None, None, []
        for key, value in new.items():
            setattr(p, key, value)
        return p.id

    @api.post("/products/{number}/photos")
    def add_photo(number: int, body: PictureIn, user: Inspector, s: Db) -> int:
        return line.add_photo(s, line.find(s, number), line.decoded(body.data), user.name).id

    def picture_of(content: bytes | None, kind: str = "image/webp") -> Response:
        if content is None:
            raise missing("picture")
        return Response(content, media_type=kind, headers={"Cache-Control": "private, max-age=86400"})

    @api.get("/photos/{number}")
    def photo(number: int, _: Someone, s: Db) -> Response:
        return picture_of(s.scalar(select(Photo.picture).where(Photo.id == number)))

    @api.delete("/photos/{number}", status_code=204)
    def delete_photo(number: int, _: Inspector, s: Db) -> None:
        if (row := s.get(Photo, number)) is not None:
            s.delete(row)

    @api.post("/products/{number}/teach", status_code=204)
    def teach(number: int, _: Inspector, s: Db) -> None:
        line.teach(s, line.find(s, number))

    @api.post("/products/{number}/looks")
    def look(number: int, body: LookIn, user: Inspector, s: Db) -> LookOut:
        p = line.find(s, number)
        return out(line.look(s, eyes, p, line.decoded(body.data), user.name, body.batch, messenger is not None), p.name)

    @api.get("/looks")
    def looks(
        _: Someone,
        s: Db,
        product: int | None = None,
        verdict: Literal["good", "bad", "unsure"] | None = None,
        open: bool = False,
        before: int | None = None,
    ) -> list[LookOut]:
        """The newest first, 60 at a time. `open` leaves out what a person has already judged."""
        rule = select(LookRow, Product.name).join(Product, Product.id == LookRow.product_id).where(LookRow.picture.is_not(None))
        if product:
            rule = rule.where(LookRow.product_id == product)
        if verdict:
            rule = rule.where(LookRow.verdict == verdict)
        if open:
            rule = rule.where(LookRow.truth.is_(None))
        if before:
            rule = rule.where(LookRow.id < before)
        return [out(row, name) for row, name in s.execute(rule.order_by(LookRow.id.desc()).limit(60)).all()]

    def find_look(s: Session, number: int) -> LookRow:
        if (row := s.get(LookRow, number)) is None:
            raise missing("look")
        return row

    @api.get("/looks/{number}/picture")
    def look_picture(number: int, _: Someone, s: Db) -> Response:
        return picture_of(find_look(s, number).picture)

    @api.get("/looks/{number}/heat")
    def look_heat(number: int, _: Someone, s: Db) -> Response:
        return picture_of(find_look(s, number).heat, "image/png")

    @api.post("/looks/{number}/truth", status_code=204)
    def truth(number: int, body: TruthIn, user: Inspector, s: Db) -> None:
        row = find_look(s, number)
        line.judge(s, row, body.truth, body.name, user.name)
        if body.learn and body.truth == "good":
            line.learn_from(s, row, user.name)

    @api.get("/names")
    def names(_: Someone, s: Db, product: int | None = None) -> list[str]:
        rule = select(LookRow.name, func.count(LookRow.id)).where(LookRow.name.is_not(None)).group_by(LookRow.name)
        if product:
            rule = rule.where(LookRow.product_id == product)
        return [n for n, _ in s.execute(rule.order_by(func.count(LookRow.id).desc()).limit(30)) if n]

    @api.get("/report")
    def report(_: Someone, s: Db, product: int | None = None, days: int = 14) -> dict:
        found = line.tally(s, product, min(max(days, 1), 92))
        notices = s.execute(
            select(Notice, Product.name).join(Product, Product.id == Notice.product_id).order_by(Notice.id.desc()).limit(10)
        ).all()
        return found | {
            "notices": [
                {
                    "id": n.id,
                    "product": name,
                    "batch": n.batch,
                    "at": n.at,
                    "bad": n.bad,
                    "seen": n.seen,
                    "sent": n.sent,
                    "number": n.number,
                }
                for n, name in notices
            ]
        }

    @api.get("/samples/{code}")
    def samples(code: str, _: Someone) -> list[str]:
        return demo.belt(code) if is_demo else []

    @api.get("/samples/{code}/{name}")
    def sample(code: str, name: str, _: Someone) -> FileResponse:
        if not is_demo or name not in demo.belt(code):
            raise missing("picture")
        return FileResponse(demo.FOLDER / code / name)

    @api.get("/model")
    def model_report(_: Someone) -> dict:
        return json.loads(REPORT.read_text())

    @api.get("/users")
    def users(_: Inspector, s: Db) -> list[UserOut]:
        return [UserOut.model_validate(u) for u in s.scalars(select(User).order_by(User.name))]

    @api.post("/users")
    def add_user(body: UserIn, _: Inspector, s: Db) -> int:
        email = body.email.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise RuleError("user.email")
        user = User(email=email, name=text(body.name, 100, "user.name"), role=body.role, password=auth.hash_password(body.password))
        s.add(user)
        try:
            s.flush()
        except IntegrityError as e:
            raise RuleError("user.taken") from e
        return user.id

    @api.put("/users/{user_id}")
    def change_user(user_id: int, body: UserIn, me: Inspector, s: Db) -> int:
        user = s.get(User, user_id)
        if user is None:
            raise missing("user")
        if is_demo and user.email in demo.SHARED:
            raise RuleError("user.demo")
        if user.id == me.id and (body.role != "inspector" or not body.active):
            raise RuleError("user.self")
        if body.password or not body.active or body.role != user.role:
            auth.sign_out(s, user=user)
        user.name, user.role, user.active = text(body.name, 100, "user.name"), body.role, body.active
        if body.password:
            user.password = auth.hash_password(body.password)
        return user.id

    @api.get("/keys")
    def keys(_: Inspector, s: Db) -> list[KeyOut]:
        return [KeyOut.model_validate(k) for k in s.scalars(select(ApiKey).order_by(ApiKey.made_at.desc()))]

    @api.post("/keys")
    def add_key(body: NameIn, _: Inspector, s: Db) -> dict:
        key, secret = auth.make_key(s, text(body.name, 100, "key.name"))
        return {"id": key.id, "secret": secret}

    @api.post("/keys/{key_id}/revoke", status_code=204)
    def revoke(key_id: int, _: Inspector, s: Db) -> None:
        key = s.get(ApiKey, key_id)
        if key is None:
            raise missing("key")
        key.revoked = True

    @api.post("/v1/products/{code}/looks", tags=["cameras"], summary="Judge one photo")
    def judge_photo(code: str, body: LookIn, s: Db, authorization: Annotated[str | None, Header()] = None) -> dict:
        key = auth.key_owner(s, authorization)
        p = s.scalar(select(Product).where(Product.code == code.upper()))
        if p is None:
            raise missing("product")
        row = line.look(s, eyes, p, line.decoded(body.data), key.name, body.batch, messenger is not None)
        return {
            "id": row.id,
            "verdict": row.verdict,
            "reason": row.reason,
            "score": row.score,
            "name": row.guess,
            "regions": [{k: r[k] for k in ("x", "y", "w", "h", "score")} for r in row.regions],
        }

    app.include_router(api)

    @app.get("/health")
    def health(s: Db) -> str:
        s.scalar(select(func.count(User.id)))
        return "ok"

    @app.middleware("http")
    async def guard(request: Request, call_next):  # type: ignore[no-untyped-def]
        if request.method in ("POST", "PUT", "DELETE"):
            # Another website can make a browser send a request here, but not with this content type.
            if not request.headers.get("content-type", "").startswith("application/json"):
                return JSONResponse({"code": "contentType", "values": []}, 415)
            if int(request.headers.get("content-length") or LARGEST + 1) > LARGEST:
                return JSONResponse({"code": "picture.large", "values": [str(line.LARGEST // 1024 // 1024)]}, 413)
        response = await call_next(request)
        headers = response.headers
        headers["X-Content-Type-Options"], headers["X-Frame-Options"], headers["Referrer-Policy"] = "nosniff", "DENY", "no-referrer"
        if request.url.path != "/api/docs":
            headers["Content-Security-Policy"] = CONTENT_POLICY
        headers.setdefault(
            "Cache-Control", "public, max-age=31536000, immutable" if request.url.path.startswith("/assets/") else "no-cache"
        )
        return response

    @app.exception_handler(RuleError)
    async def rule(_: Request, e: RuleError) -> JSONResponse:
        return JSONResponse({"code": e.code, "values": e.values}, e.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, e: RequestValidationError) -> JSONResponse:
        first = e.errors()[0]
        return JSONResponse({"code": "input", "values": [str(first["loc"][-1]), first["msg"]]}, 422)

    @app.api_route("/api/{_rest:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False)
    def unknown(_rest: str) -> None:
        raise missing("page")

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str) -> Response:
        file = (WEB / path).resolve()
        if path and file.is_relative_to(WEB.resolve()) and file.is_file():
            return FileResponse(file)
        if (WEB / "index.html").is_file():
            return FileResponse(WEB / "index.html")
        return JSONResponse({"code": "The pages are not built. Run npm run build in the web folder."}, 404)

    return app


def _first_user(db: Database) -> None:
    email, password = os.environ.get("ADMIN_EMAIL"), os.environ.get("ADMIN_PASSWORD")
    if not email or not password:
        return
    with db.session() as s:
        if not s.scalar(select(User)):
            s.add(User(email=email.strip().lower(), name="Inspector", role="inspector", password=auth.hash_password(password)))
