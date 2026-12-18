# Security boundary

Trusted local development only. No public bind mode, reverse proxy support,
authentication, global request quotas, durable storage or tenant security guarantee.
Any local process may connect. Host/Origin checks on HTTP and WebSocket
requests are a browser boundary, not identity. No credentials in user input.
Do not run untrusted Python plugins. Chat streams as plain text, then renders
sanitized Markdown without raw HTML or embedded images. Links remain untrusted.
Tools run with server privileges. Limit registrations to trusted functions,
authorize arguments on the server and display every consequential parameter.
Client-bound approval does not authenticate a person. See [AI limits](docs/ai.md).
Use synthetic prompts and data. A canceled stream need not stop remote billing.

See [transport limits](docs/PROTOCOL.md) for per-socket and upload protections.
Uploads are intended for small tabular CSV, JSON and optional XLSX files.
See [format limits](docs/API_SPEC.md#data). A per-page cookie binds uploads
to that client. A separate HttpOnly browser cookie selects the in-memory
session. Cookies are not isolated by port. Keep other local services trusted.
Do not store secrets in a session or expose a public server. Workbook checks
are format and resource bounds, not malware scanning. Use trusted sources.

API tables use named, server-configured read-only endpoints. Any local user
who can reach Builder can refresh any configured name and select response
fields. Configure only sources intended for that audience. Workspace child
processes inherit the environment. See [API tables](docs/builder.md#api-table).

Report problems privately to the repository owner, without tokens or private
transcripts. Public release requires review of socket ownership, replay,
resource limits, error handling, dependencies and security contact.
