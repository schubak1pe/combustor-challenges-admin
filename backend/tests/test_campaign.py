from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.models import Attempt, Challenge, Player
from app.services.campaign import ensure_campaign_state
from app.timeutil import utcnow


def _challenge(**kwargs) -> Challenge:
    now = utcnow()
    defaults = dict(
        title="c",
        status="scheduled",
        starts_at=now - timedelta(minutes=1),
        ends_at=now + timedelta(days=1),
        queue_position=1,
        rules={},
        objectives=[],
    )
    defaults.update(kwargs)
    return Challenge(**defaults)


def test_activates_due_challenge(app):
    now = utcnow()
    with app.state.session_factory() as db:
        db.add(_challenge(id="a", title="A"))
        db.commit()
        ensure_campaign_state(db, now=now)
        active = db.scalar(select(Challenge).where(Challenge.status == "active"))
        assert active is not None and active.id == "a"


def test_never_two_active_challenges(app):
    now = utcnow()
    with app.state.session_factory() as db:
        db.add(_challenge(id="a", title="A", queue_position=2))
        db.add(_challenge(id="b", title="B", queue_position=1))
        db.commit()
        ensure_campaign_state(db, now=now)
        count = db.scalar(select(func.count()).select_from(Challenge).where(Challenge.status == "active"))
        assert count == 1
        active = db.scalar(select(Challenge).where(Challenge.status == "active"))
        assert active.id == "b"  # lower queue position wins


def test_expired_active_completes_and_expires_open_attempts(app):
    now = utcnow()
    with app.state.session_factory() as db:
        challenge = _challenge(id="old", status="active", ends_at=now - timedelta(seconds=1))
        db.add(challenge)
        db.flush()
        player = Player(install_id="test-install-id-0001", display_name="p")
        db.add(player)
        db.flush()
        attempt = Attempt(challenge_id="old", player_id=player.id, status="open", opened_at=now - timedelta(hours=2))
        db.add(attempt)
        db.commit()
        ensure_campaign_state(db, now=now)
        db.refresh(challenge)
        db.refresh(attempt)
        assert challenge.status == "completed"
        assert attempt.status == "expired"
        assert attempt.closed_at is not None


def test_missed_scheduled_challenge_is_not_activated_late(app):
    now = utcnow()
    with app.state.session_factory() as db:
        db.add(_challenge(id="missed", starts_at=now - timedelta(days=8), ends_at=now - timedelta(days=1)))
        db.commit()
        ensure_campaign_state(db, now=now)
        db.refresh(db.get(Challenge, "missed"))
        assert db.get(Challenge, "missed").status == "completed"


def test_unique_partial_index_blocks_two_active_rows(app):
    now = utcnow()
    with app.state.session_factory() as db:
        db.add(_challenge(id="a", status="active", ends_at=now + timedelta(days=1)))
        db.commit()
        db.add(_challenge(id="b", status="active", ends_at=now + timedelta(days=2)))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
        else:
            raise AssertionError("two active challenges were accepted")
