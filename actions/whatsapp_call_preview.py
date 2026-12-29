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
        preview = controller.prepare_call(recipient, message)
    except (AmbiguousContactError, ContactNotFoundError, ValueError) as exc:
        return str(exc)

    from core import confirm as confirm_gate
    request_id = preview["request_id"]
    if confirm_gate.pending_title():
        controller.cancel_call(request_id)
        return "Another confirmation is already waiting. The WhatsApp call was not initiated."

    detail = (
        f"Recipient: {preview['recipient']} ({preview['phone']})\n"
        "Action: WhatsApp voice call\n"
        f"AI Voice: {preview['voice']}\n"
        f"Exact speech: {preview['spoken_text']}\n"
        "Delivery: Personal WhatsApp Desktop UI automation only."
    )
    response = confirm_gate.request(
        key=f"whatsapp.call.{request_id}",
        title="Confirm WhatsApp voice call",
        detail=detail,
        run=lambda: (
            "Call result: "
            + str(controller.confirm_call(request_id))
        ),
    )
    if not response.startswith("[CONFIRMATION_PENDING]"):
        controller.cancel_call(request_id)
    return response


TOOL = {
    "name": "whatsapp_call_preview",
    "description": (
        "Prepares and, only after an on-screen human confirmation, initiates a personal "
        "WhatsApp Desktop voice call for a saved contact. The recipient must be either "
        "an exact saved contact name or the exact full international phone number saved "
        "for that contact. It requires the exact AI-disclosed speech text and reports UI "
        "automation limitations honestly."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "recipient": {
                "type": "STRING",
                "description": (
                    "Exact saved contact name, or exact full international phone number "
                    "belonging to a saved contact. Unsaved numbers are not allowed."
                ),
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
