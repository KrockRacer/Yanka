import asyncio
import sqlite3
import time

import pytest
from app.core.limits import LimitExceeded, LimitStore, Reservation

LIMITS = {
    "guest_limit": 7,
    "user_daily_limit": 150,
    "guest_ip_daily_limit": 30,
}


def make_store(path, salt: str = "test-salt") -> LimitStore:
    return LimitStore(str(path), salt)


def reserve_guest(store: LimitStore, uid: str = "guest-1", ip: str = "10.0.0.1"):
    return asyncio.run(
        store.reserve(uid, ip, is_guest=True, **LIMITS)
    )


def test_counters_survive_process_restart(tmp_path) -> None:
    path = tmp_path / "limits.sqlite3"
    first = make_store(path)

    reservation = reserve_guest(first)
    assert reservation.remaining_guest == 6

    second = make_store(path)
    reservation = reserve_guest(second)
    assert reservation.remaining_guest == 5

    assert asyncio.run(second.guest_usage("guest-1")) == 2


def test_guest_usage_never_resets(tmp_path) -> None:
    store = make_store(tmp_path / "limits.sqlite3")
    now = time.time()

    for _ in range(7):
        asyncio.run(
            store.reserve(
                "guest-forever",
                "10.0.0.9",
                is_guest=True,
                **LIMITS,
                now=now,
            )
        )

    with pytest.raises(LimitExceeded) as info:
        asyncio.run(
            store.reserve(
                "guest-forever",
                "10.0.0.9",
                is_guest=True,
                **LIMITS,
                now=now + 2 * 24 * 60 * 60,
            )
        )

    assert info.value.code == "guest_limit"
    assert info.value.retry_after is None
    assert asyncio.run(store.guest_usage("guest-forever")) == 7


def test_parallel_reservations_do_not_exceed_limit(tmp_path) -> None:
    store = make_store(tmp_path / "limits.sqlite3")
    limits = {**LIMITS, "guest_limit": 5, "guest_ip_daily_limit": 100}

    async def run() -> list[object]:
        tasks = [
            store.reserve(
                "guest-parallel",
                "10.0.0.2",
                is_guest=True,
                **limits,
            )
            for _ in range(20)
        ]
        return await asyncio.gather(*tasks, return_exceptions=True)

    results = asyncio.run(run())
    successes = [item for item in results if isinstance(item, Reservation)]
    failures = [item for item in results if isinstance(item, LimitExceeded)]

    assert len(successes) == 5
    assert len(failures) == 15
    assert {failure.code for failure in failures} == {"guest_limit"}
    assert asyncio.run(store.guest_usage("guest-parallel")) == 5


def test_refund_never_goes_negative(tmp_path) -> None:
    path = tmp_path / "limits.sqlite3"
    store = make_store(path)
    reservation = reserve_guest(store, uid="guest-refund")

    asyncio.run(store.refund(reservation))
    asyncio.run(store.refund(reservation))

    assert asyncio.run(store.guest_usage("guest-refund")) == 0

    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT used FROM global_daily"
        ).fetchone()[0] == 0
        assert connection.execute(
            "SELECT used, guest_used FROM ip_daily"
        ).fetchone() == (0, 0)


def test_provider_calls_stop_at_the_daily_limit_and_are_not_refunded(tmp_path) -> None:
    store = make_store(tmp_path / "limits.sqlite3")
    now = time.time()

    asyncio.run(store.reserve_provider_call(2, now=now))
    asyncio.run(store.reserve_provider_call(2, now=now))

    with pytest.raises(LimitExceeded) as info:
        asyncio.run(store.reserve_provider_call(2, now=now))

    assert info.value.code == "daily_capacity_reached"
    assert info.value.retry_after is not None
    assert asyncio.run(store.provider_calls(now=now)) == 2

    reservation = reserve_guest(store, uid="guest-provider-refund")
    asyncio.run(store.refund(reservation))
    assert asyncio.run(store.provider_calls(now=now)) == 2


def test_cleanup_removes_old_rows(tmp_path) -> None:
    path = tmp_path / "limits.sqlite3"
    store = make_store(path)
    asyncio.run(store.initialize())

    now = time.time()
    today = store._day_and_retry(now)[0]
    old_day = "2000-01-01"

    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO user_daily (uid, day, used) VALUES ('old', ?, 3)",
            (old_day,),
        )
        connection.execute(
            "INSERT INTO ip_daily (ip_hash, day, used, guest_used) "
            "VALUES ('old-hash', ?, 3, 2)",
            (old_day,),
        )
        connection.execute(
            "INSERT INTO global_daily (day, used) VALUES (?, 3)",
            (old_day,),
        )
        connection.execute(
            "INSERT INTO provider_calls_daily (day, calls) VALUES (?, 4)",
            (old_day,),
        )
        connection.execute(
            "INSERT INTO guest_usage (uid, used, first_seen, last_seen) "
            "VALUES ('old-guest', 2, 0, 0)"
        )
        connection.execute(
            "INSERT INTO user_daily (uid, day, used) VALUES ('new', ?, 1)",
            (today,),
        )

    asyncio.run(store.cleanup(now))

    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM user_daily").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM ip_daily").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM global_daily").fetchone()[0] == 0
        assert connection.execute(
            "SELECT COUNT(*) FROM provider_calls_daily"
        ).fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM guest_usage").fetchone()[0] == 0


def test_missing_salt_is_rejected(tmp_path) -> None:
    with pytest.raises(RuntimeError, match="RATE_LIMIT_SALT"):
        LimitStore(str(tmp_path / "limits.sqlite3"), "")
