# Transport decision / proposed Neskit v1

**No custom wire protocol ships in the pilot.** HTTP serves documents/assets.
NiceGUI's Socket.IO client owns the handshake, listener IDs, message history,
heartbeat and reconnect. Its frames do not conform to the following proposed
contract. Pin runtime versions together. A lost session requires reload.

The local adapter checks Host and matching WebSocket Origin. Incoming WS
messages are limited to 65,536 bytes and a per-connection token bucket
(160 initial tokens, 80/s). HTTP POST requires Content-Length ≤600,000
and no Transfer-Encoding. Uploads also require a matching Origin and
a one-hour HttpOnly SameSite=Strict cookie scoped to that client's upload
path. Reload to renew the cookie; a reload also resets the page.
These checks do not authorize an end user or limit total concurrent clients.
HTTP responses disallow framing and embedded objects, restrict the document
base to the same origin, disable MIME sniffing and referrer transmission, and
declare a same-origin resource policy. Session pages use private, no-store
caching. The CSP does not restrict scripts required by the UI runtime.

## Proposed protocol, not implemented

If a separate renderer is justified: one JSON object per WS text frame,
UTF-8 ≤64 KiB before parsing. `v=1`, UUID `id`, monotone `seq` per direction
per connection starting at 1. Session identity comes from authenticated
connection, never payload. Reject unregistered component/listener pairs and
invalid typed payloads before dispatch. Duplicate IDs ignored within a session;
on gap discard deltas, re-handshake and request authoritative mount snapshot.
Do not replay user actions. Report unknown events as errors. Close with code
1002 for incompatible versions or 1009 for oversized messages. Server sends heartbeat every 20 s; reconnect
with capped backoff after two missed replies. No eval, HTML or script payload.

Client: session.init, user.event, task.cancel, heartbeat. Server:
session.ready, component.mount/update/remove, state.update, stream.start/delta/end,
task.progress, error, heartbeat. Stream IDs live from start through end;
new snapshot invalidates stale IDs. [Envelope only](envelope.schema.json);
per-component payloads and deduplication storage remain design work.
