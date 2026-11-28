import pytest
from pydantic import ValidationError
from uuid import uuid4
from app.schemas.payments import Snapshot
from app.repositories.payments import RANK


def test_terminal_snapshot_precedes_no_payable_state() -> None:
    assert RANK["SERVED"] > RANK["READY"]
    assert all(
        RANK[state] > RANK["SERVED"] for state in ("PAID", "CANCELLED", "REJECTED")
    )


def test_unknown_status_fails_validation() -> None:
    with pytest.raises(ValidationError):
        Snapshot(order_id=uuid4(), new_status="UNKNOWN", total=0, items=[])
