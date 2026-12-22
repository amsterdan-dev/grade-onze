from marketplace.bootstrap.api import app


def test_edit_contract_matches_the_wire() -> None:
    operation = app.openapi()["paths"]["/api/store"]["patch"]
    headers = {p["name"].lower(): p for p in operation["parameters"]}
    assert headers["if-match"]["required"]
    assert headers["idempotency-key"]["required"]
    assert headers["x-csrf-token"]["required"]
    assert operation["security"] == [{"StoreSession": []}]
    assert "ETag" in operation["responses"]["200"]["headers"]
    for status in ("400", "401", "403", "404", "409", "412", "422", "428"):
        assert "application/problem+json" in operation["responses"][status]["content"]
