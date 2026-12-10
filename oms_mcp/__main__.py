"""Run `oms-mcp` over stdio for one session.

The session identity comes from the launcher (environment), not from the model:
  OMS_DB_PATH      SQLite file (default var/oms.sqlite)
  OMS_CHANNEL      ops | customer
  OMS_CUSTOMER_ID  required in the customer channel (the authenticated customer)
  OMS_ACTOR        display name for the audit log (default: ops-agent / care-agent)
  OMS_FAULTS       optional fault injection, e.g. "get_inventory:timeout_once"
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

from oms.db import connect
from oms.service import Actor, OMSService
from oms_mcp.server import Faults, build_server


def main() -> None:
    load_dotenv()
    channel = os.getenv("OMS_CHANNEL", "ops")
    if channel not in ("ops", "customer"):
        raise SystemExit("OMS_CHANNEL must be ops or customer")
    actor = Actor(
        channel,  # type: ignore[arg-type]
        os.getenv("OMS_ACTOR", "ops-agent" if channel == "ops" else "care-agent"),
        customer_id=os.getenv("OMS_CUSTOMER_ID") or None,
    )
    service = OMSService(
        connect(os.getenv("OMS_DB_PATH", "var/oms.sqlite")),
        refund_threshold_eur=float(os.getenv("REFUND_APPROVAL_THRESHOLD_EUR", "500")),
    )
    build_server(service, actor, Faults.parse(os.getenv("OMS_FAULTS"))).run("stdio")


if __name__ == "__main__":
    main()
