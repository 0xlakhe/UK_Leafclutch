from __future__ import annotations

from app.core import pagination
from app.features.content import queries, records, workflow


def test_content_mutation_workflow_owns_complete_operations() -> None:
    for name in (
        "create_content",
        "save_draft",
        "submit_review",
        "delete_content",
        "publish_content",
        "unpublish_content",
        "rollback_content",
        "order_content",
        "approve_legal_version",
        "approve_product_version",
    ):
        assert callable(getattr(workflow, name, None))

    for name in (
        "list_content",
        "get_content_detail",
        "list_versions",
        "get_content_version",
    ):
        assert callable(getattr(queries, name, None))

    for name in (
        "require_item",
        "load_version",
        "store_version",
        "build_detail",
        "item_summaries",
        "commit",
    ):
        assert callable(getattr(records, name, None))


def test_offset_cursor_helpers_are_removed() -> None:
    assert not hasattr(pagination, "encode_offset_cursor")
    assert not hasattr(pagination, "decode_offset_cursor")
    assert callable(pagination.encode_cursor)
    assert callable(pagination.decode_cursor)
    assert callable(pagination.encode_keyset_cursor)
    assert callable(pagination.decode_keyset_cursor)
