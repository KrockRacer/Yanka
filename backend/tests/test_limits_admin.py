import asyncio
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.limits import LimitStore

from scripts import limits_admin

LIMITS = {
    "guest_limit": 100,
    "user_daily_limit": 150,
    "guest_ip_daily_limit": 30,
}


def make_environment(tmp_path) -> dict[str, str]:
    return {
        "GUEST_DB_PATH": str(tmp_path / "limits.sqlite3"),
        "RATE_LIMIT_SALT": "test-salt",
        "DAILY_RESET_TZ": "Europe/Minsk",
    }


def make_store(environment: dict[str, str]) -> LimitStore:
    return LimitStore(
        environment["GUEST_DB_PATH"],
        environment["RATE_LIMIT_SALT"],
        environment["DAILY_RESET_TZ"],
    )


def seed_usage(store: LimitStore, now: float) -> None:
    async def run() -> None:
        await store.initialize()

        for _ in range(3):
            await store.reserve(
                "guest-abcdefgh123",
                "10.0.0.1",
                is_guest=True,
                **LIMITS,
                now=now,
            )

        await store.reserve(
            "guest-zyxwvuts321",
            "10.0.0.2",
            is_guest=True,
            **LIMITS,
            now=now,
        )

        for _ in range(4):
            await store.reserve_provider_call(1500, now=now)

    asyncio.run(run())


def test_status_prints_only_aggregates_and_short_hashes(tmp_path, capsys) -> None:
    environment = make_environment(tmp_path)
    store = make_store(environment)
    now = time.time()
    seed_usage(store, now)

    assert limits_admin.main(["status"], environ=environment, now=now) == 0
    output = capsys.readouterr().out

    assert f"day {store.day(now)}" in output
    assert "global_daily 4" in output
    assert "provider_calls_daily 4" in output
    assert "guests 2" in output
    assert "ip_buckets 2" in output
    assert f"top_ip {store.hash_ip('10.0.0.1')[:8]} 3" in output
    assert "10.0.0.1" not in output
    assert store.hash_ip("10.0.0.1") not in output


def test_status_does_not_create_a_missing_database(tmp_path, capsys) -> None:
    environment = make_environment(tmp_path)
    path = Path(environment["GUEST_DB_PATH"])

    assert limits_admin.main(["status"], environ=environment, now=time.time()) == 0
    output = capsys.readouterr().out

    assert not path.exists()
    assert "global_daily 0" in output
    assert "provider_calls_daily 0" in output


def test_missing_salt_is_rejected(tmp_path, capsys) -> None:
    environment = make_environment(tmp_path)
    environment.pop("RATE_LIMIT_SALT")

    assert limits_admin.main(["status"], environ=environment) == 2
    assert "RATE_LIMIT_SALT" in capsys.readouterr().err


def test_guest_show_and_reset(tmp_path, capsys) -> None:
    environment = make_environment(tmp_path)
    store = make_store(environment)
    now = time.time()
    seed_usage(store, now)
    uid = "guest-abcdefgh123"

    assert limits_admin.main(["guest", uid], environ=environment, now=now) == 0
    output = capsys.readouterr().out
    assert f"guest {uid[:8]} used=3" in output
    assert uid not in output

    assert limits_admin.main(["reset-guest", uid], environ=environment, now=now) == 0
    output = capsys.readouterr().out
    assert f"guest {uid[:8]} reset" in output
    assert asyncio.run(store.guest_usage(uid)) == 0


def test_reset_guest_reports_unknown_uid(tmp_path, capsys) -> None:
    environment = make_environment(tmp_path)
    store = make_store(environment)
    asyncio.run(store.initialize())

    assert (
        limits_admin.main(
            ["reset-guest", "guest-does-not-exist"],
            environ=environment,
            now=time.time(),
        )
        == 0
    )
    assert "not-found" in capsys.readouterr().out


def test_ip_lookup_uses_the_same_hash_without_printing_the_address(
    tmp_path, capsys
) -> None:
    environment = make_environment(tmp_path)
    store = make_store(environment)
    now = time.time()
    seed_usage(store, now)

    assert limits_admin.main(["ip", "10.0.0.1"], environ=environment, now=now) == 0
    output = capsys.readouterr().out

    assert f"ip {store.hash_ip('10.0.0.1')[:8]} used=3 guest_used=3" in output
    assert "10.0.0.1" not in output


def test_cleanup_removes_old_rows(tmp_path, capsys) -> None:
    environment = make_environment(tmp_path)
    store = make_store(environment)
    path = Path(environment["GUEST_DB_PATH"])
    now = time.time()
    asyncio.run(store.initialize())
    old_day = "2000-01-01"

    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO user_daily (uid, day, used) VALUES ('old', ?, 1)",
            (old_day,),
        )
        connection.execute(
            "INSERT INTO ip_daily (ip_hash, day, used, guest_used) "
            "VALUES ('old-hash', ?, 1, 1)",
            (old_day,),
        )
        connection.execute(
            "INSERT INTO global_daily (day, used) VALUES (?, 1)",
            (old_day,),
        )
        connection.execute(
            "INSERT INTO provider_calls_daily (day, calls) VALUES (?, 1)",
            (old_day,),
        )
        connection.execute(
            "INSERT INTO guest_usage (uid, used, first_seen, last_seen) "
            "VALUES ('old-guest', 1, 0, 0)"
        )

    assert limits_admin.main(["cleanup"], environ=environment, now=now) == 0
    assert "cleanup done" in capsys.readouterr().out

    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM user_daily").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM ip_daily").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM global_daily").fetchone()[0] == 0
        assert connection.execute(
            "SELECT COUNT(*) FROM provider_calls_daily"
        ).fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM guest_usage").fetchone()[0] == 0
