"""Consent-gated WhatsApp message preparation and audit."""

from __future__ import annotations

from .contact_manager import ContactManager
from .permission_manager import PendingActionError, PendingActionStore
from .whatsapp_adapter import WhatsAppDesktopAdapter


MAX_MESSAGE_LENGTH = 4096


class MessageEngine:
    def __init__(
        self,
        contacts: ContactManager,
        pending: PendingActionStore,
        adapter: WhatsAppDesktopAdapter,
    ):
        self.contacts = contacts
        self.pending = pending
        self.adapter = adapter

    def prepare(self, recipient: str, message: str) -> dict:
        message = str(message or "").strip()
        if not message:
            raise ValueError("Message content cannot be empty.")
        if len(message) > MAX_MESSAGE_LENGTH:
            raise ValueError(f"Message content cannot exceed {MAX_MESSAGE_LENGTH} characters.")
        contact = self.contacts.resolve(recipient)
        action = self.pending.create(
            kind="message",
            contact_id=contact.contact_id,
            contact_name=contact.name,
            phone_e164=contact.phone_e164,
            message=message,
        )
        self.contacts.record_communication(
            contact.contact_id, "message", "waiting_for_confirmation"
        )
        return {
            "request_id": action.request_id,
            "recipient": contact.name,
            "phone": contact.phone_e164,
            "action": "WhatsApp message",
            "message": message,
            "status": "waiting_for_confirmation",
            "delivery_mode": "click_to_chat_manual_send",
            "expires_in_seconds": round(action.expires_at - action.created_at),
        }

    def confirm(self, request_id: str) -> dict:
        action = self.pending.consume(request_id, kind="message")
        contact = self.contacts.get_contact(action.contact_id)
        if contact is None:
            self.contacts.record_communication(
                action.contact_id, "message", "failed", "Saved contact was removed."
            )
            raise PendingActionError("The saved recipient no longer exists.")
        try:
            result = self.adapter.prepare_message(contact, action.message)
        except Exception as exc:
            self.contacts.record_communication(
                contact.contact_id, "message", "failed", str(exc)
            )
            raise
        self.contacts.record_communication(
            contact.contact_id, "message", result.status
        )
        return {
            "status": result.status,
            "recipient": contact.name,
            "detail": result.detail,
            "url": result.url,
            "sent": False,
        }

    def cancel(self, request_id: str) -> dict:
        action = self.pending.cancel(request_id, kind="message")
        self.contacts.record_communication(
            action.contact_id, "message", "cancelled"
        )
        return {"status": "cancelled", "recipient": action.contact_name}
