# Discovery route contract

Use `validate(config)` before installing a complete revision. Remove a binding
and its overrides in the same change. `resolve(config, host, pathname, ingressId)`
returns null for a miss, throws on invalid configuration and otherwise returns
the selected transport target. Supply the ingress ID from the trusted runtime
when enforcing an ingress assignment. The provider records DNS ownership.
Actual DNS, certificate and provider state require separate verification.

Each bindings key combines an exact lowercase hostname and one or more
slash-separated prefix segments. Nested binding prefixes conflict. String
values use the default ingress, provider and egress. An object supplies
`service`, `provider`, `ingress`, `egress`, `tlsIdentity` matching the host,
and optionally `mode` (proxy by default or redirect). A service in `origins`
selects either one default HTTPS origin or a map from egress ID to HTTPS origin.

A proxied binding can specify up to four ordered `hops` and one `routeId`.
Each corresponding `trustedProxies` entry must supply a canonical HTTPS
`origin` and a `routes` map binding this ID to the next proxy ID, or the
exact selected origin for the final hop. Each proxy must independently
provision and enforce the same mapping. Only the first proxy URL is fetched.
The request path is `/v1/forward/<routeId>/<discovery-path>`. Never accept a
request-supplied upstream or follow a downstream redirect. A successful plan
does not establish that a remote proxy actually applied its mapping.

Only root, health and OpenAPI reads resolve. A scoped override may also map
`/probe` to health or OpenAPI. Removing the override removes the probe path.

## Registered proxy receiver

Use the dedicated handler in `proxy.mjs` with a trusted `proxyId` and the
same validated configuration at each receiving proxy. Each hop must have
a matching HTTPS origin and an active binding. Deleting the binding revokes
the route even if the proxy registration still exists. Keep the route ID
unique per path. Deploy revisions consistently at all hops.

The receiver accepts only GET and HEAD on discovery routes. It sends a
fresh request with a step counter to the next proxy and omits the counter
at the origin. The counter bounds recursion and checks ordering. It does
not authenticate callers. Use this handler only for public discovery.
