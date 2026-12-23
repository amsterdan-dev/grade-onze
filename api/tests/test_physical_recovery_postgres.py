"""D8 starts with an actual accepted work order and two independently identified shirts."""

import pytest
from fastapi.testclient import TestClient
from test_factory_postgres import command, funded, issued
from test_team_flow_postgres import Squad, post, read
from test_team_flow_postgres import squad as squad

from marketplace.bootstrap.api import app
from marketplace.modules.platform.tests.test_stores_http import AURORA

pytestmark = pytest.mark.integration


def test_d8_pending_cut_and_checked_parcel_at_recovery_point(squad: Squad) -> None:
    with TestClient(app, base_url=AURORA) as client:
        path = funded(client, squad)
        order = issued(client, squad, path, day=26)
        cut, send = [p["id"] for p in order["pieces"]]
        desk = path + "/factory"
        endpoint = "/api/fulfillment/campaign/" + order["campaign_id"]
        for action in ("start", "finish"):
            post(client, squad.editor, desk, command(order, action, send))
        post(client, squad.editor, endpoint, {"action": "check", "pieces": [send], "revision": 0})
        plan = read(client, squad.editor, desk)
        assert {p["id"]: p["state"] for p in plan["pieces"]} == {cut: "pending", send: "finished"}
        assert plan["capacity"]["materials"] == {"blue": 1, "white": 1}
        queue = read(client, squad.editor, endpoint)
        ready = next(p for p in queue["pieces"] if p["id"] == send)
        assert ready["state"] == "checked"
        assert ready["allowed"]
        assert ready["factory_id"] == plan["order_id"]
        assert ready["factory_revision"] == plan["revision"]
        assert not ready["shipment"]
        assert not next(p["allowed"] for p in queue["pieces"] if p["id"] == cut)
