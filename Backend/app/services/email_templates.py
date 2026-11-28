"""Template rendering for enquiry emails.

Both the visitor confirmation and the internal alert are rendered here from
plain templates. The internal alert deliberately carries no message body: the
full enquiry stays in the admin panel. Neither template offers marketing
consent or an unsubscribe link.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

from app.models import Enquiry

VISITOR_SUBJECT = "We received your enquiry"
INTERNAL_SUBJECT_PREFIX = "New enquiry"


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    text: str
    html: str


def _service(enquiry: Enquiry) -> str:
    return enquiry.service_label or "Not sure"


def _html_paragraphs(lines: list[str]) -> str:
    return "\n".join(f"<p>{escape(line)}</p>" for line in lines)


def render_visitor_confirmation(enquiry: Enquiry) -> RenderedEmail:
    service = _service(enquiry)
    reference = str(enquiry.id)
    text = (
        f"Hello {enquiry.name},\n\n"
        "Thank you for contacting Leafclutch. We have received your enquiry "
        "and will reply within two working days.\n\n"
        f"Service: {service}\n"
        f"Reference: {reference}\n\n"
        "If you need to add anything, reply to this email.\n\n"
        "Leafclutch\n"
    )
    html = (
        f"<p>Hello {escape(enquiry.name)},</p>"
        "<p>Thank you for contacting Leafclutch. We have received your enquiry "
        "and will reply within two working days.</p>"
        f"<p>Service: {escape(service)}<br>Reference: {escape(reference)}</p>"
        "<p>If you need to add anything, reply to this email.</p>"
        "<p>Leafclutch</p>"
    )
    return RenderedEmail(subject=VISITOR_SUBJECT, text=text, html=html)


def render_internal_alert(enquiry: Enquiry, *, admin_url: str) -> RenderedEmail:
    service = _service(enquiry)
    subject = f"{INTERNAL_SUBJECT_PREFIX}: {enquiry.name} ({service})"
    lines = [
        "A new enquiry was received.",
        "",
        f"Name: {enquiry.name}",
        f"Company: {enquiry.company or 'Not provided'}",
        f"Email: {enquiry.email}",
        f"Service: {service}",
        f"Source page: {enquiry.source_page}",
        f"Consent notice: {enquiry.consent_notice_version_label}",
        f"Reference: {enquiry.id}",
        "",
        "The full message is in the admin panel:",
        admin_url,
    ]
    html_lines = [
        "A new enquiry was received.",
        f"Name: {enquiry.name}",
        f"Company: {enquiry.company or 'Not provided'}",
        f"Email: {enquiry.email}",
        f"Service: {service}",
        f"Source page: {enquiry.source_page}",
        f"Consent notice: {enquiry.consent_notice_version_label}",
        f"Reference: {enquiry.id}",
        "The full message is in the admin panel.",
        admin_url,
    ]
    return RenderedEmail(
        subject=subject,
        text="\n".join(lines) + "\n",
        html=_html_paragraphs(html_lines),
    )
