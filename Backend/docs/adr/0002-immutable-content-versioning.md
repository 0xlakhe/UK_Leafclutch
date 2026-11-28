# ADR 0002: Immutable content versioning

Status: accepted.

Editorial content uses identity rows with draft/published pointers and append-only version rows; saves insert versions, publication swaps pointers, and rollback republishes an older version. The extra version tables preserve exact history and live content during editing, at the cost of explicit transactional pointer handling.
