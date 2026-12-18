// Generated from Backend/docs/content-collections.json.
// Run `pnpm api:generate` after updating backend collection declarations; do not edit.
export const COLLECTION_MODEL = {
  "collection_order": [
    "page-sections",
    "services",
    "service-categories",
    "projects",
    "proof-items",
    "faqs",
    "legal-pages",
    "products",
    "site-settings"
  ],
  "collections": [
    {
      "collection": "page-sections",
      "label": "Page sections",
      "description": "The ten landing-page sections, edited by fixed key and published in a fixed order.",
      "fixed": true,
      "ordered": false,
      "approval": null,
      "categoryField": null,
      "identityKind": false,
      "identityLabel": "Section key",
      "fixedReason": "Fixed records are seeded. Create is refused with 422 validation_error; delete and reorder with 409 invalid_state.",
      "createRefusal": "Page sections cannot be created; the ten section keys are seeded.",
      "deleteRefusal": "Page sections cannot be deleted; the API returns 409 invalid_state.",
      "orderRefusal": "Page sections use a fixed position. Reorder is refused with 409 invalid_state."
    },
    {
      "collection": "services",
      "label": "Services",
      "description": "Service entries grouped by category. A service can only publish while its category is published.",
      "fixed": false,
      "ordered": true,
      "approval": null,
      "categoryField": "category_id",
      "identityKind": false,
      "identityLabel": "Slug",
      "fixedReason": null,
      "createRefusal": null,
      "deleteRefusal": null,
      "orderRefusal": null
    },
    {
      "collection": "service-categories",
      "label": "Service categories",
      "description": "Categories that group services. A category in use cannot be unpublished or deleted.",
      "fixed": false,
      "ordered": true,
      "approval": null,
      "categoryField": null,
      "identityKind": false,
      "identityLabel": "Slug",
      "fixedReason": null,
      "createRefusal": null,
      "deleteRefusal": null,
      "orderRefusal": null
    },
    {
      "collection": "projects",
      "label": "Projects",
      "description": "Featured work. Publishing or rolling back needs an active client approval for the chosen version.",
      "fixed": false,
      "ordered": true,
      "approval": "client",
      "categoryField": "service_category_id",
      "identityKind": false,
      "identityLabel": "Slug",
      "fixedReason": null,
      "createRefusal": null,
      "deleteRefusal": null,
      "orderRefusal": null
    },
    {
      "collection": "proof-items",
      "label": "Proof items",
      "description": "Figures, testimonials and logos. Publishing needs an active client approval for the chosen version.",
      "fixed": false,
      "ordered": true,
      "approval": "client",
      "categoryField": null,
      "identityKind": true,
      "identityLabel": "Kind",
      "fixedReason": null,
      "createRefusal": null,
      "deleteRefusal": null,
      "orderRefusal": null
    },
    {
      "collection": "faqs",
      "label": "FAQs",
      "description": "Frequently asked questions, published in the order set below.",
      "fixed": false,
      "ordered": true,
      "approval": null,
      "categoryField": null,
      "identityKind": false,
      "identityLabel": "Question",
      "fixedReason": null,
      "createRefusal": null,
      "deleteRefusal": null,
      "orderRefusal": null
    },
    {
      "collection": "legal-pages",
      "label": "Legal pages",
      "description": "Privacy, cookies, terms and accessibility. Each version needs approval by a different Admin.",
      "fixed": true,
      "ordered": false,
      "approval": "legal",
      "categoryField": null,
      "identityKind": false,
      "identityLabel": "Legal key",
      "fixedReason": "Fixed records are seeded. Create is refused with 422 validation_error; delete and reorder with 409 invalid_state.",
      "createRefusal": "Legal pages cannot be created; the four legal keys are seeded.",
      "deleteRefusal": "Legal pages cannot be deleted; the API returns 409 invalid_state.",
      "orderRefusal": "Legal pages are not an ordered collection. Reorder is refused with 409 invalid_state."
    },
    {
      "collection": "products",
      "label": "Products",
      "description": "Placeholder-only under the closed D-3 decision. Publishing needs UK approval on the chosen version; there is no public product route yet.",
      "fixed": false,
      "ordered": true,
      "approval": "product",
      "categoryField": null,
      "identityKind": false,
      "identityLabel": "Slug",
      "fixedReason": null,
      "createRefusal": null,
      "deleteRefusal": null,
      "orderRefusal": null
    },
    {
      "collection": "site-settings",
      "label": "Site settings",
      "description": "The single site-settings record: company details, working hours, footer links and SEO defaults.",
      "fixed": true,
      "ordered": false,
      "approval": null,
      "categoryField": null,
      "identityKind": false,
      "identityLabel": "Settings key",
      "fixedReason": "Fixed records are seeded. Create is refused with 422 validation_error; delete and reorder with 409 invalid_state.",
      "createRefusal": "Site settings is a singleton; it cannot be created again.",
      "deleteRefusal": "Site settings cannot be deleted; the API returns 409 invalid_state.",
      "orderRefusal": "Site settings is a singleton and is not ordered. Reorder is refused with 409 invalid_state."
    }
  ],
  "proof_kinds": [
    "figure",
    "testimonial",
    "logo"
  ],
  "legal_keys": [
    "privacy",
    "cookies",
    "terms",
    "accessibility"
  ],
  "page_section_keys": [
    "hero",
    "proof_figures",
    "services",
    "not_sure",
    "featured_work",
    "how_we_work",
    "about",
    "testimonials",
    "faqs",
    "contact"
  ],
  "page_section_labels": {
    "hero": "Hero",
    "proof_figures": "Proof figures",
    "services": "Services",
    "not_sure": "Not sure",
    "featured_work": "Featured work",
    "how_we_work": "How we work",
    "about": "About",
    "testimonials": "Testimonials",
    "faqs": "FAQs",
    "contact": "Contact"
  },
  "proof_kind_labels": {
    "figure": "Figure",
    "testimonial": "Testimonial",
    "logo": "Logo"
  },
  "review_labels": {
    "page-sections": "Page section",
    "services": "Service",
    "service-categories": "Service",
    "projects": "Project",
    "proof-items": "Proof item",
    "faqs": "FAQ",
    "legal-pages": "Legal page"
  },
  "approval_record_collections": {
    "Project approval": "projects",
    "Proof approval": "proof-items"
  },
  "dashboard_groups": [
    {
      "id": "sections",
      "label": "Page sections",
      "primaryCollection": "page-sections",
      "collections": [
        "page-sections"
      ]
    },
    {
      "id": "services",
      "label": "Services",
      "primaryCollection": "services",
      "collections": [
        "services",
        "service-categories"
      ]
    },
    {
      "id": "projects",
      "label": "Projects",
      "primaryCollection": "projects",
      "collections": [
        "projects"
      ]
    },
    {
      "id": "proof-items",
      "label": "Proof items",
      "primaryCollection": "proof-items",
      "collections": [
        "proof-items"
      ]
    },
    {
      "id": "faqs",
      "label": "FAQs",
      "primaryCollection": "faqs",
      "collections": [
        "faqs"
      ]
    },
    {
      "id": "legal-pages",
      "label": "Legal pages",
      "primaryCollection": "legal-pages",
      "collections": [
        "legal-pages"
      ]
    }
  ],
  "review_metadata": {
    "page-sections": {
      "title_kind": "page_section",
      "title_column": null,
      "fallback_column": null
    },
    "services": {
      "title_kind": "version",
      "title_column": "title",
      "fallback_column": "slug"
    },
    "service-categories": {
      "title_kind": "version",
      "title_column": "name",
      "fallback_column": "slug"
    },
    "projects": {
      "title_kind": "version",
      "title_column": "title",
      "fallback_column": "slug"
    },
    "proof-items": {
      "title_kind": "proof_kind",
      "title_column": null,
      "fallback_column": null
    },
    "faqs": {
      "title_kind": "version",
      "title_column": "question",
      "fallback_column": null
    },
    "legal-pages": {
      "title_kind": "version",
      "title_column": "title",
      "fallback_column": "page_key"
    },
    "products": null,
    "site-settings": null
  },
  "templates": {
    "services": {
      "collection": "services",
      "category_id": "",
      "title": "",
      "short_description": ""
    },
    "service-categories": {
      "collection": "service-categories",
      "name": ""
    },
    "projects": {
      "collection": "projects",
      "title": "",
      "client_need": "",
      "work_done": "",
      "technologies": [],
      "service_category_id": null,
      "media": []
    },
    "proof-items": {
      "figure": {
        "collection": "proof-items",
        "media_id": null,
        "payload": {
          "kind": "figure",
          "value": "",
          "label": ""
        }
      },
      "testimonial": {
        "collection": "proof-items",
        "media_id": null,
        "payload": {
          "kind": "testimonial",
          "quote": "",
          "attribution_name": ""
        }
      },
      "logo": {
        "collection": "proof-items",
        "media_id": null,
        "payload": {
          "kind": "logo",
          "organisation_name": ""
        }
      }
    },
    "faqs": {
      "collection": "faqs",
      "question": "",
      "answer": ""
    },
    "products": {
      "collection": "products",
      "name": "",
      "summary": ""
    }
  },
  "starters": {
    "page-sections": {
      "hero": {
        "section_key": "hero",
        "headline": "",
        "introduction": null,
        "primary_action": {
          "label": "Enquire",
          "href": "/#contact"
        },
        "secondary_action": {
          "label": "See work",
          "href": "/#work"
        },
        "media_id": null
      },
      "proof_figures": {
        "section_key": "proof_figures",
        "heading": null
      },
      "services": {
        "section_key": "services",
        "heading": null,
        "introduction": null
      },
      "not_sure": {
        "section_key": "not_sure",
        "heading": "",
        "body": "",
        "action": null
      },
      "featured_work": {
        "section_key": "featured_work",
        "heading": null,
        "introduction": null
      },
      "how_we_work": {
        "section_key": "how_we_work",
        "heading": null,
        "introduction": null,
        "stages": [],
        "code_ownership_note": null,
        "security_note": null,
        "uk_hours_note": null
      },
      "about": {
        "section_key": "about",
        "heading": null,
        "body": "",
        "media_id": null
      },
      "testimonials": {
        "section_key": "testimonials",
        "heading": null,
        "introduction": null
      },
      "faqs": {
        "section_key": "faqs",
        "heading": null,
        "introduction": null
      },
      "contact": {
        "section_key": "contact",
        "heading": null,
        "introduction": null,
        "response_time_text": null,
        "what_happens_next": null,
        "calendar_link": null
      }
    },
    "legal-pages": {
      "collection": "legal-pages",
      "title": "",
      "body": ""
    },
    "site-settings": {
      "collection": "site-settings",
      "legal_name": "",
      "country_of_incorporation": "",
      "geographic_address": "",
      "contact_email": "",
      "phone": null,
      "home_registry": null,
      "registration_number": null,
      "head_office_location": null,
      "legal_form": null,
      "limited_liability_status": null,
      "insolvency_information": null,
      "vat_number": null,
      "working_hours": [],
      "footer_links": [],
      "seo_defaults": {
        "meta_title": null,
        "meta_description": null,
        "default_social_image_media_id": null
      }
    }
  }
} as const;
