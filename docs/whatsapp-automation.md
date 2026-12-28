# WhatsApp automation

The WhatsApp integration is deliberately fail-closed. It does not automate WhatsApp Web/Desktop controls, press Send, or claim that a message was delivered.

## Messaging

1. Open **WhatsApp** in the authenticated JARVIS dashboard.
2. Add a contact manually with an international phone number, including `+` and the country code.
3. Enter the exact contact name and message, review the preview, and choose **Confirm & Open Chat**.
4. JARVIS opens an official `wa.me` click-to-chat link with the approved text prefilled. Review it in WhatsApp and press **Send** yourself.

The voice `send_message` action follows the same approval flow using the JARVIS confirmation banner. It requires a unique saved-contact match; JARVIS does not guess a number. A successful link opening is recorded as `prepared`, not sent or delivered.

Contact phone numbers are stored locally in `memory/whatsapp.db`. The activity history stores contact name, action type, status, timestamp, and any error, but not message text. The SQLite database is not encrypted; protect the local account and device.

Click-to-chat does not use the WhatsApp Business Cloud API, and JARVIS makes no message API call. WhatsApp account policies, network/data charges, and any service-specific conditions still apply.

## AI speech preview and calls

The dashboard can synthesize a non-sending speech preview with the existing optional Edge TTS provider. Preview generation requires network access and sends the displayed speech text to that provider for synthesis. The preview begins with an explicit statement that JARVIS is an AI assistant. Audio is not played automatically.

Calling is preview-only in this release. Personal WhatsApp Desktop does not expose a supported public API for initiating calls or streaming call audio. The official WhatsApp Business Calling API has separate eligibility, user permission, webhook, and WebRTC/SIP signaling requirements; no such calling adapter is configured here. The call confirmation endpoint therefore fails closed and reports that no call was initiated.

No WhatsApp Business API usage or associated API charges are incurred by this prototype. Edge TTS uses an existing optional provider and its network service; review Microsoft's current service terms. A future Business Calling integration may require eligible account onboarding and may have Meta/provider charges that vary by account and region.

Do not use the preview as a substitute for confirming consent with the intended recipient. Do not include confidential or sensitive information in speech text unless you accept sending it to the configured speech provider.

## Dashboard access

All WhatsApp dashboard endpoints require the existing JARVIS bearer-token authentication. Keep dashboard pairing details private and avoid exposing the dashboard to untrusted networks. Contact names and numbers are returned only to authenticated dashboard sessions.
