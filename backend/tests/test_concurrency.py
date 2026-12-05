import threading
from datetime import timedelta

from sqlalchemy import func, select

from app.models import Challenge
from app.services.campaign import ensure_campaign_state
from app.timeutil import utcnow


def test_concurrent_weekly_activation_has_one_winner(app):
    now = utcnow()
    with app.state.session_factory() as db:
        for index in range(2):
            db.add(
                Challenge(
                    id=f"race-{index}",
                    title=f"Race {index}",
                    status="scheduled",
                    starts_at=now - timedelta(minutes=5),
                    ends_at=now + timedelta(hours=1),
                    queue_position=index + 1,
                    rules={},
                    objectives=[],
                )
            )
        db.commit()

    barrier = threading.Barrier(4)
    errors: list[BaseException] = []

    def worker() -> None:
        db = app.state.session_factory()
        try:
            barrier.wait(timeout=5)
            ensure_campaign_state(db, now=now)
        except BaseException as exc:  # noqa: BLE001 - recorded for the assertion
            errors.append(exc)
        finally:
            db.close()

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)

    with app.state.session_factory() as db:
        active = db.scalar(select(func.count()).select_from(Challenge).where(Challenge.status == "active"))
        assert active == 1
        # Repeated transitions are idempotent.
        ensure_campaign_state(db, now=now + timedelta(minutes=1))
        active_again = db.scalar(select(func.count()).select_from(Challenge).where(Challenge.status == "active"))
        assert active_again == 1
    # SQLite can surface a busy error under heavy contention; that is acceptable
    # as long as the invariant holds.  No other exception type is allowed.
    for error in errors:
        assert "locked" in str(error).lower() or "busy" in str(error).lower(), repr(error)
