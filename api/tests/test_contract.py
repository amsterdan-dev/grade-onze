import pytest

from marketplace.bootstrap.api import app


def test_adjustment_contract_allows_zero_but_not_negative_cents() -> None:
    body = app.openapi()["components"]["schemas"]["AdjustmentRequest"]
    amount = body["properties"]["amount_cents"]
    assert amount["type"] == "integer"
    assert amount["exclusiveMinimum"] == -1
    assert "amount_cents" in body["required"]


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


def test_session_contract_is_private_and_does_not_expose_an_account_id() -> None:
    spec = app.openapi()
    current = spec["paths"]["/api/session"]["get"]
    assert current["security"] == [{"StoreSession": []}]
    assert current["operationId"] == "readSession"
    assert "application/problem+json" in current["responses"]["401"]["content"]
    assert set(spec["components"]["schemas"]["SessionContext"]["properties"]) == {
        "host",
        "role",
        "csrf",
    }


def test_contact_code_is_an_input_only_and_the_receipt_contains_no_secrets() -> None:
    spec = app.openapi()
    models = spec["components"]["schemas"]
    proof = models["ContactProof"]
    assert proof["additionalProperties"] is False
    code = proof["properties"]["code"]
    assert code["writeOnly"] is True
    assert code["minLength"] == code["maxLength"] == 32
    assert code["pattern"] == "^[a-fA-F0-9]{32}$"
    for name in ("DeliveryReceipt", "ConfirmationReceipt"):
        assert set(models[name]["properties"]) == {"status"}
    for path in ("/api/seller-verifications", "/api/seller-confirmations"):
        endpoint = spec["paths"][path]["post"]
        assert not endpoint.get("parameters")
        assert "application/problem+json" in endpoint["responses"]["422"]["content"]


@pytest.mark.parametrize("kind", ["Owner", "Team"])
def test_enrollment_does_not_carry_a_host_or_return_credentials(kind: str) -> None:
    spec = app.openapi()
    endpoint = spec["paths"][f"/api/{kind.lower()}-enrollments"]["post"]
    assert endpoint["operationId"] == f"accept{kind}Invite"
    assert not endpoint.get("parameters")
    assert "content" not in endpoint["responses"]["204"]
    for status in ("403", "404", "422"):
        assert "application/problem+json" in endpoint["responses"][status]["content"]
    model = spec["components"]["schemas"][f"{kind}Enrollment"]
    assert model["additionalProperties"] is False
    fields = model["properties"]
    assert set(fields) == {"code", "password"}
    assert all(item["writeOnly"] for item in fields.values())
    assert fields["code"]["minLength"] == fields["code"]["maxLength"] == 43
    assert fields["password"]["minLength"] == 15


def test_password_recovery_does_not_disclose_account_status_or_open_a_session() -> None:
    spec = app.openapi()
    for path, name, status, model, fields in [
        (
            "password-recovery-requests",
            "requestPasswordRecovery",
            "202",
            "RecoveryRequest",
            {"email"},
        ),
        ("password-resets", "resetPassword", "204", "PasswordReset", {"code", "password"}),
    ]:
        op = spec["paths"]["/api/" + path]["post"]
        assert op["operationId"] == name
        assert not op.get("parameters")
        assert status in op["responses"]
        body = spec["components"]["schemas"][model]
        assert body["additionalProperties"] is False
        assert set(body["properties"]) == fields
        assert all(field["writeOnly"] for field in body["properties"].values())
        for error in ["403", "404", "422"]:
            assert "application/problem+json" in op["responses"][error]["content"]
    receipt = spec["components"]["schemas"]["RecoveryReceipt"]["properties"]
    assert set(receipt) == {"status"}
    assert receipt["status"]["const"] == "accepted"
    assert "content" not in op["responses"]["204"]


def test_team_challenges_use_the_private_session_and_explicit_confirmation() -> None:
    spec = app.openapi()
    for path, method, operation in (
        ("team-access", "get", "readTeamAccess"),
        ("team-challenges", "post", "beginTeamCheck"),
        ("team-roster", "post", "completeTeamCheck"),
    ):
        op = spec["paths"]["/api/" + path][method]
        assert op["security"] == [{"StoreSession": []}]
        assert op["operationId"] == operation
        for status in ("401", "403", "404"):
            assert "application/problem+json" in op["responses"][status]["content"]
        if method == "post":
            assert any(
                header["required"] and header["name"].lower() == "x-csrf-token"
                for header in op["parameters"]
            )
    schemas = spec["components"]["schemas"]
    assert schemas["TeamPassword"]["properties"]["password"]["writeOnly"]
    assert schemas["TeamAnswer"]["properties"]["credential"]["writeOnly"]
    assert set(schemas["RosterMember"]["properties"]) == {"email", "role", "preview"}


def test_each_team_decision_needs_its_own_proof_and_explicit_target() -> None:
    spec = app.openapi()
    for path, name in [
        ("team-change-challenges", "beginTeamChange"),
        ("team-changes", "completeTeamChange"),
    ]:
        op = spec["paths"]["/api/" + path]["post"]
        assert op["operationId"] == name
        assert op["security"] == [{"StoreSession": []}]
        assert any(h["name"].lower() == "x-csrf-token" and h["required"] for h in op["parameters"])
        assert "application/problem+json" in op["responses"]["403"]["content"]
    schemas = spec["components"]["schemas"]
    assert set(schemas["TeamIntent"]["required"]) == {"preview", "host", "recipient", "action"}
    assert set(schemas["TeamChangeAnswer"]["required"]) == {"id", "credential", "intent"}
    assert set(schemas["TeamChangeRequest"]["required"]) == {"password", "intent"}
    assert schemas["TeamChangeRequest"]["properties"]["password"]["writeOnly"]
    assert set(schemas["TeamChangeReceipt"]["properties"]) == {"reference", "access"}


def test_moderation_requires_a_separate_session_and_an_unambiguous_target() -> None:
    spec = app.openapi()
    session = spec["paths"]["/api/moderation-session"]
    assert "security" not in session["post"]
    assert session["post"]["operationId"] == "startModerationSession"
    scheme = spec["components"]["securitySchemes"]["ModeratorSession"]
    assert scheme == {"name": "__Host-grade-moderation", "type": "apiKey", "in": "cookie"}
    for op, name in [
        (session["delete"], "endModerationSession"),
        (spec["paths"]["/api/moderation-challenges"]["post"], "beginModerationCheck"),
        (spec["paths"]["/api/moderation-reviews"]["post"], "completeModerationCheck"),
    ]:
        assert op["operationId"] == name
        assert op["security"] == [{"ModeratorSession": []}]
        assert any(h["name"].lower() == "x-csrf-token" and h["required"] for h in op["parameters"])
        for status in ("401", "403", "404", "422"):
            assert "application/problem+json" in op["responses"][status]["content"]
    models = spec["components"]["schemas"]
    assert set(models["ReviewTarget"]["required"]) == {"id", "name", "host", "revision"}
    assert set(models["SuspensionRequest"]["required"]) == {"target", "reason"}
    assert models["ModerationAnswer"]["properties"]["credential"]["writeOnly"]
    for name in ("SuspensionRequest", "ReviewTarget", "ModerationAnswer", "ModerationCheck"):
        assert models[name]["additionalProperties"] is False
    assert set(models["ModerationReview"]["properties"]) == {"stores", "status", "receipt"}


def test_demo_purchase_contract_distinguishes_public_and_private_data() -> None:
    spec = app.openapi()
    display = spec["paths"]["/api/display-offer"]["get"]
    assert display["operationId"] == "readDisplayOffer"
    assert not display.get("security")
    assert not display.get("parameters")
    operations = spec["paths"]["/api/demo-purchases"]
    for method, name in [("post", "placeDemoPurchase"), ("get", "readDemoPurchases")]:
        op = operations[method]
        assert op["operationId"] == name
        assert op["security"] == [{"StoreSession": []}]
        headers = {p["name"].lower() for p in op["parameters"] if p["required"]}
        expected = {"x-csrf-token"}
        if method == "post":
            expected.add("idempotency-key")
            assert "application/problem+json" in op["responses"]["409"]["content"]
        assert headers == expected
        for status in ("401", "403", "404", "422"):
            assert "application/problem+json" in op["responses"][status]["content"]
    models = spec["components"]["schemas"]
    assert set(models["DisplayOffer"]["required"]) == {"offer", "purchases_enabled"}
    assert set(models["PublicOffer"]["properties"]) == {
        "id",
        "sku",
        "revision",
        "name",
        "unit_cents",
        "sizes",
    }
    body = models["PurchaseSelection"]
    assert body["additionalProperties"] is False
    assert set(body["properties"]) == {"offer_id", "sku", "revision", "quantity", "size"}
    assert body["properties"]["quantity"]["minimum"] == 1
    assert body["properties"]["quantity"]["maximum"] == 10
    receipt = models["PurchaseReceipt"]["properties"]
    assert set(receipt) == set(body["properties"]) | {
        "name",
        "unit_cents",
        "total_cents",
        "id",
        "operation",
        "placed_at",
    }


def test_catalog_prevents_private_data_from_leaking_into_public_offers() -> None:
    spec = app.openapi()
    routes = spec["paths"]["/api/catalog"]
    for verb, operation in (("get", "readCatalog"), ("post", "changeCatalog")):
        endpoint = routes[verb]
        assert endpoint["operationId"] == operation
        assert endpoint["security"] == [{"StoreSession": []}]
        required = {p["name"].lower() for p in endpoint["parameters"] if p["required"]}
        assert required == {"x-csrf-token"} | ({"idempotency-key"} if verb == "post" else set())
        responses = endpoint["responses"]
        for code in ("401", "403", "404", "422"):
            assert "application/problem+json" in responses[code]["content"]
        result = responses["200"]["content"]["application/json"]["schema"]
        assert result["$ref"].endswith("/CatalogState")
    assert "application/problem+json" in routes["post"]["responses"]["409"]["content"]
    models = spec["components"]["schemas"]
    assert set(models["CatalogState"]["required"]) == {
        "sku",
        "host",
        "revision",
        "published",
        "draft",
        "sizes",
        "held",
    }
    command = models["CatalogChange"]
    assert command["additionalProperties"] is False
    assert set(command["required"]) == {"action", "revision", "entry"}
    assert command["properties"]["action"]["enum"] == ["save", "publish", "withdraw"]
    entry = models["CatalogEntry"]
    assert entry["additionalProperties"] is False
    assert set(entry["required"]) == {"name", "unit_cents"}
    assert entry["properties"]["unit_cents"]["maximum"] == 9_999_999
    assert "draft" not in models["PublicOffer"]["properties"]


def test_collection_separates_the_shelf_and_the_editors_items() -> None:
    spec = app.openapi()
    public = spec["paths"]["/api/collection"]["get"]
    assert public["operationId"] == "readCollection"
    assert not public.get("security")
    assert [p["name"] for p in public["parameters"]] == ["after"]
    for suffix, method, operation in (
        ("", "get", "readCatalogItems"),
        ("", "post", "createCatalogItem"),
        ("/{sku}", "get", "readCatalogItem"),
        ("/{sku}", "post", "changeCatalogItem"),
    ):
        op = spec["paths"]["/api/catalog/items" + suffix][method]
        assert op["operationId"] == operation
        assert op["security"] == [{"StoreSession": []}]
        required = {p["name"].lower() for p in op["parameters"] if p["required"]}
        assert required == (
            {"x-csrf-token"}
            | ({"idempotency-key"} if method == "post" else set())
            | ({"sku"} if suffix else set())
        )
        for code in ("401", "403", "404", "422"):
            assert "application/problem+json" in op["responses"][code]["content"]
        if suffix or method == "post":
            assert "application/problem+json" in op["responses"]["409"]["content"]
    models = spec["components"]["schemas"]
    assert set(models["NewCatalogItem"]["required"]) == {"sku", "entry", "sizes"}
    assert models["NewCatalogItem"]["additionalProperties"] is False
    assert set(models["CollectionPage"]["properties"]) == {"items", "next_after"}
    assert models["CollectionPage"]["properties"]["items"]["items"]["$ref"].endswith("/PublicOffer")


def test_listing_review_is_restricted_to_the_operator_and_excludes_drafts() -> None:
    spec = app.openapi()
    for suffix, operation in [
        ("challenges", "beginListingCheck"),
        ("reviews", "completeListingCheck"),
    ]:
        route = spec["paths"]["/api/listing-" + suffix]["post"]
        assert route["operationId"] == operation
        assert route["security"] == [{"ModeratorSession": []}]
        assert any(
            h["name"].lower() == "x-csrf-token" and h["required"] for h in route["parameters"]
        )
        for status in ("401", "403", "404", "422"):
            assert "application/problem+json" in route["responses"][status]["content"]
    models = spec["components"]["schemas"]
    for model in ("Listing", "ListingAnswer", "ListingDecision", "ListingCheck"):
        assert models[model]["additionalProperties"] is False
    assert set(models["Listing"]["properties"]) == {
        "store",
        "id",
        "sku",
        "revision",
        "name",
        "unit_cents",
        "sizes",
        "held",
        "reason",
        "receipt",
    }
    assert set(models["ListingAnswer"]["required"]) == {"id", "credential", "query"}
    assert models["ListingAnswer"]["properties"]["credential"]["writeOnly"]
    assert set(models["ListingReview"]["properties"]) == {"items", "next_after", "receipt"}
    assert "held" not in models["PublicOffer"]["properties"]


def test_order_contract_distinguishes_read_and_conscious_financial_writes() -> None:
    routes = app.openapi()["paths"]
    assert "security" not in routes["/api/shop"]["get"]
    for path in (
        "/api/cart",
        "/api/orders",
        "/api/orders/{order_id}/events",
        "/api/orders/{order_id}/adjustments",
    ):
        for verb, operation in routes[path].items():
            assert operation["security"] == [{"StoreSession": []}]
            headers = {
                item["name"].lower() for item in operation["parameters"] if item["in"] == "header"
            }
            assert "x-csrf-token" in headers
            if verb == "post":
                assert "idempotency-key" in headers
                assert "409" in operation["responses"]
    assert "202" in routes["/api/orders/{order_id}/adjustments"]["post"]["responses"]


def test_campaigns_and_team_purchases_require_a_store_session() -> None:
    routes = app.openapi()["paths"]
    for path in ("", "/{campaign_id}", "/{campaign_id}/uniform", "/{campaign_id}/actions"):
        for verb, operation in routes["/api/campaigns" + path].items():
            assert operation["security"] == [{"StoreSession": []}]
            headers = {p["name"].lower() for p in operation["parameters"] if p["in"] == "header"}
            assert "x-csrf-token" in headers
            if verb == "post":
                assert "idempotency-key" in headers
                assert "409" in operation["responses"]
    view = app.openapi()["components"]["schemas"]["CampaignView"]
    assert "available_numbers" in view["required"]
    assert "email" not in view["properties"]


@pytest.mark.parametrize("suffix", ["artwork", "factory"])
def test_factory_session_and_approval_preconditions(suffix: str) -> None:
    path = "/api/campaigns/{campaign_id}/" + suffix
    operations = app.openapi()["paths"][path]
    for verb, operation in operations.items():
        assert operation["security"] == [{"StoreSession": []}]
        required = {field["name"].lower() for field in operation["parameters"] if field["required"]}
        assert "x-csrf-token" in required
        if verb == "post":
            assert "idempotency-key" in required
            assert "409" in operation["responses"]
            if suffix == "artwork":
                assert "if-match" in required
                assert "ETag" in operations["get"]["responses"]["200"]["headers"]
                for code in ("400", "412", "428"):
                    assert "application/problem+json" in operation["responses"][code]["content"]
            else:
                assert "201" in operation["responses"]


def test_order_issue_extends_the_projection_without_redefining_a_campaign_phase() -> None:
    view = app.openapi()["components"]["schemas"]["CampaignView"]
    assert view["properties"]["phase"]["$ref"] == "#/components/schemas/Phase"
    assert set(app.openapi()["components"]["schemas"]["Phase"]["enum"]) == {
        "draft",
        "open",
        "review",
        "refunding",
        "cancelled",
    }
    assert "in_production" in view["required"]


def test_b4_is_separate_from_a_shop_or_moderation_and_binds_both_ids() -> None:
    spec = app.openapi()
    for path in ["/api/support", "/api/support-session", "/api/support/{store_id}/{order_id}"]:
        assert spec["paths"][path]["get"]["security"] == [{"SupportSession": []}]
    action = spec["paths"]["/api/support/{store_id}/{order_id}"]["post"]
    assert {p["name"].lower() for p in action["parameters"] if p["required"]} == {
        "x-csrf-token",
        "idempotency-key",
        "store_id",
        "order_id",
    }
    assert "202" in action["responses"]
    assert spec["components"]["schemas"]["SupportCommand"]["additionalProperties"] is False
    assert "password" not in spec["components"]["schemas"]["SupportSession"]["properties"]
    incident = spec["paths"]["/api/support/incident"]["post"]
    assert incident["security"] == [{"SupportSession": []}]
    assert "202" in incident["responses"]
    assert {p["name"].lower() for p in incident["parameters"] if p["required"]} == {
        "x-csrf-token",
        "idempotency-key",
    }


def test_marketplace_lists_only_public_fields_on_the_central_host() -> None:
    schema = app.openapi()
    operation = schema["paths"]["/api/marketplace"]["get"]
    assert "security" not in operation
    assert operation["operationId"] == "browseMarketplace"
    assert {p["name"] for p in operation["parameters"]} == {"q", "after"}
    assert set(operation["responses"]) == {"200", "404", "422"}
    models = schema["components"]["schemas"]
    assert set(models["MarketplaceItem"]["properties"]) == {"host", "store", "product"}
    assert set(models["MarketplacePage"]["properties"]) == {"items", "next_after"}
    assert models["MarketplaceItem"]["properties"]["product"]["$ref"].endswith("/ShopProduct")


def test_ratings_disclose_only_the_aggregate_and_require_a_separate_moderation_proof() -> None:
    spec = app.openapi()
    summary = spec["paths"]["/api/ratings"]["get"]
    assert summary["operationId"] == "readStoreRatings"
    assert "security" not in summary
    schemas = spec["components"]["schemas"]
    assert set(schemas["RatingSummary"]["properties"]) == {"count", "stars_total"}
    assert set(schemas["Rating"]["properties"]) == {
        "id",
        "store",
        "stars",
        "revision",
        "status",
        "reason",
    }
    for suffix, operation in [
        ("challenges", "beginRatingCheck"),
        ("reviews", "completeRatingCheck"),
    ]:
        route = spec["paths"]["/api/rating-" + suffix]["post"]
        assert route["operationId"] == operation
        assert route["security"] == [{"ModeratorSession": []}]
        assert any(
            h["name"].lower() == "x-csrf-token" and h["required"] for h in route["parameters"]
        )
        for status in ("401", "403", "404", "422"):
            assert "application/problem+json" in route["responses"][status]["content"]
    for model in ("Rating", "RatingAnswer", "RatingDecision", "RatingCheck"):
        assert schemas[model]["additionalProperties"] is False
    assert schemas["RatingAnswer"]["properties"]["credential"]["writeOnly"]
    assert schemas["SupportCommand"]["properties"]["share"]["default"] is False


def test_moderating_ratings_keeps_existing_team_and_suspension_types_stable() -> None:
    models = app.openapi()["components"]["schemas"]
    assert models["Action"]["enum"] == ["editar", "consultar", "remover", "transferir"]
    assert models["Reason"]["enum"] == ["commercial", "security"]
    assert models["RatingAction"]["enum"] == ["publish", "hold"]
    assert models["RatingReason"]["enum"] == ["duplicate", "invalid", "verified"]
