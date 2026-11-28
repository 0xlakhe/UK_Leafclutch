"""SQL guards kept beside the initial migration so upgrades and downgrades are explicit."""


def sql_statements(script: str):
    """Split a PL/pgSQL script for asyncpg, which rejects multi-command prepares."""
    statement = []
    in_function_body = False
    index = 0
    while index < len(script):
        if script.startswith("$$", index):
            statement.append("$$")
            in_function_body = not in_function_body
            index += 2
            continue
        character = script[index]
        if character == ";" and not in_function_body:
            sql = "".join(statement).strip()
            if sql:
                yield sql
            statement = []
        else:
            statement.append(character)
        index += 1
    sql = "".join(statement).strip()
    if sql:
        yield sql

EDITORIAL_POINTERS = {
    "page_sections": ("page_section_versions", "page_section_id"),
    "services": ("service_versions", "service_id"),
    "service_categories": ("service_category_versions", "service_category_id"),
    "projects": ("project_versions", "project_id"),
    "proof_items": ("proof_item_versions", "proof_item_id"),
    "faqs": ("faq_versions", "faq_id"),
    "legal_pages": ("legal_page_versions", "legal_page_id"),
    "products": ("product_versions", "product_id"),
    "site_settings": ("site_setting_versions", "site_settings_id"),
}

APP_TABLES = (
    "users", "sessions", "invites", "password_reset_tokens", "recovery_codes",
    "login_attempts", "page_sections", "page_section_versions", "services",
    "service_versions", "service_categories", "service_category_versions", "projects",
    "project_versions", "project_media", "proof_items", "proof_item_versions", "faqs",
    "faq_versions", "legal_pages", "legal_page_versions", "products", "product_versions",
    "site_settings", "site_setting_versions", "approvals", "enquiries", "enquiry_notes",
    "media", "audit_log", "email_outbox",
)

GUARDS_SQL = r"""
CREATE OR REPLACE FUNCTION prevent_version_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% is append-only; create a new version instead', TG_TABLE_NAME;
END;
$$;

CREATE OR REPLACE FUNCTION prevent_audit_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE'
       AND current_setting('leafclutch.audit_retention', true) = 'on'
       AND OLD.created_at < now() - INTERVAL '12 months' THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'audit_log is append-only except for the 12-month retention job';
END;
$$;

CREATE OR REPLACE FUNCTION protect_users() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    other_admin_id uuid;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'users are disabled, never deleted';
    END IF;

    IF OLD.role = 'Admin' AND OLD.disabled_at IS NULL
       AND (NEW.role <> 'Admin' OR NEW.disabled_at IS NOT NULL) THEN
        SELECT id INTO other_admin_id
        FROM users
        WHERE role = 'Admin' AND disabled_at IS NULL AND id <> OLD.id
        LIMIT 1
        FOR UPDATE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'the last active Admin cannot be disabled or demoted';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION guard_editorial_publish() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    has_approval boolean;
    legal_is_approved boolean;
    product_is_approved boolean;
BEGIN
    IF NEW.deleted_at IS NOT NULL AND NEW.published_version_id IS NOT NULL THEN
        RAISE EXCEPTION 'deleted content cannot have a published version';
    END IF;

    IF TG_TABLE_NAME = 'proof_items' THEN
        IF TG_OP = 'UPDATE' AND NEW.kind IS DISTINCT FROM OLD.kind THEN
            RAISE EXCEPTION 'proof item kind is immutable; create a new proof item instead';
        END IF;
    END IF;

    IF NEW.published_version_id IS NULL OR TG_TABLE_NAME NOT IN
       ('projects', 'proof_items', 'legal_pages', 'products') THEN
        RETURN NEW;
    END IF;

    IF TG_OP = 'UPDATE' AND NEW.published_version_id IS NOT DISTINCT FROM OLD.published_version_id THEN
        RETURN NEW;
    END IF;

    IF TG_TABLE_NAME = 'projects' THEN
        SELECT EXISTS (
            SELECT 1 FROM approvals a
            WHERE a.project_version_id = NEW.published_version_id
              AND a.revoked_at IS NULL
              AND a.approved_on <= (now() AT TIME ZONE 'Europe/London')::date
              AND (a.expires_on IS NULL OR a.expires_on >= (now() AT TIME ZONE 'Europe/London')::date)
        ) INTO has_approval;
        IF NOT has_approval THEN
            RAISE EXCEPTION 'publishing a project requires an active, unexpired approval';
        END IF;
    ELSIF TG_TABLE_NAME = 'proof_items' THEN
        SELECT EXISTS (
            SELECT 1 FROM approvals a
            WHERE a.proof_item_version_id = NEW.published_version_id
              AND a.revoked_at IS NULL
              AND a.approved_on <= (now() AT TIME ZONE 'Europe/London')::date
              AND (a.expires_on IS NULL OR a.expires_on >= (now() AT TIME ZONE 'Europe/London')::date)
        ) INTO has_approval;
        IF NOT has_approval THEN
            RAISE EXCEPTION 'publishing a proof item requires an active, unexpired approval';
        END IF;
    ELSIF TG_TABLE_NAME = 'legal_pages' THEN
        SELECT approver_id IS NOT NULL AND approved_at IS NOT NULL AND approver_id <> author_id
        INTO legal_is_approved
        FROM legal_page_versions WHERE id = NEW.published_version_id;
        IF legal_is_approved IS NOT TRUE THEN
            RAISE EXCEPTION 'publishing a legal page requires approval by someone other than the author';
        END IF;
    ELSIF TG_TABLE_NAME = 'products' THEN
        SELECT approved_for_uk AND approved_by_user_id IS NOT NULL AND approved_at IS NOT NULL
        INTO product_is_approved
        FROM product_versions WHERE id = NEW.published_version_id;
        IF product_is_approved IS NOT TRUE THEN
            RAISE EXCEPTION 'publishing a product requires UK approval';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION guard_category_dependency() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF EXISTS (SELECT 1 FROM service_versions WHERE service_category_id = OLD.id)
           OR EXISTS (SELECT 1 FROM project_versions WHERE service_category_id = OLD.id) THEN
            RAISE EXCEPTION 'a category referenced by any version cannot be deleted';
        END IF;
        RETURN OLD;
    END IF;

    IF NEW.deleted_at IS NOT NULL AND OLD.deleted_at IS NULL THEN
        IF EXISTS (SELECT 1 FROM service_versions WHERE service_category_id = OLD.id)
           OR EXISTS (SELECT 1 FROM project_versions WHERE service_category_id = OLD.id) THEN
            RAISE EXCEPTION 'a category referenced by any version cannot be deleted';
        END IF;
    END IF;

    IF OLD.published_version_id IS NOT NULL AND NEW.published_version_id IS NULL THEN
        IF EXISTS (
            SELECT 1 FROM services s
            JOIN service_versions v ON v.id = s.published_version_id AND v.service_id = s.id
            WHERE v.service_category_id = OLD.id
        ) OR EXISTS (
            SELECT 1 FROM projects p
            JOIN project_versions v ON v.id = p.published_version_id AND v.project_id = p.id
            WHERE v.service_category_id = OLD.id
        ) THEN
            RAISE EXCEPTION 'a category used by published content cannot be unpublished';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION guard_approval_evidence() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    evidence_is_private boolean;
BEGIN
    SELECT visibility = 'private' AND deleted_at IS NULL
    INTO evidence_is_private FROM media WHERE id = NEW.evidence_media_id
    FOR UPDATE;
    IF evidence_is_private IS NOT TRUE THEN
        RAISE EXCEPTION 'approval evidence must be live private media';
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION guard_evidence_media() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM approvals WHERE evidence_media_id = OLD.id)
       AND (NEW.visibility <> 'private' OR NEW.deleted_at IS NOT NULL) THEN
        RAISE EXCEPTION 'media used as approval evidence must remain private and not deleted';
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION guard_payload_discriminator() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    expected_key text;
    actual_key text;
BEGIN
    IF TG_TABLE_NAME = 'page_section_versions' THEN
        SELECT section_key INTO expected_key FROM page_sections WHERE id = NEW.page_section_id;
        actual_key := NEW.payload ->> 'section_key';
    ELSE
        SELECT kind INTO expected_key FROM proof_items WHERE id = NEW.proof_item_id;
        actual_key := NEW.payload ->> 'kind';
    END IF;
    IF expected_key IS NULL OR actual_key IS DISTINCT FROM expected_key THEN
        RAISE EXCEPTION 'JSONB payload discriminator must match the identity key';
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION guard_enquiry_consent() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM legal_page_versions v
        JOIN legal_pages p ON p.id = v.legal_page_id
        WHERE v.id = NEW.consent_notice_version_id AND p.page_key = 'privacy'
    ) THEN
        RAISE EXCEPTION 'enquiry consent must reference a privacy notice version';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER users_guard BEFORE UPDATE OR DELETE ON users
FOR EACH ROW EXECUTE FUNCTION protect_users();

CREATE TRIGGER audit_log_guard BEFORE UPDATE OR DELETE ON audit_log
FOR EACH ROW EXECUTE FUNCTION prevent_audit_mutation();
"""

for _table in (
    "page_section_versions", "service_versions", "service_category_versions",
    "project_versions", "proof_item_versions", "faq_versions", "legal_page_versions",
    "product_versions", "site_setting_versions", "project_media",
):
    GUARDS_SQL += f"""
CREATE TRIGGER {_table}_immutable BEFORE UPDATE OR DELETE ON {_table}
FOR EACH ROW EXECUTE FUNCTION prevent_version_mutation();
"""

for _table in EDITORIAL_POINTERS:
    GUARDS_SQL += f"""
CREATE TRIGGER {_table}_publish_guard BEFORE INSERT OR UPDATE ON {_table}
FOR EACH ROW EXECUTE FUNCTION guard_editorial_publish();
"""

GUARDS_SQL += r"""
CREATE TRIGGER service_categories_dependency_guard BEFORE UPDATE OR DELETE ON service_categories
FOR EACH ROW EXECUTE FUNCTION guard_category_dependency();
CREATE TRIGGER approvals_evidence_guard BEFORE INSERT OR UPDATE ON approvals
FOR EACH ROW EXECUTE FUNCTION guard_approval_evidence();
CREATE TRIGGER media_evidence_guard BEFORE UPDATE ON media
FOR EACH ROW EXECUTE FUNCTION guard_evidence_media();
CREATE TRIGGER page_section_versions_payload_guard BEFORE INSERT ON page_section_versions
FOR EACH ROW EXECUTE FUNCTION guard_payload_discriminator();
CREATE TRIGGER proof_item_versions_payload_guard BEFORE INSERT ON proof_item_versions
FOR EACH ROW EXECUTE FUNCTION guard_payload_discriminator();
CREATE TRIGGER enquiries_consent_guard BEFORE INSERT OR UPDATE ON enquiries
FOR EACH ROW EXECUTE FUNCTION guard_enquiry_consent();
"""

DROP_GUARDS_SQL = """
DROP FUNCTION IF EXISTS prevent_version_mutation() CASCADE;
DROP FUNCTION IF EXISTS prevent_audit_mutation() CASCADE;
DROP FUNCTION IF EXISTS protect_users() CASCADE;
DROP FUNCTION IF EXISTS guard_editorial_publish() CASCADE;
DROP FUNCTION IF EXISTS guard_category_dependency() CASCADE;
DROP FUNCTION IF EXISTS guard_approval_evidence() CASCADE;
DROP FUNCTION IF EXISTS guard_evidence_media() CASCADE;
DROP FUNCTION IF EXISTS guard_payload_discriminator() CASCADE;
DROP FUNCTION IF EXISTS guard_enquiry_consent() CASCADE;
"""
