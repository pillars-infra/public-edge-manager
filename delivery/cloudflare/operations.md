# Signed branded discovery

Deploy worker.mjs as the main ES module with entry.mjs, routing.mjs and
control.mjs. Bind STATE to the same script's SQLite Durable Object class
BindingState. Create the class only on the first migration. Set each field of
the installation file as a structured JSON binding (plain text for ingress).
Use a unique operator key per managed hostname/prefix. Unmanaged routes are
static. Only the public key belongs in the Worker.

On macOS compile operator.swift once to
`~/Library/Application Support/Pillars/PublicEdge/operator`. Run the binary
with `init host/prefix` to provision a Keychain key or print its public half.
Bind operators as a JSON object keyed by host/prefix, with publicKey (base64)
and generation (a unique policy version). Use a fresh generation on any
policy change to start from the new baseline. Never reuse an old generation.
The optional choices object maps each host/prefix to approved alias names
and their complete replacement bindings. Each must resolve within the
deployment's authorized origins, ingress and proxy tables.

Run `python3 client.py host/prefix GET` to retrieve the effective revision,
configuration and resolved routes. For POST (plan) and PUT (apply), supply
the same `--revision` and `--data` JSON containing path and target or an
approved via alias. DELETE takes the current revision and only path or via.
A conflict requires a fresh read and review. Verify a new request's
X-PublicEdge-Revision and response against its expected destination.
A successful write does not prove that an external upstream is reachable.

The exact control suffix is `/.well-known/publicedge/control`. The client
signs the UTF-8 lines publicedge-v1, method, full HTTPS URL, Unix timestamp,
revision and lowercase hexadecimal SHA-256 of the exact body, joined by LF
without a trailing newline. Submit the Ed25519 signature in standard base64.
Use GET with revision * for initial discovery. The acceptance window is
60 seconds. Each committed mutation consumes its expected revision.

For private hops, bind HOP_<id> to the registered Worker service at each
caller. The service URL is the logical request authority. Each private
handler validates it, sends only allowlisted discovery requests and returns
the ordered hop receipt. Configure the handler with its proxyId and the
approved complete route as a binding. Bind HOP_front at the public entry
and HOP_exit at front for the relay choice in pilrs.json. Keep proxy
services private. The hop header is diagnostic evidence within that trusted
chain, not an authentication mechanism.
