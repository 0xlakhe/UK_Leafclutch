from __future__ import annotations

import yaml

from app.features.dashboard.schemas import DashboardSummary
from tests.admin_dashboard_helpers import (
    SPEC_PATH,
)


async def test_dashboard_openapi_contract() -> None:
    spec = yaml.safe_load(SPEC_PATH.read_text())
    operation = spec["paths"]["/api/v1/admin/dashboard"]["get"]
    assert operation["tags"] == ["Admin dashboard"]
    assert operation["security"] == [{"bearerAuth": []}]
    assert operation["x-required-role"] == "Editor/Admin"
    assert operation["x-requires-mfa"] is True
    assert operation["parameters"] == [
        {
            "name": "window_days",
            "in": "query",
            "required": False,
            "description": (
                "Activity window in days. Applies only to the activity block."
            ),
            "schema": {
                "type": "integer",
                "minimum": 1,
                "maximum": 365,
                "default": 30,
            },
        }
    ]
    assert set(operation["responses"]) >= {
        "200",
        "401",
        "403",
        "422",
    }
    assert operation["responses"]["401"]["$ref"] == (
        "#/components/responses/Unauthorized"
    )
    assert operation["responses"]["403"]["$ref"] == (
        "#/components/responses/Forbidden"
    )
    assert operation["responses"]["422"]["$ref"] == (
        "#/components/responses/Validation"
    )
    ok = operation["responses"]["200"]
    assert set(ok["headers"]) >= {"Cache-Control", "X-Robots-Tag", "X-Request-ID"}
    media_type = ok["content"]["application/json"]
    assert media_type["schema"]["$ref"] == "#/components/schemas/DashboardSummary"

    schemas = spec["components"]["schemas"]
    summary = schemas["DashboardSummary"]
    assert set(summary["required"]) == {
        "generated_at",
        "window_days",
        "content",
        "approvals",
        "media",
        "enquiries",
        "staff",
        "activity",
        "recent_activity",
    }
    assert set(summary["properties"]) == set(summary["required"])
    assert "expiry_window_days" not in summary["properties"]
    for block, ref in (
        ("enquiries", "DashboardEnquiries"),
        ("staff", "DashboardStaff"),
        ("activity", "DashboardActivity"),
    ):
        assert summary["properties"][block]["oneOf"] == [
            {"$ref": f"#/components/schemas/{ref}"},
            {"type": "null"},
        ]
    assert summary["properties"]["recent_activity"]["oneOf"] == [
        {
            "type": "array",
            "items": {"$ref": "#/components/schemas/DashboardRecentActivity"},
        },
        {"type": "null"},
    ]
    assert summary["properties"]["content"]["$ref"] == (
        "#/components/schemas/DashboardContent"
    )
    assert summary["properties"]["approvals"]["$ref"] == (
        "#/components/schemas/DashboardApprovals"
    )
    assert summary["properties"]["media"]["$ref"] == (
        "#/components/schemas/DashboardMedia"
    )

    pipeline = schemas["DashboardPipeline"]
    assert set(pipeline["required"]) == {
        "draft",
        "in_review",
        "unpublished_changes",
        "published",
        "total",
    }
    collection_row = schemas["DashboardCollectionCount"]
    assert set(collection_row["required"]) == {"collection", "total", "to_review"}
    assert set(collection_row["properties"]["collection"]["enum"]) == {
        "page-sections",
        "services",
        "service-categories",
        "projects",
        "proof-items",
        "faqs",
        "legal-pages",
    }
    content_schema = schemas["DashboardContent"]
    assert set(content_schema["required"]) == {
        "pipeline",
        "by_collection",
        "review_queue",
    }
    queue = schemas["DashboardReviewQueue"]
    assert set(queue["required"]) == {"total", "items"}
    queue_item = schemas["DashboardReviewQueueItem"]
    assert set(queue_item["required"]) == {
        "id",
        "title",
        "collection",
        "status",
        "owner",
        "updated_at",
    }
    assert "href" not in queue_item["properties"]
    assert "section" not in queue_item["properties"]
    assert set(queue_item["properties"]["collection"]["enum"]) == {
        "page-sections",
        "services",
        "service-categories",
        "projects",
        "proof-items",
        "faqs",
        "legal-pages",
    }
    assert set(queue_item["properties"]["status"]["enum"]) == {
        "draft",
        "in_review",
    }
    assert queue_item["properties"]["owner"]["type"] == ["string", "null"]

    approvals = schemas["DashboardApprovals"]
    assert set(approvals["required"]) == {
        "active",
        "next_expiry",
        "expiring",
        "expiring_window_days",
    }
    expiring_item = schemas["DashboardExpiringApproval"]
    assert set(expiring_item["required"]) == {
        "id",
        "record_id",
        "record_title",
        "record_kind",
        "expires_on",
        "days_left",
    }
    assert "href" not in expiring_item["properties"]
    assert expiring_item["properties"]["record_kind"]["enum"] == [
        "Project approval",
        "Proof approval",
    ]
    assert schemas["DashboardMedia"]["required"] == ["total", "private"]
    assert set(schemas["DashboardEnquiries"]["required"]) == {
        "total",
        "new",
        "in_progress",
        "closed",
        "oldest_unanswered_days",
    }
    assert set(schemas["DashboardStaff"]["required"]) == {
        "active",
        "mfa_enrolled",
        "pending_invites",
    }
    assert set(schemas["DashboardPendingInvite"]["required"]) == {
        "id",
        "name",
        "email",
        "role",
        "expires_at",
    }
    assert set(schemas["DashboardActivity"]["required"]) == {
        "publishes",
        "edits",
        "contributors",
        "last_change_at",
    }
    assert set(schemas["DashboardRecentActivity"]["required"]) == {
        "id",
        "summary",
        "actor",
        "created_at",
    }
    example = DashboardSummary.model_validate(media_type["example"])
    assert example.window_days == 30
    assert example.generated_at.tzinfo is not None
