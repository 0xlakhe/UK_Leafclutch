# Phase 1 database schema

Status: implemented foundation, reviewed against the settled Phase 1 decisions.

The backend uses PostgreSQL 15+ (tested with PostgreSQL 16), SQLAlchemy 2.0 async and application-generated UUIDv7 keys, except `public.users.id`, which is the Supabase `auth.users.id`. There are **27 application tables**. The only extension is `citext`; there are no blog, careers, team, applications, AI, redirect or media-variant tables. Supabase Auth owns `auth.users` and its session, password and MFA tables; the application owns the `public.users` profile keyed by `auth.users.id`.

## Data model

### Mermaid ERD

```mermaid
erDiagram
    auth_users ||--o| users : "fk_users_auth_user"
    audit_log }o--|| users : "FK"
    faqs }o--|| users : "FK"
    faqs }o--|| faq_versions : "fk_faqs_draft_version_identity"
    faqs }o--|| faq_versions : "fk_faqs_published_version_identity"
    invites }o--|| users : "FK"
    legal_pages }o--|| legal_page_versions : "fk_legal_pages_published_version_identity"
    legal_pages }o--|| users : "FK"
    legal_pages }o--|| legal_page_versions : "fk_legal_pages_draft_version_identity"
    media }o--|| users : "FK"
    page_sections }o--|| page_section_versions : "fk_page_sections_draft_version_identity"
    page_sections }o--|| users : "FK"
    page_sections }o--|| page_section_versions : "fk_page_sections_published_version_identity"
    products }o--|| product_versions : "fk_products_draft_version_identity"
    products }o--|| users : "FK"
    products }o--|| product_versions : "fk_products_published_version_identity"
    projects }o--|| users : "FK"
    projects }o--|| project_versions : "fk_projects_draft_version_identity"
    projects }o--|| project_versions : "fk_projects_published_version_identity"
    proof_items }o--|| proof_item_versions : "fk_proof_items_published_version_identity"
    proof_items }o--|| users : "FK"
    proof_items }o--|| proof_item_versions : "fk_proof_items_draft_version_identity"
    service_categories }o--|| service_category_versions : "fk_service_categories_draft_version_identity"
    service_categories }o--|| service_category_versions : "fk_service_categories_published_version_identity"
    service_categories }o--|| users : "FK"
    services }o--|| users : "FK"
    services }o--|| service_versions : "fk_services_draft_version_identity"
    services }o--|| service_versions : "fk_services_published_version_identity"
    site_settings }o--|| site_setting_versions : "fk_site_settings_draft_version_identity"
    site_settings }o--|| users : "FK"
    site_settings }o--|| site_setting_versions : "fk_site_settings_published_version_identity"
    faq_versions }o--|| users : "FK"
    faq_versions }o--|| faqs : "FK"
    legal_page_versions }o--|| users : "FK"
    legal_page_versions }o--|| legal_pages : "FK"
    page_section_versions }o--|| page_sections : "FK"
    page_section_versions }o--|| users : "FK"
    product_versions }o--|| users : "FK"
    product_versions }o--|| media : "FK"
    product_versions }o--|| products : "FK"
    project_versions }o--|| service_categories : "FK"
    project_versions }o--|| users : "FK"
    project_versions }o--|| projects : "FK"
    proof_item_versions }o--|| proof_items : "FK"
    proof_item_versions }o--|| media : "FK"
    proof_item_versions }o--|| users : "FK"
    service_category_versions }o--|| service_categories : "FK"
    service_category_versions }o--|| users : "FK"
    service_versions }o--|| media : "FK"
    service_versions }o--|| services : "FK"
    service_versions }o--|| users : "FK"
    service_versions }o--|| service_categories : "FK"
    site_setting_versions }o--|| users : "FK"
    site_setting_versions }o--|| site_settings : "FK"
    approvals }o--|| project_versions : "FK"
    approvals }o--|| proof_item_versions : "FK"
    approvals }o--|| media : "FK"
    enquiries }o--|| legal_page_versions : "FK"
    enquiries }o--|| services : "FK"
    project_media }o--|| media : "FK"
    project_media }o--|| project_versions : "FK"
    email_outbox }o--|| enquiries : "FK"
    enquiry_notes }o--|| users : "FK"
    enquiry_notes }o--|| enquiries : "FK"
```

`auth_users` is Supabase's `auth.users`, outside the 27 application tables. `public.users` is the application profile and is the only side the backend reads or writes.

### Table catalogue

`app uuid7()` is a client-side default. All other defaults below are database defaults. `NULL` means nullable; composite foreign keys are listed in full under the table.

#### `approvals`

| Column                    | Type                         | NULL | Default         | References             |
| ------------------------- | ---------------------------- | ---- | --------------- | ---------------------- |
| `id`                    | `UUID`                     | no   | `app uuid7()` | —                     |
| `project_version_id`    | `UUID`                     | yes  | `—`          | project_versions.id    |
| `proof_item_version_id` | `UUID`                     | yes  | `—`          | proof_item_versions.id |
| `evidence_media_id`     | `UUID`                     | no   | `—`          | media.id               |
| `approved_by`           | `TEXT`                     | no   | `—`          | —                     |
| `approved_on`           | `DATE`                     | no   | `—`          | —                     |
| `expires_on`            | `DATE`                     | yes  | `—`          | —                     |
| `revoked_at`            | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —                     |
| `created_at`            | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                     |

- FK `auto-named` (project_version_id) → (project_versions.id), ON DELETE RESTRICT.
- CHECK `ck_approvals_expiry`: `expires_on IS NULL OR expires_on >= approved_on`.
- CHECK `ck_approvals_exclusive_arc`: `(project_version_id IS NOT NULL)::integer + (proof_item_version_id IS NOT NULL)::integer = 1`.
- FK `auto-named` (proof_item_version_id) → (proof_item_versions.id), ON DELETE RESTRICT.
- PRIMARY KEY (id).
- FK `auto-named` (evidence_media_id) → (media.id), ON DELETE RESTRICT.
- INDEX `uq_approvals_active_project_version` (approvals.project_version_id); UNIQUE; WHERE `revoked_at IS NULL AND project_version_id IS NOT NULL`.
- INDEX `uq_approvals_active_proof_item_version` (approvals.proof_item_version_id); UNIQUE; WHERE `revoked_at IS NULL AND proof_item_version_id IS NOT NULL`.

#### `audit_log`

| Column            | Type                         | NULL | Default         | References |
| ----------------- | ---------------------------- | ---- | --------------- | ---------- |
| `id`            | `UUID`                     | no   | `app uuid7()` | —         |
| `actor_user_id` | `UUID`                     | yes  | `—`          | users.id   |
| `action`        | `TEXT`                     | no   | `—`          | —         |
| `entity_type`   | `TEXT`                     | no   | `—`          | —         |
| `entity_id`     | `UUID`                     | yes  | `—`          | —         |
| `summary`       | `TEXT`                     | no   | `—`          | —         |
| `changes`       | `JSONB`                    | no   | `'{}'::jsonb` | —         |
| `ip_address`    | `INET`                     | yes  | `—`          | —         |
| `user_agent`    | `TEXT`                     | yes  | `—`          | —         |
| `created_at`    | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —         |

- PRIMARY KEY (id).
- FK `auto-named` (actor_user_id) → (users.id), ON DELETE SET NULL.
- CHECK `ck_audit_log_changes_object`: `jsonb_typeof(changes) = 'object'`.
- INDEX `ix_audit_log_actor_user_id` (audit_log.actor_user_id).
- INDEX `ix_audit_log_created_at` (audit_log.created_at).
- INDEX `ix_audit_log_entity` (audit_log.entity_type, audit_log.entity_id).

#### `email_outbox`

| Column              | Type                         | NULL | Default         | References   |
| ------------------- | ---------------------------- | ---- | --------------- | ------------ |
| `id`              | `UUID`                     | no   | `app uuid7()` | —           |
| `kind`            | `VARCHAR(60)`              | no   | `—`          | —           |
| `recipient`       | `CITEXT`                   | no   | `—`          | —           |
| `reply_to`        | `CITEXT`                   | yes  | `—`          | —           |
| `subject`         | `TEXT`                     | no   | `—`          | —           |
| `text_body`       | `TEXT`                     | no   | `—`          | —           |
| `html_body`       | `TEXT`                     | yes  | `—`          | —           |
| `template_data`   | `JSONB`                    | no   | `'{}'::jsonb` | —           |
| `status`          | `VARCHAR(20)`              | no   | `pending`     | —           |
| `attempts`        | `INTEGER`                  | no   | `0`           | —           |
| `next_attempt_at` | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —           |
| `last_error`      | `TEXT`                     | yes  | `—`          | —           |
| `sent_at`         | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —           |
| `created_at`      | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —           |
| `enquiry_id`      | `UUID`                     | yes  | `—`          | enquiries.id |

- CHECK `ck_email_outbox_status`: `status IN ('pending', 'processing', 'sent', 'failed')`.
- CHECK `ck_email_outbox_template_object`: `jsonb_typeof(template_data) = 'object'`.
- FK `auto-named` (enquiry_id) → (enquiries.id), ON DELETE CASCADE.
- CHECK `ck_email_outbox_attempts`: `attempts >= 0`.
- PRIMARY KEY (id).
- INDEX `ix_email_outbox_enquiry_id` (email_outbox.enquiry_id).
- INDEX `ix_email_outbox_status_next_attempt` (email_outbox.status, email_outbox.next_attempt_at).

#### `enquiries`

| Column                           | Type                         | NULL | Default         | References             |
| -------------------------------- | ---------------------------- | ---- | --------------- | ---------------------- |
| `id`                           | `UUID`                     | no   | `app uuid7()` | —                     |
| `name`                         | `TEXT`                     | no   | `—`          | —                     |
| `email`                        | `CITEXT`                   | no   | `—`          | —                     |
| `company`                      | `TEXT`                     | yes  | `—`          | —                     |
| `service_id`                   | `UUID`                     | yes  | `—`          | services.id            |
| `service_label`                | `TEXT`                     | no   | `—`          | —                     |
| `message`                      | `TEXT`                     | no   | `—`          | —                     |
| `source_page`                  | `TEXT`                     | no   | `—`          | —                     |
| `consent_notice_version_id`    | `UUID`                     | no   | `—`          | legal_page_versions.id |
| `consent_notice_version_label` | `TEXT`                     | no   | `—`          | —                     |
| `status`                       | `VARCHAR(20)`              | no   | `New`         | —                     |
| `first_replied_at`             | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —                     |
| `created_at`                   | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                     |

- FK `auto-named` (consent_notice_version_id) → (legal_page_versions.id), ON DELETE RESTRICT.
- FK `auto-named` (service_id) → (services.id), ON DELETE SET NULL.
- PRIMARY KEY (id).
- CHECK `ck_enquiries_status`: `status IN ('New', 'In progress', 'Closed')`.
- INDEX `ix_enquiries_consent_version_id` (enquiries.consent_notice_version_id).
- INDEX `ix_enquiries_created_at` (enquiries.created_at DESC, enquiries.id DESC).
- INDEX `ix_enquiries_email` (enquiries.email).
- INDEX `ix_enquiries_service_id` (enquiries.service_id).
- INDEX `ix_enquiries_status_created_at` (enquiries.status, created_at DESC).

#### `enquiry_notes`

| Column             | Type                         | NULL | Default         | References   |
| ------------------ | ---------------------------- | ---- | --------------- | ------------ |
| `id`             | `UUID`                     | no   | `app uuid7()` | —           |
| `enquiry_id`     | `UUID`                     | no   | `—`          | enquiries.id |
| `author_user_id` | `UUID`                     | yes  | `—`          | users.id     |
| `body`           | `TEXT`                     | no   | `—`          | —           |
| `created_at`     | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —           |

- FK `auto-named` (author_user_id) → (users.id), ON DELETE RESTRICT.
- FK `auto-named` (enquiry_id) → (enquiries.id), ON DELETE CASCADE.
- PRIMARY KEY (id).
- INDEX `ix_enquiry_notes_enquiry_id` (enquiry_notes.enquiry_id).

#### `faq_versions`

| Column                 | Type                         | NULL | Default         | References |
| ---------------------- | ---------------------------- | ---- | --------------- | ---------- |
| `faq_id`             | `UUID`                     | no   | `—`          | faqs.id    |
| `question`           | `TEXT`                     | no   | `—`          | —         |
| `answer`             | `TEXT`                     | no   | `—`          | —         |
| `id`                 | `UUID`                     | no   | `app uuid7()` | —         |
| `version_number`     | `INTEGER`                  | no   | `—`          | —         |
| `created_at`         | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —         |
| `created_by_user_id` | `UUID`                     | yes  | `—`          | users.id   |

- CHECK `ck_faq_versions_number_positive`: `version_number > 0`.
- UNIQUE `uq_faq_versions_identity_id` (faq_id, id).
- UNIQUE `uq_faq_versions_number` (faq_id, version_number).
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- PRIMARY KEY (id).
- FK `auto-named` (faq_id) → (faqs.id), ON DELETE RESTRICT.

#### `faqs`

| Column                   | Type                         | NULL | Default         | References                               |
| ------------------------ | ---------------------------- | ---- | --------------- | ---------------------------------------- |
| `draft_sort_order`     | `INTEGER`                  | no   | `0`           | —                                       |
| `published_sort_order` | `INTEGER`                  | no   | `0`           | —                                       |
| `id`                   | `UUID`                     | no   | `app uuid7()` | faq_versions.faq_id, faq_versions.faq_id |
| `draft_version_id`     | `UUID`                     | yes  | `—`          | faq_versions.id                          |
| `published_version_id` | `UUID`                     | yes  | `—`          | faq_versions.id                          |
| `draft_state`          | `VARCHAR(20)`              | no   | `draft`       | —                                       |
| `created_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                       |
| `updated_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                       |
| `created_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                 |
| `updated_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                 |
| `deleted_at`           | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —                                       |

- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- CHECK `ck_faqs_sort_orders`: `draft_sort_order >= 0 AND published_sort_order >= 0`.
- PRIMARY KEY (id).
- FK `auto-named` (updated_by_user_id) → (users.id), ON DELETE RESTRICT.
- CHECK `ck_faqs_draft_state`: `draft_state IN ('draft', 'in_review')`.
- FK `fk_faqs_draft_version_identity` (id, draft_version_id) → (faq_versions.faq_id, faq_versions.id), ON DELETE RESTRICT.
- FK `fk_faqs_published_version_identity` (id, published_version_id) → (faq_versions.faq_id, faq_versions.id), ON DELETE RESTRICT.
- INDEX `ix_faqs_draft_version_id` (faqs.draft_version_id).
- INDEX `ix_faqs_live_order` (faqs.published_sort_order, faqs.id); WHERE `deleted_at IS NULL`.
- INDEX `ix_faqs_published_order` (faqs.published_sort_order); WHERE `published_version_id IS NOT NULL AND deleted_at IS NULL`.
- INDEX `ix_faqs_published_version_id` (faqs.published_version_id).

#### `invites`

| Column                  | Type                         | NULL | Default         | References |
| ----------------------- | ---------------------------- | ---- | --------------- | ---------- |
| `id`                  | `UUID`                     | no   | `app uuid7()` | —         |
| `name`                | `TEXT`                     | no   | `—`          | —         |
| `email`               | `CITEXT`                   | no   | `—`          | —         |
| `role`                | `VARCHAR(20)`              | no   | `—`          | —         |
| `token_hash`          | `VARCHAR(64)`              | no   | `—`          | —         |
| `invited_by_user_id`  | `UUID`                     | yes  | `—`          | users.id   |
| `accepted_by_user_id` | `UUID`                     | yes  | `—`          | users.id   |
| `created_at`          | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —         |
| `expires_at`          | `TIMESTAMP WITH TIME ZONE` | no   | `—`          | —         |
| `accepted_at`         | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —         |
| `revoked_at`          | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —         |

- PRIMARY KEY (id).
- FK `auto-named` (invited_by_user_id) → (users.id), ON DELETE RESTRICT.
- CHECK `ck_invites_seven_day_expiry`: `expires_at > created_at AND expires_at <= created_at + INTERVAL '7 days'`.
- UNIQUE `None` (token_hash).
- CHECK `ck_invites_role`: `role IN ('Admin', 'Editor')`.
- FK `auto-named` (accepted_by_user_id) → (users.id), ON DELETE RESTRICT.
- INDEX `ix_invites_email` (invites.email).
- `name` is supplied by the inviting Admin; acceptance supplies only the token and password. The token is app-generated, hashed at rest and sent through the Resend outbox; Supabase's own invite email is not used.

#### `legal_page_versions`

| Column                 | Type                         | NULL | Default         | References     |
| ---------------------- | ---------------------------- | ---- | --------------- | -------------- |
| `legal_page_id`      | `UUID`                     | no   | `—`          | legal_pages.id |
| `title`              | `TEXT`                     | no   | `—`          | —             |
| `body`               | `TEXT`                     | no   | `—`          | —             |
| `effective_on`       | `DATE`                     | no   | `—`          | —             |
| `author_id`          | `UUID`                     | no   | `—`          | users.id       |
| `approver_id`        | `UUID`                     | yes  | `—`          | users.id       |
| `approved_at`        | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —             |
| `id`                 | `UUID`                     | no   | `app uuid7()` | —             |
| `version_number`     | `INTEGER`                  | no   | `—`          | —             |
| `created_at`         | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —             |
| `created_by_user_id` | `UUID`                     | yes  | `—`          | users.id       |

- CHECK `ck_legal_page_versions_number_positive`: `version_number > 0`.
- FK `auto-named` (approver_id) → (users.id), ON DELETE RESTRICT.
- PRIMARY KEY (id).
- FK `auto-named` (legal_page_id) → (legal_pages.id), ON DELETE RESTRICT.
- UNIQUE `uq_legal_page_versions_number` (legal_page_id, version_number).
- CHECK `ck_legal_page_versions_approver_differs`: `approver_id IS NULL OR approver_id <> author_id`.
- UNIQUE `uq_legal_page_versions_identity_id` (legal_page_id, id).
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- FK `auto-named` (author_id) → (users.id), ON DELETE RESTRICT.
- CHECK `ck_legal_page_versions_approval_pair`: `(approver_id IS NULL) = (approved_at IS NULL)`.

#### `legal_pages`

| Column                   | Type                         | NULL | Default         | References                                                           |
| ------------------------ | ---------------------------- | ---- | --------------- | -------------------------------------------------------------------- |
| `page_key`             | `VARCHAR(40)`              | no   | `—`          | —                                                                   |
| `slug`                 | `VARCHAR(160)`             | no   | `—`          | —                                                                   |
| `id`                   | `UUID`                     | no   | `app uuid7()` | legal_page_versions.legal_page_id, legal_page_versions.legal_page_id |
| `draft_version_id`     | `UUID`                     | yes  | `—`          | legal_page_versions.id                                               |
| `published_version_id` | `UUID`                     | yes  | `—`          | legal_page_versions.id                                               |
| `draft_state`          | `VARCHAR(20)`              | no   | `draft`       | —                                                                   |
| `created_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                                   |
| `updated_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                                   |
| `created_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                             |
| `updated_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                             |
| `deleted_at`           | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —                                                                   |

- PRIMARY KEY (id).
- FK `fk_legal_pages_published_version_identity` (id, published_version_id) → (legal_page_versions.legal_page_id, legal_page_versions.id), ON DELETE RESTRICT.
- FK `auto-named` (updated_by_user_id) → (users.id), ON DELETE RESTRICT.
- FK `fk_legal_pages_draft_version_identity` (id, draft_version_id) → (legal_page_versions.legal_page_id, legal_page_versions.id), ON DELETE RESTRICT.
- CHECK `ck_legal_pages_page_key`: `page_key IN ('privacy', 'cookies', 'terms', 'accessibility')`.
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- CHECK `ck_legal_pages_draft_state`: `draft_state IN ('draft', 'in_review')`.
- INDEX `ix_legal_pages_draft_version_id` (legal_pages.draft_version_id).
- INDEX `ix_legal_pages_published_version_id` (legal_pages.published_version_id).
- INDEX `uq_legal_pages_live_key` (legal_pages.page_key); UNIQUE; WHERE `deleted_at IS NULL`.
- INDEX `uq_legal_pages_live_slug` (legal_pages.slug); UNIQUE; WHERE `deleted_at IS NULL`.

#### `media`

| Column                | Type                         | NULL | Default         | References |
| --------------------- | ---------------------------- | ---- | --------------- | ---------- |
| `id`                | `UUID`                     | no   | `app uuid7()` | —         |
| `bucket`            | `TEXT`                     | no   | `—`          | —         |
| `object_key`        | `TEXT`                     | no   | `—`          | —         |
| `original_filename` | `TEXT`                     | no   | `—`          | —         |
| `mime_type`         | `TEXT`                     | no   | `—`          | —         |
| `byte_size`         | `BIGINT`                   | no   | `—`          | —         |
| `width`             | `INTEGER`                  | yes  | `—`          | —         |
| `height`            | `INTEGER`                  | yes  | `—`          | —         |
| `checksum`          | `TEXT`                     | no   | `—`          | —         |
| `alt_text`          | `TEXT`                     | yes  | `—`          | —         |
| `visibility`        | `VARCHAR(20)`              | no   | `—`          | —         |
| `uploader_user_id`  | `UUID`                     | yes  | `—`          | users.id   |
| `created_at`        | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —         |
| `deleted_at`        | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —         |

- CHECK `ck_media_byte_size`: `byte_size >= 0`.
- CHECK `ck_media_public_image_alt`: `visibility = 'private' OR lower(mime_type) NOT LIKE 'image/%' OR (alt_text IS NOT NULL AND btrim(alt_text) <> '')`.
- CHECK `ck_media_width`: `width IS NULL OR width > 0`.
- CHECK `ck_media_height`: `height IS NULL OR height > 0`.
- FK `auto-named` (uploader_user_id) → (users.id), ON DELETE RESTRICT.
- PRIMARY KEY (id).
- CHECK `ck_media_visibility`: `visibility IN ('public', 'private')`.
- UNIQUE `uq_media_bucket_key` (bucket, object_key).
- INDEX `ix_media_live_created_at` (media.created_at DESC, media.id DESC); WHERE `deleted_at IS NULL`.
- INDEX `ix_media_uploader_user_id` (media.uploader_user_id).

#### `page_section_versions`

| Column                 | Type                         | NULL | Default         | References       |
| ---------------------- | ---------------------------- | ---- | --------------- | ---------------- |
| `page_section_id`    | `UUID`                     | no   | `—`          | page_sections.id |
| `payload`            | `JSONB`                    | no   | `—`          | —               |
| `id`                 | `UUID`                     | no   | `app uuid7()` | —               |
| `version_number`     | `INTEGER`                  | no   | `—`          | —               |
| `created_at`         | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —               |
| `created_by_user_id` | `UUID`                     | yes  | `—`          | users.id         |

- UNIQUE `uq_page_section_versions_number` (page_section_id, version_number).
- UNIQUE `uq_page_section_versions_identity_id` (page_section_id, id).
- CHECK `ck_page_section_versions_payload_object`: `jsonb_typeof(payload) = 'object'`.
- FK `auto-named` (page_section_id) → (page_sections.id), ON DELETE RESTRICT.
- PRIMARY KEY (id).
- CHECK `ck_page_section_versions_number_positive`: `version_number > 0`.
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.

#### `page_sections`

| Column                   | Type                         | NULL | Default         | References                                                                   |
| ------------------------ | ---------------------------- | ---- | --------------- | ---------------------------------------------------------------------------- |
| `section_key`          | `VARCHAR(40)`              | no   | `—`          | —                                                                           |
| `position`             | `INTEGER`                  | no   | `—`          | —                                                                           |
| `id`                   | `UUID`                     | no   | `app uuid7()` | page_section_versions.page_section_id, page_section_versions.page_section_id |
| `draft_version_id`     | `UUID`                     | yes  | `—`          | page_section_versions.id                                                     |
| `published_version_id` | `UUID`                     | yes  | `—`          | page_section_versions.id                                                     |
| `draft_state`          | `VARCHAR(20)`              | no   | `draft`       | —                                                                           |
| `created_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                                           |
| `updated_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                                           |
| `created_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                                     |
| `updated_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                                     |
| `deleted_at`           | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —                                                                           |

- FK `fk_page_sections_draft_version_identity` (id, draft_version_id) → (page_section_versions.page_section_id, page_section_versions.id), ON DELETE RESTRICT.
- FK `auto-named` (updated_by_user_id) → (users.id), ON DELETE RESTRICT.
- CHECK `ck_page_sections_draft_state`: `draft_state IN ('draft', 'in_review')`.
- FK `fk_page_sections_published_version_identity` (id, published_version_id) → (page_section_versions.page_section_id, page_section_versions.id), ON DELETE RESTRICT.
- CHECK `ck_page_sections_position`: `position BETWEEN 1 AND 10`.
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- PRIMARY KEY (id).
- CHECK `ck_page_sections_section_key`: `section_key IN ('hero', 'proof_figures', 'services', 'not_sure', 'featured_work', 'how_we_work', 'about', 'testimonials', 'faqs', 'contact')`.
- INDEX `ix_page_sections_draft_version_id` (page_sections.draft_version_id).
- INDEX `ix_page_sections_published_version_id` (page_sections.published_version_id).
- INDEX `uq_page_sections_live_key` (page_sections.section_key); UNIQUE; WHERE `deleted_at IS NULL`.
- INDEX `uq_page_sections_live_position` (page_sections.position); UNIQUE; WHERE `deleted_at IS NULL`.

#### `product_versions`

| Column                  | Type                         | NULL | Default         | References  |
| ----------------------- | ---------------------------- | ---- | --------------- | ----------- |
| `product_id`          | `UUID`                     | no   | `—`          | products.id |
| `cover_media_id`      | `UUID`                     | yes  | `—`          | media.id    |
| `name`                | `TEXT`                     | no   | `—`          | —          |
| `summary`             | `TEXT`                     | no   | `—`          | —          |
| `description`         | `TEXT`                     | yes  | `—`          | —          |
| `author_id`           | `UUID`                     | yes  | `—`          | users.id    |
| `approved_for_uk`     | `BOOLEAN`                  | no   | `false`       | —          |
| `approved_by_user_id` | `UUID`                     | yes  | `—`          | users.id    |
| `approved_at`         | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —          |
| `id`                  | `UUID`                     | no   | `app uuid7()` | —          |
| `version_number`      | `INTEGER`                  | no   | `—`          | —          |
| `created_at`          | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —          |
| `created_by_user_id`  | `UUID`                     | yes  | `—`          | users.id    |

- CHECK `ck_product_versions_number_positive`: `version_number > 0`.
- UNIQUE `uq_product_versions_identity_id` (product_id, id).
- UNIQUE `uq_product_versions_number` (product_id, version_number).
- CHECK `ck_product_versions_uk_approval`: `(approved_for_uk AND approved_by_user_id IS NOT NULL AND approved_at IS NOT NULL) OR (NOT approved_for_uk AND approved_by_user_id IS NULL AND approved_at IS NULL)`.
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- FK `auto-named` (author_id) → (users.id), ON DELETE RESTRICT.
- PRIMARY KEY (id).
- FK `auto-named` (cover_media_id) → (media.id), ON DELETE RESTRICT.
- FK `auto-named` (approved_by_user_id) → (users.id), ON DELETE RESTRICT.
- FK `auto-named` (product_id) → (products.id), ON DELETE RESTRICT.
- `author_id` records the draft author: new drafts and unpublish clones set it to the acting user, and approval clones preserve the source version's `author_id` while `created_by_user_id` and `approved_by_user_id` record the approver. It is nullable only for legacy rows; revision `334652d7d6c9` backfilled unapproved rows from `created_by_user_id` and left approved rows `NULL` so an approver is never reported as author.

#### `products`

| Column                   | Type                         | NULL | Default         | References                                               |
| ------------------------ | ---------------------------- | ---- | --------------- | -------------------------------------------------------- |
| `slug`                 | `VARCHAR(160)`             | no   | `—`          | —                                                       |
| `draft_sort_order`     | `INTEGER`                  | no   | `0`           | —                                                       |
| `published_sort_order` | `INTEGER`                  | no   | `0`           | —                                                       |
| `id`                   | `UUID`                     | no   | `app uuid7()` | product_versions.product_id, product_versions.product_id |
| `draft_version_id`     | `UUID`                     | yes  | `—`          | product_versions.id                                      |
| `published_version_id` | `UUID`                     | yes  | `—`          | product_versions.id                                      |
| `draft_state`          | `VARCHAR(20)`              | no   | `draft`       | —                                                       |
| `created_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                       |
| `updated_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                       |
| `created_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                 |
| `updated_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                 |
| `deleted_at`           | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —                                                       |

- CHECK `ck_products_sort_orders`: `draft_sort_order >= 0 AND published_sort_order >= 0`.
- CHECK `ck_products_draft_state`: `draft_state IN ('draft', 'in_review')`.
- FK `fk_products_draft_version_identity` (id, draft_version_id) → (product_versions.product_id, product_versions.id), ON DELETE RESTRICT.
- FK `auto-named` (updated_by_user_id) → (users.id), ON DELETE RESTRICT.
- FK `fk_products_published_version_identity` (id, published_version_id) → (product_versions.product_id, product_versions.id), ON DELETE RESTRICT.
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- PRIMARY KEY (id).
- INDEX `ix_products_draft_version_id` (products.draft_version_id).
- INDEX `ix_products_live_order` (products.published_sort_order, products.id); WHERE `deleted_at IS NULL`.
- INDEX `ix_products_published_order` (products.published_sort_order); WHERE `published_version_id IS NOT NULL AND deleted_at IS NULL`.
- INDEX `ix_products_published_version_id` (products.published_version_id).
- INDEX `uq_products_live_slug` (products.slug); UNIQUE; WHERE `deleted_at IS NULL`.

#### `project_media`

| Column                 | Type            | NULL | Default         | References          |
| ---------------------- | --------------- | ---- | --------------- | ------------------- |
| `id`                 | `UUID`        | no   | `app uuid7()` | —                  |
| `project_version_id` | `UUID`        | no   | `—`          | project_versions.id |
| `media_id`           | `UUID`        | no   | `—`          | media.id            |
| `role`               | `VARCHAR(20)` | no   | `—`          | —                  |
| `sort_order`         | `INTEGER`     | no   | `0`           | —                  |

- UNIQUE `uq_project_media_order` (project_version_id, role, sort_order).
- PRIMARY KEY (id).
- CHECK `ck_project_media_sort_order`: `sort_order >= 0`.
- FK `auto-named` (media_id) → (media.id), ON DELETE RESTRICT.
- CHECK `ck_project_media_role`: `role IN ('cover', 'screenshot')`.
- FK `auto-named` (project_version_id) → (project_versions.id), ON DELETE CASCADE.
- INDEX `ix_project_media_media_id` (project_media.media_id).

#### `project_versions`

| Column                  | Type                         | NULL | Default          | References            |
| ----------------------- | ---------------------------- | ---- | ---------------- | --------------------- |
| `project_id`          | `UUID`                     | no   | `—`           | projects.id           |
| `service_category_id` | `UUID`                     | yes  | `—`           | service_categories.id |
| `title`               | `TEXT`                     | no   | `—`           | —                    |
| `client_need`         | `TEXT`                     | no   | `—`           | —                    |
| `work_done`           | `TEXT`                     | no   | `—`           | —                    |
| `result`              | `TEXT`                     | yes  | `—`           | —                    |
| `technologies`        | `TEXT[]`                   | no   | `'{}'::text[]` | —                    |
| `id`                  | `UUID`                     | no   | `app uuid7()`  | —                    |
| `version_number`      | `INTEGER`                  | no   | `—`           | —                    |
| `created_at`          | `TIMESTAMP WITH TIME ZONE` | no   | `now()`        | —                    |
| `created_by_user_id`  | `UUID`                     | yes  | `—`           | users.id              |

- FK `auto-named` (service_category_id) → (service_categories.id), ON DELETE RESTRICT.
- CHECK `ck_project_versions_number_positive`: `version_number > 0`.
- UNIQUE `uq_project_versions_number` (project_id, version_number).
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- FK `auto-named` (project_id) → (projects.id), ON DELETE RESTRICT.
- PRIMARY KEY (id).
- UNIQUE `uq_project_versions_identity_id` (project_id, id).
- INDEX `ix_project_versions_category_id` (project_versions.service_category_id).

#### `projects`

| Column                   | Type                         | NULL | Default         | References                                               |
| ------------------------ | ---------------------------- | ---- | --------------- | -------------------------------------------------------- |
| `slug`                 | `VARCHAR(160)`             | no   | `—`          | —                                                       |
| `draft_sort_order`     | `INTEGER`                  | no   | `0`           | —                                                       |
| `published_sort_order` | `INTEGER`                  | no   | `0`           | —                                                       |
| `id`                   | `UUID`                     | no   | `app uuid7()` | project_versions.project_id, project_versions.project_id |
| `draft_version_id`     | `UUID`                     | yes  | `—`          | project_versions.id                                      |
| `published_version_id` | `UUID`                     | yes  | `—`          | project_versions.id                                      |
| `draft_state`          | `VARCHAR(20)`              | no   | `draft`       | —                                                       |
| `created_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                       |
| `updated_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                       |
| `created_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                 |
| `updated_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                 |
| `deleted_at`           | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —                                                       |

- PRIMARY KEY (id).
- FK `auto-named` (updated_by_user_id) → (users.id), ON DELETE RESTRICT.
- CHECK `ck_projects_sort_orders`: `draft_sort_order >= 0 AND published_sort_order >= 0`.
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- FK `fk_projects_draft_version_identity` (id, draft_version_id) → (project_versions.project_id, project_versions.id), ON DELETE RESTRICT.
- FK `fk_projects_published_version_identity` (id, published_version_id) → (project_versions.project_id, project_versions.id), ON DELETE RESTRICT.
- CHECK `ck_projects_draft_state`: `draft_state IN ('draft', 'in_review')`.
- INDEX `ix_projects_draft_version_id` (projects.draft_version_id).
- INDEX `ix_projects_live_order` (projects.published_sort_order, projects.id); WHERE `deleted_at IS NULL`.
- INDEX `ix_projects_published_order` (projects.published_sort_order); WHERE `published_version_id IS NOT NULL AND deleted_at IS NULL`.
- INDEX `ix_projects_published_version_id` (projects.published_version_id).
- INDEX `uq_projects_live_slug` (projects.slug); UNIQUE; WHERE `deleted_at IS NULL`.

#### `proof_item_versions`

| Column                 | Type                         | NULL | Default         | References     |
| ---------------------- | ---------------------------- | ---- | --------------- | -------------- |
| `proof_item_id`      | `UUID`                     | no   | `—`          | proof_items.id |
| `media_id`           | `UUID`                     | yes  | `—`          | media.id       |
| `payload`            | `JSONB`                    | no   | `—`          | —             |
| `id`                 | `UUID`                     | no   | `app uuid7()` | —             |
| `version_number`     | `INTEGER`                  | no   | `—`          | —             |
| `created_at`         | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —             |
| `created_by_user_id` | `UUID`                     | yes  | `—`          | users.id       |

- FK `auto-named` (proof_item_id) → (proof_items.id), ON DELETE RESTRICT.
- CHECK `ck_proof_item_versions_number_positive`: `version_number > 0`.
- PRIMARY KEY (id).
- FK `auto-named` (media_id) → (media.id), ON DELETE RESTRICT.
- UNIQUE `uq_proof_item_versions_identity_id` (proof_item_id, id).
- CHECK `ck_proof_item_versions_payload_object`: `jsonb_typeof(payload) = 'object'`.
- UNIQUE `uq_proof_item_versions_number` (proof_item_id, version_number).
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.

#### `proof_items`

| Column                   | Type                         | NULL | Default         | References                                                           |
| ------------------------ | ---------------------------- | ---- | --------------- | -------------------------------------------------------------------- |
| `kind`                 | `VARCHAR(20)`              | no   | `—`          | —                                                                   |
| `draft_sort_order`     | `INTEGER`                  | no   | `0`           | —                                                                   |
| `published_sort_order` | `INTEGER`                  | no   | `0`           | —                                                                   |
| `id`                   | `UUID`                     | no   | `app uuid7()` | proof_item_versions.proof_item_id, proof_item_versions.proof_item_id |
| `draft_version_id`     | `UUID`                     | yes  | `—`          | proof_item_versions.id                                               |
| `published_version_id` | `UUID`                     | yes  | `—`          | proof_item_versions.id                                               |
| `draft_state`          | `VARCHAR(20)`              | no   | `draft`       | —                                                                   |
| `created_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                                   |
| `updated_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                                   |
| `created_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                             |
| `updated_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                             |
| `deleted_at`           | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —                                                                   |

- PRIMARY KEY (id).
- FK `fk_proof_items_published_version_identity` (id, published_version_id) → (proof_item_versions.proof_item_id, proof_item_versions.id), ON DELETE RESTRICT.
- FK `auto-named` (updated_by_user_id) → (users.id), ON DELETE RESTRICT.
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- CHECK `ck_proof_items_draft_state`: `draft_state IN ('draft', 'in_review')`.
- FK `fk_proof_items_draft_version_identity` (id, draft_version_id) → (proof_item_versions.proof_item_id, proof_item_versions.id), ON DELETE RESTRICT.
- CHECK `ck_proof_items_sort_orders`: `draft_sort_order >= 0 AND published_sort_order >= 0`.
- CHECK `ck_proof_items_kind`: `kind IN ('figure', 'testimonial', 'logo')`.
- INDEX `ix_proof_items_draft_version_id` (proof_items.draft_version_id).
- INDEX `ix_proof_items_live_order` (proof_items.published_sort_order, proof_items.id); WHERE `deleted_at IS NULL`.
- INDEX `ix_proof_items_published_order` (proof_items.published_sort_order); WHERE `published_version_id IS NOT NULL AND deleted_at IS NULL`.
- INDEX `ix_proof_items_published_version_id` (proof_items.published_version_id).

#### `service_categories`

| Column                   | Type                         | NULL | Default         | References                                                                                   |
| ------------------------ | ---------------------------- | ---- | --------------- | -------------------------------------------------------------------------------------------- |
| `slug`                 | `VARCHAR(160)`             | no   | `—`          | —                                                                                           |
| `draft_sort_order`     | `INTEGER`                  | no   | `0`           | —                                                                                           |
| `published_sort_order` | `INTEGER`                  | no   | `0`           | —                                                                                           |
| `id`                   | `UUID`                     | no   | `app uuid7()` | service_category_versions.service_category_id, service_category_versions.service_category_id |
| `draft_version_id`     | `UUID`                     | yes  | `—`          | service_category_versions.id                                                                 |
| `published_version_id` | `UUID`                     | yes  | `—`          | service_category_versions.id                                                                 |
| `draft_state`          | `VARCHAR(20)`              | no   | `draft`       | —                                                                                           |
| `created_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                                                           |
| `updated_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                                                           |
| `created_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                                                     |
| `updated_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                                                     |
| `deleted_at`           | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —                                                                                           |

- FK `fk_service_categories_draft_version_identity` (id, draft_version_id) → (service_category_versions.service_category_id, service_category_versions.id), ON DELETE RESTRICT.
- CHECK `ck_service_categories_draft_state`: `draft_state IN ('draft', 'in_review')`.
- CHECK `ck_service_categories_sort_orders`: `draft_sort_order >= 0 AND published_sort_order >= 0`.
- PRIMARY KEY (id).
- FK `fk_service_categories_published_version_identity` (id, published_version_id) → (service_category_versions.service_category_id, service_category_versions.id), ON DELETE RESTRICT.
- FK `auto-named` (updated_by_user_id) → (users.id), ON DELETE RESTRICT.
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- INDEX `ix_service_categories_draft_version_id` (service_categories.draft_version_id).
- INDEX `ix_service_categories_live_order` (service_categories.published_sort_order, service_categories.id); WHERE `deleted_at IS NULL`.
- INDEX `ix_service_categories_published_order` (service_categories.published_sort_order); WHERE `published_version_id IS NOT NULL AND deleted_at IS NULL`.
- INDEX `ix_service_categories_published_version_id` (service_categories.published_version_id).
- INDEX `uq_service_categories_live_slug` (service_categories.slug); UNIQUE; WHERE `deleted_at IS NULL`.

#### `service_category_versions`

| Column                  | Type                         | NULL | Default         | References            |
| ----------------------- | ---------------------------- | ---- | --------------- | --------------------- |
| `service_category_id` | `UUID`                     | no   | `—`          | service_categories.id |
| `name`                | `TEXT`                     | no   | `—`          | —                    |
| `description`         | `TEXT`                     | yes  | `—`          | —                    |
| `id`                  | `UUID`                     | no   | `app uuid7()` | —                    |
| `version_number`      | `INTEGER`                  | no   | `—`          | —                    |
| `created_at`          | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                    |
| `created_by_user_id`  | `UUID`                     | yes  | `—`          | users.id              |

- FK `auto-named` (service_category_id) → (service_categories.id), ON DELETE RESTRICT.
- UNIQUE `uq_service_category_versions_number` (service_category_id, version_number).
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- UNIQUE `uq_service_category_versions_identity_id` (service_category_id, id).
- CHECK `ck_service_category_versions_number_positive`: `version_number > 0`.
- PRIMARY KEY (id).

#### `service_versions`

| Column                  | Type                         | NULL | Default         | References            |
| ----------------------- | ---------------------------- | ---- | --------------- | --------------------- |
| `service_id`          | `UUID`                     | no   | `—`          | services.id           |
| `service_category_id` | `UUID`                     | no   | `—`          | service_categories.id |
| `icon_media_id`       | `UUID`                     | yes  | `—`          | media.id              |
| `title`               | `TEXT`                     | no   | `—`          | —                    |
| `short_description`   | `TEXT`                     | no   | `—`          | —                    |
| `long_description`    | `TEXT`                     | yes  | `—`          | —                    |
| `id`                  | `UUID`                     | no   | `app uuid7()` | —                    |
| `version_number`      | `INTEGER`                  | no   | `—`          | —                    |
| `created_at`          | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                    |
| `created_by_user_id`  | `UUID`                     | yes  | `—`          | users.id              |

- FK `auto-named` (icon_media_id) → (media.id), ON DELETE RESTRICT.
- CHECK `ck_service_versions_number_positive`: `version_number > 0`.
- FK `auto-named` (service_id) → (services.id), ON DELETE RESTRICT.
- UNIQUE `uq_service_versions_number` (service_id, version_number).
- PRIMARY KEY (id).
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- FK `auto-named` (service_category_id) → (service_categories.id), ON DELETE RESTRICT.
- UNIQUE `uq_service_versions_identity_id` (service_id, id).
- INDEX `ix_service_versions_category_id` (service_versions.service_category_id).

#### `services`

| Column                   | Type                         | NULL | Default         | References                                               |
| ------------------------ | ---------------------------- | ---- | --------------- | -------------------------------------------------------- |
| `slug`                 | `VARCHAR(160)`             | no   | `—`          | —                                                       |
| `draft_sort_order`     | `INTEGER`                  | no   | `0`           | —                                                       |
| `published_sort_order` | `INTEGER`                  | no   | `0`           | —                                                       |
| `id`                   | `UUID`                     | no   | `app uuid7()` | service_versions.service_id, service_versions.service_id |
| `draft_version_id`     | `UUID`                     | yes  | `—`          | service_versions.id                                      |
| `published_version_id` | `UUID`                     | yes  | `—`          | service_versions.id                                      |
| `draft_state`          | `VARCHAR(20)`              | no   | `draft`       | —                                                       |
| `created_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                       |
| `updated_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                       |
| `created_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                 |
| `updated_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                 |
| `deleted_at`           | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —                                                       |

- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- FK `fk_services_draft_version_identity` (id, draft_version_id) → (service_versions.service_id, service_versions.id), ON DELETE RESTRICT.
- PRIMARY KEY (id).
- FK `fk_services_published_version_identity` (id, published_version_id) → (service_versions.service_id, service_versions.id), ON DELETE RESTRICT.
- CHECK `ck_services_draft_state`: `draft_state IN ('draft', 'in_review')`.
- CHECK `ck_services_sort_orders`: `draft_sort_order >= 0 AND published_sort_order >= 0`.
- FK `auto-named` (updated_by_user_id) → (users.id), ON DELETE RESTRICT.
- INDEX `ix_services_draft_version_id` (services.draft_version_id).
- INDEX `ix_services_live_order` (services.published_sort_order, services.id); WHERE `deleted_at IS NULL`.
- INDEX `ix_services_published_order` (services.published_sort_order); WHERE `published_version_id IS NOT NULL AND deleted_at IS NULL`.
- INDEX `ix_services_published_version_id` (services.published_version_id).
- INDEX `uq_services_live_slug` (services.slug); UNIQUE; WHERE `deleted_at IS NULL`.

#### `site_setting_versions`

| Column                       | Type                         | NULL | Default         | References       |
| ---------------------------- | ---------------------------- | ---- | --------------- | ---------------- |
| `site_settings_id`         | `UUID`                     | no   | `—`          | site_settings.id |
| `legal_name`               | `TEXT`                     | no   | `—`          | —               |
| `country_of_incorporation` | `TEXT`                     | no   | `—`          | —               |
| `geographic_address`       | `TEXT`                     | no   | `—`          | —               |
| `contact_email`            | `CITEXT`                   | no   | `—`          | —               |
| `phone`                    | `TEXT`                     | yes  | `—`          | —               |
| `home_registry`            | `TEXT`                     | yes  | `—`          | —               |
| `registration_number`      | `TEXT`                     | yes  | `—`          | —               |
| `head_office_location`     | `TEXT`                     | yes  | `—`          | —               |
| `legal_form`               | `TEXT`                     | yes  | `—`          | —               |
| `limited_liability_status` | `TEXT`                     | yes  | `—`          | —               |
| `insolvency_information`   | `TEXT`                     | yes  | `—`          | —               |
| `vat_number`               | `TEXT`                     | yes  | `—`          | —               |
| `working_hours`            | `JSONB`                    | no   | `'[]'::jsonb` | —               |
| `footer_links`             | `JSONB`                    | no   | `'[]'::jsonb` | —               |
| `seo_defaults`             | `JSONB`                    | no   | `'{}'::jsonb` | —               |
| `id`                       | `UUID`                     | no   | `app uuid7()` | —               |
| `version_number`           | `INTEGER`                  | no   | `—`          | —               |
| `created_at`               | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —               |
| `created_by_user_id`       | `UUID`                     | yes  | `—`          | users.id         |

- CHECK `ck_site_setting_versions_json_shapes`: `jsonb_typeof(working_hours) = 'array' AND jsonb_typeof(footer_links) = 'array' AND jsonb_typeof(seo_defaults) = 'object'`.
- CHECK `ck_site_setting_versions_number_positive`: `version_number > 0`.
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- UNIQUE `uq_site_setting_versions_identity_id` (site_settings_id, id).
- UNIQUE `uq_site_setting_versions_number` (site_settings_id, version_number).
- FK `auto-named` (site_settings_id) → (site_settings.id), ON DELETE RESTRICT.
- PRIMARY KEY (id).

#### `site_settings`

| Column                   | Type                         | NULL | Default         | References                                                                     |
| ------------------------ | ---------------------------- | ---- | --------------- | ------------------------------------------------------------------------------ |
| `settings_key`         | `VARCHAR(20)`              | no   | `site`        | —                                                                             |
| `id`                   | `UUID`                     | no   | `app uuid7()` | site_setting_versions.site_settings_id, site_setting_versions.site_settings_id |
| `draft_version_id`     | `UUID`                     | yes  | `—`          | site_setting_versions.id                                                       |
| `published_version_id` | `UUID`                     | yes  | `—`          | site_setting_versions.id                                                       |
| `draft_state`          | `VARCHAR(20)`              | no   | `draft`       | —                                                                             |
| `created_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                                             |
| `updated_at`           | `TIMESTAMP WITH TIME ZONE` | no   | `now()`       | —                                                                             |
| `created_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                                       |
| `updated_by_user_id`   | `UUID`                     | yes  | `—`          | users.id                                                                       |
| `deleted_at`           | `TIMESTAMP WITH TIME ZONE` | yes  | `—`          | —                                                                             |

- FK `fk_site_settings_draft_version_identity` (id, draft_version_id) → (site_setting_versions.site_settings_id, site_setting_versions.id), ON DELETE RESTRICT.
- FK `auto-named` (created_by_user_id) → (users.id), ON DELETE RESTRICT.
- PRIMARY KEY (id).
- CHECK `ck_site_settings_singleton`: `settings_key = 'site'`.
- FK `fk_site_settings_published_version_identity` (id, published_version_id) → (site_setting_versions.site_settings_id, site_setting_versions.id), ON DELETE RESTRICT.
- FK `auto-named` (updated_by_user_id) → (users.id), ON DELETE RESTRICT.
- CHECK `ck_site_settings_draft_state`: `draft_state IN ('draft', 'in_review')`.
- UNIQUE `uq_site_settings_singleton` (settings_key).
- INDEX `ix_site_settings_draft_version_id` (site_settings.draft_version_id).
- INDEX `ix_site_settings_published_version_id` (site_settings.published_version_id).

#### `users`

| Column              | Type                         | NULL | Default   | References    |
| ------------------- | ---------------------------- | ---- | --------- | ------------- |
| `id`              | `UUID`                     | no   | `—`    | auth.users.id |
| `name`            | `TEXT`                     | no   | `—`    | —            |
| `email`           | `CITEXT`                   | no   | `—`    | —            |
| `role`            | `VARCHAR(20)`              | no   | `—`    | —            |
| `disabled_at`     | `TIMESTAMP WITH TIME ZONE` | yes  | `—`    | —            |
| `last_sign_in_at` | `TIMESTAMP WITH TIME ZONE` | yes  | `—`    | —            |
| `mfa_enrolled_at` | `TIMESTAMP WITH TIME ZONE` | yes  | `—`    | —            |
| `last_seen_at`    | `TIMESTAMP WITH TIME ZONE` | yes  | `—`    | —            |
| `created_at`      | `TIMESTAMP WITH TIME ZONE` | no   | `now()` | —            |
| `updated_at`      | `TIMESTAMP WITH TIME ZONE` | no   | `now()` | —            |

- FK `fk_users_auth_user` (id) → (auth.users.id), ON DELETE RESTRICT.
- CHECK `ck_users_role`: `role IN ('Admin', 'Editor')`.
- UNIQUE `None` (email).
- PRIMARY KEY (id).
- INDEX `ix_users_active_role` (users.role); WHERE `disabled_at IS NULL`.

The id is the Supabase `auth.users.id`; it is not generated by the application. Supabase owns the password, email confirmation, TOTP factor and session rows. This table owns only application authorisation, the display profile and activity timestamps. `mfa_enrolled_at` records the first authenticated `aal2` request so the UI can show enrolment; the authoritative factor list stays in Supabase. `last_seen_at` drives the hard 12-hour idle boundary. `ON DELETE RESTRICT` means deleting a Supabase user fails while the profile or any content actor reference exists; staff are disabled, never deleted.

## Lifecycle rules

### Editorial identities and versions

The nine editorial entities are `page_sections`, `services`, `service_categories`, `projects`, `proof_items`, `faqs`, `legal_pages`, `products` and the singleton `site_settings`. Each has an identity table and a `*_versions` table. The identity owns `draft_version_id`, `published_version_id`, audit timestamps and `deleted_at`; ordered identities also own `draft_sort_order` and `published_sort_order`.

- **Create/edit:** in one transaction, lock the identity `FOR UPDATE`, insert a new immutable version with the next `version_number`, and move the draft pointer. The old published pointer is unchanged. `draft_state` is `draft` or `in_review`. Version numbers are unique per identity; a concurrent retry handles the uniqueness conflict.
- **Publish:** the service authorises an Admin, validates the complete payload with Pydantic, performs the relevant workflow checks, and swaps `published_version_id`. Public order is copied or assigned to `published_sort_order` in the same transaction. The version itself is not mutated. Legal/product approval of an existing draft first inserts a new version cloned from that draft with the approval fields populated, points the draft at that new version, and then publishes it; approval never edits an immutable draft.
- **Unpublish:** clear the published pointer and insert a new draft version cloned from the formerly live version. Point `draft_version_id` at that clone and set `draft_state = 'draft'`. This preserves the live version in history.
- **Rollback:** republish an older version of the same identity. Project/proof rollback requires an approval that is active at rollback time; legal and product gates apply again through the same trigger.
- **Delete:** Admin actions set `deleted_at` on content identities and media. An Editor may also set `deleted_at` on (a) a content identity they created while `draft_state = 'draft'` and it is not currently published (`published_version_id IS NULL`, including after an Admin unpublish clears the pointer and creates a new draft clone; there is no separate ever-published history check), and (b) a media row whose `uploader_user_id` matches the caller while unreferenced; the service enforces the ownership and state rules, while fixed/currently published/in-review, category-reference and media-reference guards remain. The public contract excludes soft-deleted rows. Versions are retained and cannot be updated or deleted. Users are disabled, never deleted. Enquiries are the exception: Admin deletion is a hard delete.
- **Last changed:** the service sets `updated_by_user_id` and `updated_at` on every identity mutation and `created_by_user_id` on each version. Nullable actor columns permit migrations and system jobs, not anonymous Admin edits.

The two composite foreign keys per identity enforce that a draft or published pointer identifies a version belonging to that same identity. Version and project-media rows have mutation-blocking triggers. A collection-level **Publish order** operation locks the affected identities and updates their published sort values in one transaction; it is deliberately not an independent content version.

### Fixed structure and slugs

The ten page-section identities and four legal-page identities are fixed by seed data. The service rejects adding, removing, reordering or soft-deleting landing sections, and rejects adding/removing legal keys in Phase 1. `position` is the landing-section order; it is not Admin-editable. Header and footer read site settings. Service, category, project and product slugs, and legal slugs, are immutable in Phase 1; the service never includes them in edit commands. Partial unique indexes apply to live slugs. Redirects are deferred.

### Approval records

An approval has exactly one of `project_version_id` and `proof_item_version_id`. `approved_by` records the client representative who gave permission. Evidence must reference non-deleted private media, and that media cannot later become public or be soft-deleted while referenced. The approval trigger locks the evidence media row `FOR UPDATE`, serialising this check with media visibility/deletion updates so concurrent transactions cannot bypass it. Partial unique indexes permit only one unrevoked approval per version; the service revokes an expired or superseded record before inserting its replacement.

For publishing and public reads, active means:

```sql
revoked_at IS NULL
AND approved_on <= (now() AT TIME ZONE 'Europe/London')::date
AND (expires_on IS NULL OR expires_on >= (now() AT TIME ZONE 'Europe/London')::date)
```

Publishing a project or proof item is blocked by a trigger without that approval. Expiry does not rewrite history or the published pointer: the public query immediately hides the item. Legal versions may be drafted without approval, but publication requires `approver_id` and `approved_at`, with approver different from author. The admin approve action clones the current draft, preserves the original author, records the approving Admin and timestamp on the clone, and points the draft at the clone. Approval is bound to that immutable version: a later draft, an unpublish clone or a rollback target without its own approval cannot be published. Phase 1 legal approval has no expiry or revocation column; the approver pair on the version is the active approval. Product approval clones preserve the source draft author in `product_versions.author_id` while `approved_by_user_id` and `created_by_user_id` record the approving Admin; a new draft or unpublish clone records the acting Admin as author. Product publication requires `approved_for_uk`, `approved_by_user_id` and `approved_at`. Legacy approved product versions from before revision `334652d7d6c9` have `author_id` `NULL` because their creator is the approver; reads report no draft author rather than misattributing it. The service checks that legal/product approvers are enabled Admins; the database checks the values, not staff authorisation.

### Media storage, visibility and references

`media` is the only object-storage record. Upload completion HEADs the stored object and rejects a missing object, or a stored size/MIME type that differs from the declared values; a mismatched object is removed and no row is written. `checksum`, `width` and `height` remain client assertions in Phase 1 because the Storage API does not expose them; the bucket `file_size_limit` and `allowed_mime_types` are the operator backstop.

A visibility change keeps `bucket` and `visibility` consistent. The row is locked `FOR UPDATE` and the new values are flushed (all constraints and the approval-evidence trigger run) before Storage is touched. The object key never changes.

- **Private to public:** copy the object to the public bucket, commit the row, then delete the private copy. If the commit did not land (the row is still private), the new public copy is deleted; a commit with an unknown outcome is resolved from the committed row, and an orphan public copy from a crash is deleted by the repair script. The public copy exists for the duration of the commit, which is the authorised declassification.
- **Public to private:** copy to the private bucket, delete the public copy, then commit the row. If the public delete fails, the private copy is removed and the request returns `503`. If the commit fails and the row is positively still public, the private copy is copied back to the public bucket and removed. If the commit outcome is unknown, the object is left private and restored to public only after the row is confirmed public — a failed move never leaves a public object readable behind a private row. A crash after the public delete leaves the row public with the object only in the private bucket; a retry or the repair script restores the public copy.

Retries are idempotent: an existing destination copy is accepted as already copied (object keys are unique per media row), a missing source with a present destination is the crash state after the public copy was hidden, and the multi-object delete endpoint treats an absent key as a successful no-op (a 404 bucket or route is still an error).

The operational repair is `uv run python -m scripts.reconcile_media_storage [--media-id <uuid>]`. It treats the row as authoritative: it removes an object from the wrong bucket (including a leaked public copy of private media), restores an object that exists only in the wrong bucket, and reports `missing` with exit code 1 when neither bucket has it. It never writes the database and prints media ids and outcomes only. Run it after a `503` on a visibility change, a process crash or a Storage incident; a missing object must first be restored from the storage backup.

Every editorial reference to media takes a `FOR SHARE` row lock in the `guard_media_reference` `BEFORE INSERT` trigger and rejects a soft-deleted row: `project_media.media_id`, `proof_item_versions.media_id`, `service_versions.icon_media_id`, `product_versions.cover_media_id`, `page_section_versions.payload->>'media_id'` and `site_setting_versions.seo_defaults->>'default_social_image_media_id'`. Media soft deletion selects the row `FOR UPDATE`, checks Editor uploader ownership (another or null uploader returns `403 forbidden`; Admin may delete any live row) and then checks references, so a deletion and a concurrent version insert serialise: an insert that waits sees the committed `deleted_at` and fails; a deletion that waits sees the committed reference. Approval evidence keeps its separate `guard_approval_evidence` and `guard_evidence_media` triggers. The service reference check remains for a friendly `409 media_in_use`; the trigger is the final guard.

### Categories

Service versions require `service_category_id`; project versions may omit it. These foreign keys reference the **category identity**, not a category version, so editing category copy does not force every referring item to be re-versioned. Membership itself remains versioned with the service/project. A trigger blocks category unpublication while a published service/project points at it, and blocks soft or hard deletion while any service/project version points at it.

### Authentication

Supabase Auth is the identity provider (ADR 0007). It owns `auth.users`, password hashing (bcrypt), email confirmation, TOTP factors and sessions. The Next.js BFF performs sign-in, TOTP verification, password reset and HttpOnly cookie handling; the browser never receives a Supabase key or a browser client. FastAPI is a Bearer-only consumer.

FastAPI verifies the Supabase access token against JWKS: ES256, issuer `https://<ref>.supabase.co/auth/v1`, audience `authenticated`, and expiry. It then loads `public.users` by `sub`, rejects a missing or disabled profile, and requires `aal2` for every admin operation. Roles live only in `public.users.role`; `user_metadata` is never trusted.

The profile is created with the Supabase user id on first-Admin bootstrap or invite acceptance. Acceptance calls the Supabase Admin API `POST /admin/users` with `email_confirm: true`, inserts the profile with the invite's name and role, and marks the invite accepted in one application workflow. Public sign-ups are disabled in Supabase. An Admin may change `public.users.name` through `PATCH /api/v1/admin/users/{id}`; the shared display-name rule trims it, requires 1–200 characters and rejects ASCII control characters, and the change writes a metadata-only `user.name_change` audit row without the old or new name. `POST /auth/session` treats the verified JWT email as authoritative and updates `public.users.email` when it differs; `name` and role are never copied from `user_metadata`. If another profile owns the email, the unique constraint returns `409 email_conflict` and the profile is unchanged.

Sessions: the Supabase session settings are recorded in `docs/deployment.md`. Because Supabase evaluates inactivity at refresh, and the timebox is effective at refresh plus up to one JWT lifetime, FastAPI also enforces a hard boundary: an authenticated request whose `users.last_seen_at` is absent or older than 12 hours returns `401 session_idle`. Authenticated requests update `last_seen_at`; `/auth/session` initialises it on first sign-in. Disabling a profile sets `disabled_at`, bans the Supabase user and calls `public.revoke_user_sessions(uuid)`, which deletes that user's `auth.sessions` rows as the migration role and returns the count; there is no admin sign-out-all endpoint, so this function-backed session revocation is the mechanism.

Invites are app-managed. The token is opaque, only its SHA-256 hex hash is stored, and the database enforces expiry within seven days of creation. The invite email goes through `email_outbox` and Resend, not Supabase. Resending reuses an unexpired invite with a rotated token and its original expiry; an expired invite is revoked and replaced.

Failed sign-ins are not visible to Supabase's audit action list, so the BFF calls `POST /auth/audit` with `X-BFF-Secret` and a SHA-256 email hash. Successful sign-in is recorded when the BFF calls `POST /auth/session` with the Bearer token. `record_audit` stores that structured `email_hash` when it is exactly a 64-character lowercase hex digest, so failed sign-in rows keep their correlation value. Other hashes and sensitive values are filtered before insert, so audit rows never contain raw email addresses, other hashes, tokens or passwords; the admin read still hides `email_hash`. TOTP enrolment is recorded by `mfa_enrolled_at` and an `auth.mfa_enrolled` audit entry when the first `aal2` request arrives. Recovery codes are not promised in Phase 1; an Admin can reset factors through the Supabase Admin API, which removes every TOTP factor and clears `mfa_enrolled_at` so the next `aal2` request records a fresh enrolment.

Last-Admin protection remains application logic plus the database trigger. A service transaction checks for another enabled Admin before disable/demote to return a friendly error; the `users_guard` trigger is the final race-resistant guard. All profile deletes are rejected, and the `auth.users` foreign key blocks deleting the identity underneath.

### Enquiries, retention and outbox

An enquiry is committed before any email is attempted. The form service must not accept personal data until the privacy notice is published, and snapshots the currently published privacy version; later enquiries use newer versions without rewriting old snapshots. The implementation service must use this order: validate anti-spam controls, insert the enquiry, commit, then enqueue the internal and visitor messages. A transactional outbox insert in the same commit is also safe; sending is always after commit. The internal notification contains no full enquiry message. `service_label` and `consent_notice_version_label` are immutable snapshots even if a service is later removed. A trigger requires the consent version to belong to the `privacy` legal page. Enquiries deliberately have no IP address or user agent.

`first_replied_at` is set manually by an Admin. Status is `New`, `In progress` or `Closed`. Hard-deleting an enquiry cascades to its notes and linked outbox rows. The retention job hard-deletes enquiries older than 24 months and audit rows older than 12 months; the audit delete runs only after setting the transaction-local `leafclutch.audit_retention = 'on'`, so ordinary updates and deletes remain blocked. The same pass deletes delivered `staff_invite` and `staff_password_reset` outbox rows after a 24-hour grace period and permanently failed staff rows after seven days, the invite expiry window, removing the raw invite and recovery links. Recent delivered rows and failed rows stay available for investigation and resend; pending rows stay for the worker. The email worker delivers the outbox. Every pass is idempotent and accepts a clock for tests.

Audit entries must record actions and metadata only. The service must never put enquiry message contents, note bodies, password hashes, TOTP secrets, raw or hashed bearer tokens, raw emails, passwords, secret keys or recovery codes in `summary`, `changes`, application logs or notification emails. `record_audit` enforces the sensitive-key and value filter before inserting; the only exception is a structured `email_hash` that is exactly a 64-character lowercase SHA-256 digest, kept for failed sign-in correlation. The admin read applies the filter again and hides `email_hash`. Ids, roles, dates, counts and status metadata remain intact. Hashed token columns are credential material too and receive the same no-log rule.

## Public read rules

No anon/authenticated policies or public database views are exposed. The FastAPI server uses the least-privilege `leafclutch_api` runtime role and explicit queries. `app/features/public_site/published.py` is the canonical published-read seam and approval-aware query contract, covered by the expiry tests.

For every other editorial entity, use this shape with the relevant table and version identity column:

```sql
SELECT i.id, i.published_sort_order, v.*
FROM services AS i
JOIN service_versions AS v
  ON v.id = i.published_version_id AND v.service_id = i.id
WHERE i.deleted_at IS NULL
ORDER BY i.published_sort_order, i.id;
```

- Page sections join `page_section_versions` on `page_section_id`, order by `position`, and validate the selected payload against the collection declaration's stored payload identity. Public Media fields come from the same collection declaration.
- Services join their category identity and published category version for category copy. Projects optionally make the same join. Project media joins by the published `project_version_id`, then to non-deleted public media, ordered by role and `sort_order`. Enquiry submission uses the published-read seam for the approved privacy notice version and published Service label.
- FAQs, products and categories use the generic pattern above. Products additionally have the database publication gate, so a published product version is UK-approved.
- Proof items and projects use the approval-aware queries in `published.py` (`published_proof_items_query()` and `published_projects_query()`). Both exclude deleted identities and revoked, not-yet-approved or expired Approval records using Europe/London dates. `kind` selects the fixed figure, testimonial or logo frontend slot; there is no placement field. Proof item payload identity and Media column facts come from the collection declaration.
- Legal pages and site settings use their published pointers and exclude deleted identities. The single published `site_settings` row is the only source for repeated company/contact details in the footer, contact section, privacy notice and terms. The service validates working hours, footer links and SEO defaults before pointer publication. The site settings Media field comes from the collection declaration.
- Public media requires `visibility = 'public'` and `deleted_at IS NULL`. Evidence and all other private media are available only through the authorised, short-lived signed URL endpoint.

The query contract, rather than Postgres views, keeps time-sensitive predicates visible in application code and avoids accidentally granting a public table/API surface. Tests execute the actual project/proof SQL.

`app/features/public_site/` applies these rules to the three public reads. `/public/site` joins the published `site_settings` singleton and the published, approved legal pages; it returns `404` when settings are unpublished. `/public/landing` joins published section, category, service, project, proof-item and FAQ pointers in published order, and omits categories with no published service. `/public/legal/{key}` selects the published legal version only when the approver pair is present. Public media joins require `visibility = 'public'` and `deleted_at IS NULL`; proof evidence is never selected. Every successful response carries a body-derived ETag and the public cache header; a matching `If-None-Match` returns `304`.

## Seed plan

Migration `7231f6607c71` inserts identity rows only, with stable application-generated UUIDv7 values and null draft/published pointers:

1. `hero`, `proof_figures`, `services`, `not_sure`, `featured_work`, `how_we_work`, `about`, `testimonials`, `faqs`, `contact`, at positions 1–10.
2. `privacy`, `cookies`, `terms`, `accessibility`, with the same fixed key and slug.
3. The `site` settings singleton.

There are no seed versions or public copy, service categories, services, projects, proof items, products, clients, figures, prices or certifications. Staff and copy enter through future authorised workflows.

## Enforcement boundary

| Invariant                          | Database                                                                                                                                            | Service layer still required                                                                                                                                     |
| ---------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Pointer belongs to same identity   | Composite FKs                                                                                                                                       | Transactional pointer updates                                                                                                                                    |
| Immutable versions                 | Mutation triggers on every version table and project media                                                                                          | Insert new versions; never attempt updates                                                                                                                       |
| Project/proof publication approval | Publish trigger; exclusive arc; one unrevoked approval unique indexes                                                                               | Validate written permission and ownership of evidence                                                                                                            |
| Expired approval hidden            | Dates constrained; canonical SQL tested                                                                                                             | Use canonical public query; schedule no denormalised rewrite                                                                                                     |
| Private evidence                   | Insert/update and media guards                                                                                                                      | Service uses the private bucket and signed URL; bucket policy and size/MIME caps are operator setup                                                              |
| Media references                   | `guard_media_reference` `FOR SHARE` lock and deleted-row rejection on every reference insert; media soft delete locks `FOR UPDATE`            | Friendly `409 media_in_use` and a live-media picker                                                                                                            |
| Storage object placement           | No database invariant: the row is authoritative                                                                                                     | Copy/commit/delete sequence with compensation; bucket caps; run `scripts/reconcile_media_storage.py` after an interrupted move                                 |
| Legal approval                     | Author/approver pairing, different-person check and publish trigger                                                                                 | Approver must be an enabled Admin                                                                                                                                |
| Product UK gate                    | Coherent approval columns and publish trigger                                                                                                       | Approver must be an enabled Admin; D-3 product policy remains open                                                                                               |
| Last Admin / user lifetime         | Trigger blocks last-Admin disable/demote and every user delete                                                                                      | Pre-check in transaction for useful errors                                                                                                                       |
| Session revocation                 | `public.revoke_user_sessions(uuid)` `SECURITY DEFINER` with pinned `search_path`; `EXECUTE` only for `leafclutch_api`, no `auth` grants | Disable flow calls the function; role script fails closed on missing execute or any `auth` table privilege                                                     |
| Category dependencies              | Unpublish, soft-delete and hard-delete triggers plus FKs                                                                                            | Surface conflicts and order operations correctly                                                                                                                 |
| Ordering                           | Non-negative draft/published sort columns and indexes                                                                                               | Admin reorder and collection Publish order transaction                                                                                                           |
| Fixed sections/legal keys          | Key checks, uniqueness and seed                                                                                                                     | Reject add/remove/reorder/delete commands for either role                                                                                                        |
| Settings singleton                 | `settings_key = 'site'` check and unique constraint                                                                                               | Use the singleton for all repeated legal details                                                                                                                 |
| JSONB                              | Object/array checks and discriminator match triggers                                                                                                | Full Pydantic discriminated-union validation before save/publish                                                                                                 |
| Audit                              | Append-only trigger with narrowly scoped 12-month retention exception                                                                               | Write-time and read-time prohibited-content filter, actor capture and 12-month retention job implemented                                                         |
| Enquiry notes/outbox cleanup       | `ON DELETE CASCADE`                                                                                                                               | Admin/UK GDPR deletion and 24-month retention job implemented; delivered staff invite/recovery rows purged after 24 hours and failed staff rows after seven days |
| Session caps/invites               | Seven-day invite expiry check; profile FK to auth.users                                                                                             | Twelve-hour idle check on `last_seen_at`, Supabase session settings, token generation and MFA                                                                  |
| Media accessibility                | Public-image alt-text check                                                                                                                         | Service enforces MIME/size limits and completion metadata; actual pixel-dimension validation remains open                                                        |
| Anonymous database access          | RLS enabled, deny-by-default, no anon/authenticated policies                                                                                        | Server-only privileged credential; application role checks                                                                                                       |

## Supabase and RLS setup

Use a Supabase project in London (`eu-west-2`) with Storage in the same region. Keep the Supabase Data API disabled for these tables and do not expose the secret key to a browser. Run Alembic with the Supabase `postgres`/migration role through `MIGRATION_DATABASE_URL`; the running API, email worker and retention job use the dedicated `leafclutch_api` login role through `DATABASE_URL`. The migration conditionally creates local `anon` and `authenticated` NOLOGIN roles only when absent, enables RLS on all 27 application tables and creates no policies for them.

There are seven revisions: `0e53351bd321` (schema and guards), `7231f6607c71` (structural seeds), `9b7d2e4a6c1f` (Supabase Auth profiles), `5f1c8a2d7b64` (media-reference guard), `b4e7c2a9d1f5` (session revocation function), `f849fbbed994` (follow-up admin list indexes) and `334652d7d6c9` (product version author), currently at head. Supabase owns the `auth` schema. Revision `9b7d2e4a6c1f` drops `users.password_hash`, `users.totp_secret` and `users.totp_enabled_at`; adds `users.mfa_enrolled_at` and `users.last_seen_at`; adds `invites.name`; drops `sessions`, `password_reset_tokens`, `recovery_codes` and `login_attempts`; and adds `users.id → auth.users.id` with `ON DELETE RESTRICT`. It never creates or alters `auth.users`. Alembic autogenerate skips every object in the `auth` schema. Local Docker Postgres receives a documented `auth.users` stub from `docker/init/01-supabase-auth-stub.sql` (or `scripts/bootstrap_local_auth_stub.sh` on an existing volume); this stub is never applied to Supabase. The migration fails closed if a `public.users` row has no matching `auth.users` row, so existing custom-auth identities must be recreated in Supabase before upgrading. Revision `334652d7d6c9` adds the nullable `product_versions.author_id` user FK and backfills unapproved rows from `created_by_user_id`, leaving existing approved rows `NULL`.

FastAPI needs DML for profile, content and enquiry writes, sequence use, and `EXECUTE` on `public.revoke_user_sessions(uuid)` when disabling a user. It has no `auth` schema or table grants and does not read `auth.users` or any other `auth` table; the function owns the `auth.sessions` delete as the migration role. The foreign-key check from `public.users` to `auth.users` runs in the database's internal RI triggers and needs no `SELECT` grant on `auth.users`.

The runtime role is created and rotated by `scripts/create_runtime_role.sql` as the migration role after `alembic upgrade head`. It is a login role with `BYPASSRLS`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE` and `NOREPLICATION`. Its privileges are:

| Scope                                                                | Privileges                                                                                                                                                                                                                |
| -------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Database                                                             | `CONNECT` through PostgreSQL's `PUBLIC` grant; no `CREATE`                                                                                                                                                          |
| `public` schema                                                    | `USAGE` only; no `CREATE`; no `USAGE` on `auth`                                                                                                                                                                   |
| `public` tables                                                    | `SELECT`, `INSERT`, `UPDATE`, `DELETE` on all current and future tables; no `TRUNCATE`, `REFERENCES` or `TRIGGER`                                                                                           |
| `public` sequences                                                 | `USAGE`, `SELECT` on all current and future sequences                                                                                                                                                                 |
| `public.revoke_user_sessions(uuid)`                                | `EXECUTE` only; the function is `SECURITY DEFINER`, owned by the migration role, with `SET search_path = public, pg_temp`; `EXECUTE` is revoked from `PUBLIC`, `anon`, `authenticated` and `service_role` |
| Every `auth` table, including `auth.users` and `auth.sessions` | No privileges                                                                                                                                                                                                             |

Future `public` tables and sequences receive grants through `ALTER DEFAULT PRIVILEGES` executed by the migration role; rerun the script if the migration role changes. The role cannot run persistent DDL, has no superuser, cannot read session tokens or staff identities, and cannot delete `auth.sessions` directly. `TEMPORARY` remains available through PostgreSQL's `PUBLIC` grant on the database; temporary tables are session-local and cannot alter the application schemas.

**Hosted Supabase and session revocation:** the `auth` schema is owned by `supabase_admin`, and the `postgres` role has `USAGE` without grant option, so `GRANT USAGE ON SCHEMA auth` is a no-op on a hosted project. Revision `b4e7c2a9d1f5` resolves this with `public.revoke_user_sessions(target_user uuid) RETURNS integer`: a `SECURITY DEFINER` function owned by the migration role, with `search_path` pinned to `public, pg_temp`, that deletes the target user's `auth.sessions` rows and returns the count. The revision revokes `EXECUTE` from `PUBLIC` and, where they exist, `anon`, `authenticated` and `service_role`. `scripts/create_runtime_role.sql` grants `EXECUTE` only to `leafclutch_api` and fails closed when the grant is missing, `PUBLIC` can execute the function, the function is not `SECURITY DEFINER` with the pinned path, or the role holds `SELECT`/`INSERT`/`UPDATE`/`DELETE` on any `auth` table. `app/features/users/service.py` calls the function during a disable. Production must still create the role and run the script in staging and production, then verify both with `docs/deployment.md` §10.2.1. If a role created by the older script holds `auth` grants, remove them as `supabase_admin` or recreate the role before rerunning the script; the new script does not touch `auth`.

The application role bypasses RLS because RLS is the anonymous-access backstop, not the Admin/Editor authorisation model. Store the runtime role's direct or pooled asyncpg URL in `DATABASE_URL`; store the admin/owner URL in `MIGRATION_DATABASE_URL` and use the direct connection for migrations if the pooler does not support DDL. Do not use `anon` or `authenticated` for FastAPI. The media slice now issues public URLs and short-lived signed URLs; the bucket policies, `file_size_limit` and `allowed_mime_types` remain operator setup.

## Engineering choices

- **UUIDv7 without an extension:** `app/db/ids.py` implements RFC 9562 using 48-bit Unix milliseconds, random bits and the RFC variant. Migration seed IDs are fixed valid UUIDv7 values generated by the same implementation. Tests check version/variant.
- **Checks rather than native Postgres enums:** status/kind/role strings with explicit checks keep future migrations small and match Pydantic literals. Only `citext`, `jsonb`, `uuid`, `timestamptz`, `date`, arrays and `inet` are used where appropriate.
- **Version-scoped project media:** `project_media` points to a project version, so a rollback restores exactly the old cover/screenshots. Its rows are immutable with their version.
- **Typed common proof fields:** `kind` is fixed on the identity and a trigger rejects changing it after insert; optional `media_id` is on each version, and kind-specific content is validated JSONB. No placement column exists.
- **Minimal products:** only slug/order identity and name, summary, description, cover and UK approval fields are present pending D-3. No product is seeded.
- **Explicit query contract:** no public views are created. This avoids another security surface and makes expiry rules directly testable.
- **UTC storage, UK civil dates:** `timestamptz` values use `now()` and UTC application datetimes. Approval date comparisons are deliberately evaluated in `Europe/London`.
- **Immutable history, mutable process state:** identities, profiles, approvals and outbox rows change; version rows do not. Revoking an approval does not rewrite content history.

## Validation

The suite has 559 tests against the real local PostgreSQL database, covering database invariants and schema guards (including the 27-table count, RLS, pointer ownership, immutable versions, approval gates, retention, seed keys and follow-up indexes), payload/configuration/health/readiness checks, OpenAPI and collection/workflow contracts, auth/session/JWT/invites, staff lifecycle including display-name editing, public content reads, public enquiries and outbox workers, admin content/collections/projects/proof/products/media (including B1/B4 own-deletion rules and P5 keyset pagination), dashboard and admin read tests, media-reference and storage checks, observability, request logging and the development seed including the local Docker workflow. The auth and admin tests use a locally generated ES256 keypair and force the local Docker database; they mock the Admin API, Turnstile, Resend and Sentry and never call Supabase, Cloudflare, Resend or Sentry. `uv run alembic check` compares metadata with the migrated database while skipping Supabase's `auth` schema. `uv run openapi-spec-validator docs/openapi.yaml` validates the contract.

## Deferred

The auth foundation, admin staff lifecycle, public content reads, the enquiry slice, the media upload/visibility/signed-URL slice, the Admin audit read, the 12-month audit and link-retention pass and Sentry error tracking are implemented: Supabase ES256/JWKS Bearer verification, `POST /auth/session`, `GET /auth/me`, `POST /auth/audit`, invite lookup/acceptance, the admin user, invite, password-reset and MFA-reset endpoints with an injectable Admin API client, the public site, landing and legal reads with cache validators, the public enquiry submission with honeypot/Turnstile/in-process rate limiting and a transactional outbox, the Resend worker, the Admin enquiry list/detail/notes/export/delete endpoints, the retention worker and the presigned media endpoints. The Admin UI, frontend and scheduled publishing are later work. No redirects, media variants, blog, careers, team, applications or AI schema is introduced.
