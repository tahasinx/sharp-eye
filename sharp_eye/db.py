import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import JSON, DateTime, Dialect, ForeignKey, Index, LargeBinary, String, UniqueConstraint, create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from sqlalchemy.types import TypeDecorator


class Utc(TypeDecorator[datetime]):
    """SQLite forgets time zones. Everything is stored in UTC and comes back saying so."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return value.astimezone(UTC) if value else None

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return value if value is None or value.tzinfo else value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: Utc, dict: JSON, list: JSON, str: String(200)}  # noqa: RUF012


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    role: Mapped[str]  # inspector or viewer
    password: Mapped[str]
    active: Mapped[bool] = mapped_column(default=True)


class Login(Base):
    """Only a hash of the cookie is kept. Deleting the row signs the browser out."""

    __tablename__ = "logins"
    token: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    ends_at: Mapped[datetime]


class ApiKey(Base):
    __tablename__ = "api_keys"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    start: Mapped[str]
    hash: Mapped[str] = mapped_column(unique=True)
    made_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    revoked: Mapped[bool] = mapped_column(default=False)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    # A surface, such as cloth or sheet metal, has no fixed place. Everything else is laid over the first good one.
    surface: Mapped[bool] = mapped_column(default=False)
    strict: Mapped[float] = mapped_column(default=1.0)
    # After so many damaged ones among the last twenty of a batch, Quality Desk hears of it. 0: never.
    report_after: Mapped[int] = mapped_column(default=3)
    active: Mapped[bool] = mapped_column(default=True)
    taught_at: Mapped[datetime | None]
    taught_with: Mapped[int] = mapped_column(default=0)
    own: Mapped[list]  # what the good ones scored when each was judged without having been seen
    eye: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)


class Photo(Base):
    """A good one to learn from."""

    __tablename__ = "photos"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    at: Mapped[datetime]
    by: Mapped[str]
    picture: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)


class LookRow(Base):
    __tablename__ = "looks"
    __table_args__ = (Index("ix_looks_product_at", "product_id", "at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    at: Mapped[datetime]
    by: Mapped[str]
    batch: Mapped[str] = mapped_column(default="")
    verdict: Mapped[str] = mapped_column(index=True)  # good, bad, unsure
    reason: Mapped[str | None]
    score: Mapped[float]
    regions: Mapped[list]
    guess: Mapped[str | None]  # what the damage is probably called
    # What a person said about it later.
    truth: Mapped[str | None]
    name: Mapped[str | None]
    judged_by: Mapped[str | None]
    judged_at: Mapped[datetime | None]
    picture: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    heat: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)


class Notice(Base):
    """A batch with too many damaged ones, on its way to Quality Desk."""

    __tablename__ = "notices"
    __table_args__ = (UniqueConstraint("product_id", "batch", "day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    batch: Mapped[str]
    day: Mapped[date]
    at: Mapped[datetime]
    bad: Mapped[int]
    seen: Mapped[int]
    look_id: Mapped[int]
    # None: Quality Desk is not connected.
    sent: Mapped[bool | None]
    number: Mapped[int | None]


class Database:
    def __init__(self, url: str) -> None:
        self.url = url
        lite = url.startswith("sqlite")
        if lite and ":///" in url and (path := url.split(":///", 1)[1]):
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.engine: Engine = create_engine(url, connect_args={"timeout": 20} if lite else {}, pool_pre_ping=not lite)
        if lite:
            event.listen(self.engine, "connect", _prepare_sqlite)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)

    def migrate(self) -> None:
        from alembic import command
        from alembic.config import Config

        config = Config()
        config.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
        with self.engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Saved together at the end, or not at all."""
        with self._sessions() as session, session.begin():
            yield session


def _prepare_sqlite(connection, _record) -> None:  # type: ignore[no-untyped-def]
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA journal_mode=WAL")


def default_url() -> str:
    return os.environ.get("DATABASE_URL") or "sqlite:///data/sharp-eye.db"
