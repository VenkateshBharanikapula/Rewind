# Privacy

Local only: no network access, no cloud, no registration, no telemetry. Never collected: file contents, browsing
history, keystrokes, screenshots, clipboard, personal documents, network traffic. Secret-looking environment variables
are stored as `<redacted>`. Logs are JSON lines with rotating files and a redaction filter. Reports are written only
when you ask and contain only what you see on screen. A future AI explainer (not implemented) would receive only
sanitized structured findings and could not execute anything.
