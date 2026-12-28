"""Safe voice-command response for unsupported personal WhatsApp calls."""

from __future__ import annotations

from modules.whatsapp.contact_manager import (
    AmbiguousContactError,
    ContactNotFoundError,
)


def whatsapp_call_preview(parameters: dict, player=None) -> str:
    controller = getattr(player, "whatsapp_controller", None) if player else None
    if controller is None:
        return "WhatsApp calling preview is unavailable because the controller is not initialized."

    params = parameters or {}
    recipient = str(params.get("recipient") or "").strip()
    message = str(params.get("message") or "").strip()
    if not recipient:
        return "Please specify a saved WhatsApp contact."
    if not message:
        return "Please specify the exact information to include in the call preview."

    try:
        contact = controller.contacts.resolve(recipient)
    except (AmbiguousContactError, ContactNotFoundError) as exc:
        return str(exc)

    calling = controller.status()["calling"]
    return (
        f"No WhatsApp call was initiated to {contact.name}. "
        f"{calling['details']} The dashboard can prepare an AI-disclosed speech preview."
    )


TOOL = {
    "name": "whatsapp_call_preview",
    "description": (
        "Checks and prepares a safe WhatsApp voice-call preview for a saved contact. "
        "Never claims to place a call. Personal WhatsApp Desktop calling is unsupported "
        "unless an eligible official calling adapter is configured."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "recipient": {
                "type": "STRING",
                "description": "Exact saved contact name; do not guess a contact or phone number.",
            },
            "message": {
                "type": "STRING",
                "description": "Exact information to include in the AI speech preview.",
            },
        },
        "required": ["recipient", "message"],
    },
    "handler": whatsapp_call_preview,
}
