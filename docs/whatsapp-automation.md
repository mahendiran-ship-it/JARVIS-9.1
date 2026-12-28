# WhatsApp automation

The WhatsApp integration is deliberately consent-gated. Text messaging never presses Send; personal desktop voice calling uses only explicitly confirmed UI automation and reports unverified call states honestly.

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

Personal WhatsApp Desktop does not expose a supported public API for initiating calls or streaming call audio. Calling is implemented for **Windows personal WhatsApp Desktop** through UI automation, not a Meta-supported API. It may break when WhatsApp changes its interface.

When a call is confirmed:

1. JARVIS launches or focuses WhatsApp Desktop.
2. It searches for the unique saved contact.
3. It locates and activates the voice-call control.
4. It reads visible WhatsApp UI indicators for ringing, connected, declined, and call-ended states where possible.
5. Once a connected state is detected, it generates the approved AI-disclosed speech and routes the audio to a virtual output device.

AI speech reaches the recipient only when Windows routes the virtual output into WhatsApp's microphone input. JARVIS does not intercept a real microphone or steal WhatsApp sessions.

No WhatsApp Business API usage or associated API charges are incurred by this prototype. Edge TTS uses an existing optional provider and its network service; review Microsoft's current service terms. Personal WhatsApp UI automation can be affected by account limits and WhatsApp updates.

Do not use the preview as a substitute for confirming consent with the intended recipient. Do not include confidential or sensitive information in speech text unless you accept sending it to the configured speech provider.

## Dashboard access

All WhatsApp dashboard endpoints require the existing JARVIS bearer-token authentication. Keep dashboard pairing details private and avoid exposing the dashboard to untrusted networks. Contact names and numbers are returned only to authenticated dashboard sessions.
