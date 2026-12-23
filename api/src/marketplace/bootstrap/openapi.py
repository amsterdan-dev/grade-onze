from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi


def contract(app: FastAPI) -> dict[str, Any]:
    if app.openapi_schema is not None:
        return app.openapi_schema
    schema = get_openapi(title=app.title, version=app.version, routes=app.routes)
    schema["components"]["securitySchemes"] = {
        "SupportSession": {"type": "apiKey", "in": "cookie", "name": "__Host-grade-support"},
        "StoreSession": {"type": "apiKey", "in": "cookie", "name": "__Host-grade"},
        "ModeratorSession": {"type": "apiKey", "in": "cookie", "name": "__Host-grade-moderation"},
    }
    for path, operations in schema["paths"].items():
        for verb, operation in operations.items():
            if (
                path.startswith(("/api/campaigns", "/api/fulfillment/", "/api/settlements"))
                or path
                in {
                    "/api/store",
                    "/api/demo-purchases",
                    "/api/cart",
                    "/api/orders",
                    "/api/orders/{order_id}",
                    "/api/orders/{order_id}/events",
                    "/api/orders/{order_id}/adjustments",
                    "/api/catalog",
                    "/api/catalog/items",
                    "/api/catalog/items/{sku}",
                    "/api/team-access",
                    "/api/team-roster",
                    "/api/team-challenges",
                    "/api/team-change-challenges",
                    "/api/team-changes",
                }
                or (path == "/api/session" and verb in {"get", "delete"})
            ):
                operation["security"] = [{"StoreSession": []}]
            if path in {
                "/api/moderation-challenges",
                "/api/moderation-reviews",
                "/api/listing-challenges",
                "/api/listing-reviews",
                "/api/rating-challenges",
                "/api/rating-reviews",
            } or (path == "/api/moderation-session" and verb == "delete"):
                operation["security"] = [{"ModeratorSession": []}]
            if path.startswith("/api/support") and (
                path != "/api/support-session" or verb != "post"
            ):
                operation["security"] = [{"SupportSession": []}]
            for response in operation["responses"].values():
                content = response.get("content", {})
                model = content.get("application/json", {}).get("schema", {})
                if model.get("$ref") == "#/components/schemas/Problem":
                    content["application/problem+json"] = content.pop("application/json")
            for parameter in operation.get("parameters", []):
                if parameter["name"].lower() == "if-match":
                    # Missing headers are handled by us (428), not request validation (422).
                    parameter["required"] = True
                    parameter["schema"].pop("anyOf", None)
                    parameter["schema"]["type"] = "string"
    app.openapi_schema = schema
    return schema
