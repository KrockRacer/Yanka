"""Inspect and maintain the chat limits SQLite database.

Usage:
    python scripts/limits_admin.py status
    python scripts/limits_admin.py guest <uid>
    python scripts/limits_admin.py reset-guest <uid>
    python scripts/limits_admin.py ip <text-address>
    python scripts/limits_admin.py cleanup

Configuration is read from GUEST_DB_PATH, RATE_LIMIT_SALT and the optional
DAILY_RESET_TZ. Output contains only aggregates and truncated identifiers.
"""

import argparse
import asyncio
import os
import sqlite3
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.limits import LimitStore

DEFAULT_DB_PATH = "data/limits.sqlite3"
DEFAULT_TIMEZONE = "Europe/Minsk"


def emit(line: str) -> None:
    sys.stdout.write(f"{line}\n")
    sys.stdout.flush()


def emit_error(line: str) -> None:
    sys.stderr.write(f"{line}\n")
    sys.stderr.flush()


def short(value: str) -> str:
    return value[:8]


def make_store(environ: Mapping[str, str]) -> LimitStore:
    return LimitStore(
        environ.get("GUEST_DB_PATH") or DEFAULT_DB_PATH,
        environ.get("RATE_LIMIT_SALT", ""),
        environ.get("DAILY_RESET_TZ") or DEFAULT_TIMEZONE,
    )


def readonly_connection(path: Path) -> sqlite3.Connection | None:
    if not path.exists():
        return None

    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)


def writable_connection(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=rw", uri=True)


def fetch_scalar(
    connection: sqlite3.Connection | None,
    sql: str,
    params: tuple[object, ...] = (),
) -> int:
    if connection is None:
        return 0

    try:
        row = connection.execute(sql, params).fetchone()
    except sqlite3.OperationalError:
        return 0

    return int(row[0]) if row is not None and row[0] is not None else 0


def fetch_top_ips(
    connection: sqlite3.Connection | None,
    day: str,
) -> list[tuple[str, int]]:
    if connection is None:
        return []

    try:
        rows = connection.execute(
            "SELECT ip_hash, used FROM ip_daily WHERE day = ? "
            "ORDER BY used DESC, ip_hash ASC LIMIT 5",
            (day,),
        ).fetchall()
    except sqlite3.OperationalError:
        return []

    return [(str(row[0]), int(row[1])) for row in rows]


def fetch_ip_bucket(
    connection: sqlite3.Connection | None,
    ip_hash: str,
    day: str,
) -> tuple[int, int]:
    if connection is None:
        return 0, 0

    try:
        row = connection.execute(
            "SELECT used, guest_used FROM ip_daily WHERE ip_hash = ? AND day = ?",
            (ip_hash, day),
        ).fetchone()
    except sqlite3.OperationalError:
        return 0, 0

    return (int(row[0]), int(row[1])) if row is not None else (0, 0)


def show_status(store: LimitStore, now: float) -> int:
    day = store.day(now)
    connection = readonly_connection(Path(store.db_path))

    try:
        emit(f"day {day}")
        emit(
            "global_daily "
            f"{fetch_scalar(connection, 'SELECT used FROM global_daily WHERE day = ?', (day,))}"
        )
        emit(
            "provider_calls_daily "
            f"{fetch_scalar(connection, 'SELECT calls FROM provider_calls_daily WHERE day = ?', (day,))}"
        )
        emit(
            "guests "
            f"{fetch_scalar(connection, 'SELECT COUNT(*) FROM guest_usage')}"
        )
        emit(
            "ip_buckets "
            f"{fetch_scalar(connection, 'SELECT COUNT(*) FROM ip_daily WHERE day = ?', (day,))}"
        )

        for ip_hash, used in fetch_top_ips(connection, day):
            emit(f"top_ip {short(ip_hash)} {used}")
    finally:
        if connection is not None:
            connection.close()

    return 0


def show_guest(store: LimitStore, uid: str) -> int:
    connection = readonly_connection(Path(store.db_path))

    try:
        used = fetch_scalar(
            connection,
            "SELECT used FROM guest_usage WHERE uid = ?",
            (uid,),
        )
    finally:
        if connection is not None:
            connection.close()

    emit(f"guest {short(uid)} used={used}")
    return 0


def reset_guest(store: LimitStore, uid: str, now: float) -> int:
    path = Path(store.db_path)

    if not path.exists():
        emit_error("limits database is not available")
        return 2

    try:
        connection = writable_connection(path)
    except sqlite3.Error:
        emit_error("limits database is not available")
        return 2

    try:
        with connection:
            cursor = connection.execute(
                "UPDATE guest_usage SET used = 0, last_seen = ? WHERE uid = ?",
                (int(now), uid),
            )
    except sqlite3.Error:
        emit_error("limits database is not initialized")
        return 2
    finally:
        connection.close()

    state = "reset" if cursor.rowcount else "not-found"
    emit(f"guest {short(uid)} {state}")
    return 0


def show_ip(store: LimitStore, address: str, now: float) -> int:
    day = store.day(now)
    ip_hash = store.hash_ip(address)
    connection = readonly_connection(Path(store.db_path))

    try:
        used, guest_used = fetch_ip_bucket(connection, ip_hash, day)
    finally:
        if connection is not None:
            connection.close()

    emit(f"ip {short(ip_hash)} used={used} guest_used={guest_used}")
    return 0


def cleanup(store: LimitStore) -> int:
    try:
        asyncio.run(store.initialize())
    except (OSError, sqlite3.Error):
        emit_error("limits database cleanup failed")
        return 2

    emit("cleanup done")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Inspect and maintain the chat limits database.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("status", help="show today's aggregate counters")
    commands.add_parser("cleanup", help="remove expired limit rows")

    guest = commands.add_parser("guest", help="show a guest's used message count")
    guest.add_argument("uid")

    reset = commands.add_parser("reset-guest", help="reset a guest's used count")
    reset.add_argument("uid")

    ip = commands.add_parser("ip", help="show today's bucket for an IP address")
    ip.add_argument("address")

    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    now: float | None = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    environment = os.environ if environ is None else environ

    if not environment.get("RATE_LIMIT_SALT"):
        emit_error("RATE_LIMIT_SALT is required")
        return 2

    store = make_store(environment)
    current = time.time() if now is None else now

    if args.command == "status":
        return show_status(store, current)
    if args.command == "guest":
        return show_guest(store, args.uid)
    if args.command == "reset-guest":
        return reset_guest(store, args.uid, current)
    if args.command == "ip":
        return show_ip(store, args.address, current)
    return cleanup(store)


if __name__ == "__main__":
    raise SystemExit(main())
