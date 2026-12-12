import asyncio
import contextlib
import hashlib
import hmac
import ipaddress
import logging
import os
import sqlite3
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from datetime import time as dt_time
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 2
CLEANUP_DAILY_DAYS = 35
CLEANUP_GLOBAL_DAYS = 400
CLEANUP_GUEST_DAYS = 180
BUSY_TIMEOUT_MS = 5000


@dataclass(frozen=True, slots=True)
class Reservation:
    uid: str
    ip_hash: str
    day: str
    is_guest: bool
    guest: bool
    user_daily: bool
    ip_used: bool
    ip_guest: bool
    global_daily: bool
    remaining_guest: int | None


class LimitExceeded(Exception):
    def __init__(
        self,
        code: str,
        *,
        day: str,
        limit: int,
        retry_after: int | None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.day = day
        self.limit = limit
        self.retry_after = retry_after


class LimitStore:
    """SQLite storage for guest and daily chat counters."""

    def __init__(self, db_path: str, salt: str, tz_name: str = "Europe/Minsk") -> None:
        if not salt.strip():
            raise RuntimeError(
                "RATE_LIMIT_SALT is not configured: set a non-empty secret "
                "to enable chat limits"
            )

        self.db_path = db_path
        self._salt = salt.encode("utf-8")
        self.tz = self._load_timezone(tz_name)
        self._last_cleanup_day: str | None = None
        self._initialized = False
        self._init_lock = asyncio.Lock()

    @staticmethod
    def _load_timezone(tz_name: str):
        try:
            return ZoneInfo(tz_name)
        except (ZoneInfoNotFoundError, ValueError):
            logger.warning(
                "time zone %s is not available (install tzdata): falling back to UTC",
                tz_name,
            )
            return UTC

    @staticmethod
    def normalize_ip(ip: str) -> str:
        """Bucket IPv6 clients by /64 and collapse IPv4-mapped addresses."""
        raw = ip.strip().split("%", 1)[0]

        try:
            address = ipaddress.ip_address(raw)
        except ValueError:
            return raw

        if isinstance(address, ipaddress.IPv6Address):
            if address.ipv4_mapped is not None:
                return str(address.ipv4_mapped)

            return str(ipaddress.ip_network(f"{address}/64", strict=False).network_address)

        return str(address)

    def hash_ip(self, ip: str) -> str:
        normalized = self.normalize_ip(ip)
        return hmac.new(self._salt, normalized.encode("utf-8"), hashlib.sha256).hexdigest()

    def _ensure_parent_dir(self) -> None:
        parent = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(parent, mode=0o700, exist_ok=True)
        with contextlib.suppress(OSError):
            os.chmod(parent, 0o700)

    def check_ready(self) -> bool:
        """Check an existing store without creating a database or spending quota."""
        uri = Path(self.db_path).resolve().as_uri() + "?mode=rw"
        with contextlib.closing(
            sqlite3.connect(uri, uri=True, timeout=0.25, isolation_level=None)
        ) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                version = db.execute(
                    "SELECT value FROM meta WHERE key = 'schema_version'"
                ).fetchone()
                if version != (str(SCHEMA_VERSION),):
                    return False
                db.execute("SELECT uid, used, first_seen, last_seen FROM guest_usage LIMIT 0")
                db.execute("SELECT uid, day, used FROM user_daily LIMIT 0")
                db.execute("SELECT ip_hash, day, used, guest_used FROM ip_daily LIMIT 0")
                db.execute("SELECT day, used FROM global_daily LIMIT 0")
                db.execute("SELECT day, calls FROM provider_calls_daily LIMIT 0")
                db.execute("UPDATE global_daily SET used = used WHERE 0")
                return True
            finally:
                db.rollback()

    def _connect(self, *, configure_journal: bool = False) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.db_path,
            timeout=BUSY_TIMEOUT_MS / 1000,
            isolation_level=None,
        )
        connection.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")

        if configure_journal:
            connection.execute("PRAGMA journal_mode = WAL")

        with contextlib.suppress(OSError):
            os.chmod(self.db_path, 0o600)
        return connection

    def _day_and_retry(self, now: float) -> tuple[str, int]:
        current = datetime.fromtimestamp(now, self.tz)
        next_day = datetime.combine(
            current.date() + timedelta(days=1),
            dt_time.min,
            tzinfo=self.tz,
        )
        retry_after = max(1, int((next_day - current).total_seconds() + 0.999))
        return current.date().isoformat(), retry_after

    @staticmethod
    def _create_schema(connection: sqlite3.Connection) -> None:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS meta ("
            "key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS guest_usage ("
            "uid TEXT PRIMARY KEY, used INTEGER NOT NULL DEFAULT 0, "
            "first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS user_daily ("
            "uid TEXT NOT NULL, day TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0, "
            "PRIMARY KEY (uid, day))"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS ip_daily ("
            "ip_hash TEXT NOT NULL, day TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0, "
            "guest_used INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (ip_hash, day))"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS global_daily ("
            "day TEXT PRIMARY KEY, used INTEGER NOT NULL DEFAULT 0)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS provider_calls_daily ("
            "day TEXT PRIMARY KEY, calls INTEGER NOT NULL DEFAULT 0)"
        )

    def _migrate(self, connection: sqlite3.Connection) -> None:
        connection.execute("BEGIN IMMEDIATE")

        try:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS meta ("
                "key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            row = connection.execute(
                "SELECT value FROM meta WHERE key = 'schema_version'"
            ).fetchone()
            version = int(row[0]) if row is not None else 0

            if version < 1:
                self._create_schema(connection)

            if version < 2:
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS provider_calls_daily ("
                    "day TEXT PRIMARY KEY, calls INTEGER NOT NULL DEFAULT 0)"
                )

            if version < SCHEMA_VERSION:
                connection.execute(
                    "INSERT INTO meta (key, value) VALUES ('schema_version', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (str(SCHEMA_VERSION),),
                )

            connection.commit()
        except BaseException:
            connection.rollback()
            raise

    def _initialize_sync(self, now: float) -> None:
        self._ensure_parent_dir()
        connection = self._connect(configure_journal=True)

        try:
            self._migrate(connection)
        finally:
            connection.close()

        self._cleanup_sync(now)
        self._last_cleanup_day = self._day_and_retry(now)[0]

    async def initialize(self) -> None:
        if self._initialized:
            return

        async with self._init_lock:
            if self._initialized:
                return

            await asyncio.to_thread(self._initialize_sync, time.time())
            self._initialized = True

    def _cleanup_sync(self, now: float) -> None:
        today, _ = self._day_and_retry(now)
        cutoff_35 = (date.fromisoformat(today) - timedelta(days=CLEANUP_DAILY_DAYS)).isoformat()
        cutoff_400 = (date.fromisoformat(today) - timedelta(days=CLEANUP_GLOBAL_DAYS)).isoformat()
        cutoff_guest = int(now) - CLEANUP_GUEST_DAYS * 24 * 60 * 60

        connection = self._connect()

        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM ip_daily WHERE day < ?", (cutoff_35,))
            connection.execute("DELETE FROM user_daily WHERE day < ?", (cutoff_35,))
            connection.execute("DELETE FROM global_daily WHERE day < ?", (cutoff_400,))
            connection.execute(
                "DELETE FROM provider_calls_daily WHERE day < ?",
                (cutoff_400,),
            )
            connection.execute(
                "DELETE FROM guest_usage WHERE last_seen < ?",
                (cutoff_guest,),
            )
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    async def cleanup(self, now: float | None = None) -> None:
        current = now if now is not None else time.time()
        await asyncio.to_thread(self._cleanup_sync, current)
        self._last_cleanup_day = self._day_and_retry(current)[0]

    async def _cleanup_if_due(self, now: float) -> None:
        day, _ = self._day_and_retry(now)
        if self._last_cleanup_day == day:
            return

        await asyncio.to_thread(self._cleanup_sync, now)
        self._last_cleanup_day = day

    def _reserve_sync(
        self,
        uid: str,
        ip_hash: str,
        *,
        is_guest: bool,
        guest_limit: int,
        user_daily_limit: int,
        guest_ip_daily_limit: int,
        now: float,
    ) -> Reservation:
        day, retry_after = self._day_and_retry(now)
        connection = self._connect()
        remaining_guest: int | None = None

        try:
            connection.execute("BEGIN IMMEDIATE")

            if is_guest:
                connection.execute(
                    "INSERT OR IGNORE INTO guest_usage "
                    "(uid, used, first_seen, last_seen) VALUES (?, 0, ?, ?)",
                    (uid, int(now), int(now)),
                )
                cursor = connection.execute(
                    "UPDATE guest_usage SET used = used + 1, last_seen = ? "
                    "WHERE uid = ? AND used < ?",
                    (int(now), uid, guest_limit),
                )
                if cursor.rowcount != 1:
                    raise LimitExceeded(
                        "guest_limit",
                        day=day,
                        limit=guest_limit,
                        retry_after=None,
                    )
            else:
                connection.execute(
                    "INSERT OR IGNORE INTO user_daily (uid, day, used) "
                    "VALUES (?, ?, 0)",
                    (uid, day),
                )
                cursor = connection.execute(
                    "UPDATE user_daily SET used = used + 1 "
                    "WHERE uid = ? AND day = ? AND used < ?",
                    (uid, day, user_daily_limit),
                )
                if cursor.rowcount != 1:
                    raise LimitExceeded(
                        "daily_limit_reached",
                        day=day,
                        limit=user_daily_limit,
                        retry_after=retry_after,
                    )

            connection.execute(
                "INSERT OR IGNORE INTO ip_daily (ip_hash, day, used, guest_used) "
                "VALUES (?, ?, 0, 0)",
                (ip_hash, day),
            )

            if is_guest:
                cursor = connection.execute(
                    "UPDATE ip_daily SET used = used + 1, guest_used = guest_used + 1 "
                    "WHERE ip_hash = ? AND day = ? AND guest_used < ?",
                    (ip_hash, day, guest_ip_daily_limit),
                )
                if cursor.rowcount != 1:
                    raise LimitExceeded(
                        "guest_ip_limit",
                        day=day,
                        limit=guest_ip_daily_limit,
                        retry_after=retry_after,
                    )
            else:
                connection.execute(
                    "UPDATE ip_daily SET used = used + 1 "
                    "WHERE ip_hash = ? AND day = ?",
                    (ip_hash, day),
                )

            connection.execute(
                "INSERT OR IGNORE INTO global_daily (day, used) VALUES (?, 0)",
                (day,),
            )
            connection.execute(
                "UPDATE global_daily SET used = used + 1 WHERE day = ?",
                (day,),
            )

            if is_guest:
                row = connection.execute(
                    "SELECT used FROM guest_usage WHERE uid = ?",
                    (uid,),
                ).fetchone()
                used = int(row[0]) if row is not None else guest_limit
                remaining_guest = max(0, guest_limit - used)

            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

        return Reservation(
            uid=uid,
            ip_hash=ip_hash,
            day=day,
            is_guest=is_guest,
            guest=is_guest,
            user_daily=not is_guest,
            ip_used=True,
            ip_guest=is_guest,
            global_daily=True,
            remaining_guest=remaining_guest,
        )

    async def reserve(
        self,
        uid: str,
        ip: str,
        *,
        is_guest: bool,
        guest_limit: int,
        user_daily_limit: int,
        guest_ip_daily_limit: int,
        now: float | None = None,
    ) -> Reservation:
        current = now if now is not None else time.time()
        await self.initialize()
        await self._cleanup_if_due(current)

        return await asyncio.to_thread(
            self._reserve_sync,
            uid,
            self.hash_ip(ip),
            is_guest=is_guest,
            guest_limit=guest_limit,
            user_daily_limit=user_daily_limit,
            guest_ip_daily_limit=guest_ip_daily_limit,
            now=current,
        )

    def _reserve_provider_call_sync(self, limit: int, now: float) -> None:
        day, retry_after = self._day_and_retry(now)
        connection = self._connect()

        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "INSERT OR IGNORE INTO provider_calls_daily (day, calls) VALUES (?, 0)",
                (day,),
            )
            cursor = connection.execute(
                "UPDATE provider_calls_daily SET calls = calls + 1 "
                "WHERE day = ? AND calls < ?",
                (day, limit),
            )
            if cursor.rowcount != 1:
                raise LimitExceeded(
                    "daily_capacity_reached",
                    day=day,
                    limit=limit,
                    retry_after=retry_after,
                )

            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    async def reserve_provider_call(
        self,
        limit: int,
        now: float | None = None,
    ) -> None:
        current = now if now is not None else time.time()
        await self.initialize()
        await self._cleanup_if_due(current)

        await asyncio.to_thread(self._reserve_provider_call_sync, limit, current)

    def day(self, now: float | None = None) -> str:
        current = now if now is not None else time.time()
        return self._day_and_retry(current)[0]

    def _refund_sync(self, reservation: Reservation) -> None:
        connection = self._connect()

        try:
            connection.execute("BEGIN IMMEDIATE")

            if reservation.guest:
                connection.execute(
                    "UPDATE guest_usage SET used = used - 1 "
                    "WHERE uid = ? AND used > 0",
                    (reservation.uid,),
                )

            if reservation.user_daily:
                connection.execute(
                    "UPDATE user_daily SET used = used - 1 "
                    "WHERE uid = ? AND day = ? AND used > 0",
                    (reservation.uid, reservation.day),
                )

            if reservation.ip_guest:
                connection.execute(
                    "UPDATE ip_daily SET guest_used = guest_used - 1 "
                    "WHERE ip_hash = ? AND day = ? AND guest_used > 0",
                    (reservation.ip_hash, reservation.day),
                )

            if reservation.ip_used:
                connection.execute(
                    "UPDATE ip_daily SET used = used - 1 "
                    "WHERE ip_hash = ? AND day = ? AND used > 0",
                    (reservation.ip_hash, reservation.day),
                )

            if reservation.global_daily:
                connection.execute(
                    "UPDATE global_daily SET used = used - 1 "
                    "WHERE day = ? AND used > 0",
                    (reservation.day,),
                )

            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    async def refund(self, reservation: Reservation) -> None:
        await asyncio.to_thread(self._refund_sync, reservation)

    def _remaining_guest_sync(self, uid: str, guest_limit: int) -> int:
        connection = self._connect()

        try:
            row = connection.execute(
                "SELECT used FROM guest_usage WHERE uid = ?",
                (uid,),
            ).fetchone()
        finally:
            connection.close()

        used = int(row[0]) if row is not None else 0
        return max(0, guest_limit - used)

    async def remaining_guest(self, uid: str, guest_limit: int) -> int:
        return await asyncio.to_thread(self._remaining_guest_sync, uid, guest_limit)

    def _guest_usage_sync(self, uid: str) -> int:
        connection = self._connect()

        try:
            row = connection.execute(
                "SELECT used FROM guest_usage WHERE uid = ?",
                (uid,),
            ).fetchone()
        finally:
            connection.close()

        return int(row[0]) if row is not None else 0

    async def guest_usage(self, uid: str) -> int:
        return await asyncio.to_thread(self._guest_usage_sync, uid)

    def _provider_calls_sync(self, day: str) -> int:
        connection = self._connect()

        try:
            row = connection.execute(
                "SELECT calls FROM provider_calls_daily WHERE day = ?",
                (day,),
            ).fetchone()
        finally:
            connection.close()

        return int(row[0]) if row is not None else 0

    async def provider_calls(self, now: float | None = None) -> int:
        current = now if now is not None else time.time()
        return await asyncio.to_thread(self._provider_calls_sync, self.day(current))
