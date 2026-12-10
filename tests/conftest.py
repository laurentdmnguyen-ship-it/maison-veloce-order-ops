from __future__ import annotations

from pathlib import Path

import pytest

from oms.db import connect, copy_db
from oms.seed import generate
from oms.service import Actor, CallContext, OMSService


@pytest.fixture(scope="session")
def seeded_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return generate(tmp_path_factory.mktemp("seed") / "oms.sqlite")


@pytest.fixture
def oms(seeded_db: Path, tmp_path: Path) -> OMSService:
    conn = connect(copy_db(seeded_db, tmp_path / "oms.sqlite"))
    return OMSService(conn, refund_threshold_eur=500.0)


@pytest.fixture
def ops() -> CallContext:
    return CallContext(Actor("ops", "ops-agent"), tool="test")


def customer(cid: str) -> CallContext:
    return CallContext(Actor("customer", "care-agent", customer_id=cid), tool="test")
