# Public Edge Manager

**English** · [简体中文](README.zh-CN.md)

For per-cluster automatic Service capability publication, see
[local ingress publication](docs/local-ingress-publication.md).


**[Website](https://pbedge.org)** · [Docs](https://pbedge.org/wiki/) · [Wiki](https://github.com/pillars-infra/public-edge-manager/wiki) · [Discussions](https://github.com/pillars-infra/public-edge-manager/discussions) · [Releases](https://github.com/pillars-infra/public-edge-manager/releases)

[![CI](https://github.com/pillars-infra/public-edge-manager/actions/workflows/ci.yml/badge.svg)](https://github.com/pillars-infra/public-edge-manager/actions/workflows/ci.yml)
[![Security governance](https://github.com/pillars-infra/public-edge-manager/actions/workflows/security.yml/badge.svg)](https://github.com/pillars-infra/public-edge-manager/actions/workflows/security.yml)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/pillars-infra/public-edge-manager/badge)](https://securityscorecards.dev/viewer/?uri=github.com/pillars-infra/public-edge-manager)
[![License](https://img.shields.io/github/license/pillars-infra/public-edge-manager)](LICENSE)

Public Edge Manager is an open-source Kubernetes controller and authoritative
DNS service for choosing which public ingress edge should serve a request.

Kubernetes can expose workloads, but it does not decide which regional edge is
currently reachable, has capacity, and is healthy from the application's point
of view. Public Edge Manager turns live Kubernetes, Gateway, network-path and
application-probe evidence into deterministic DNS answers and auditable
`PublicEdge` status.

It is application- and DNS-provider-agnostic. It does **not** configure routers,
NAT, BGP, certificates or application routes; those remain owned by their
existing controllers and operators.

## What it provides

- Discovers public-edge candidates from Kubernetes facts instead of a private
  inventory embedded in the product.
- Excludes stale, unreachable or unready candidates before publication.
- Selects healthy edges by client locality, declared capacity and priority.
- Serves delegated authoritative DNS over UDP and TCP.
- Preserves a last-known-good edge through short probe failures and applies
  controlled failover timing.
- Publishes signed container images, an OCI Helm chart and a signed release
  manifest containing immutable artifact digests.

## Quick start

Public Edge Manager is intended for operators who already have Kubernetes
Nodes, a programmed Gateway and public DNS delegation. Start with the example
values, replace every documentation address and domain, and install the chart:

```sh
cp examples/values-example.yaml values-production.yaml
# Edit values-production.yaml for your delegated zone, nameservers and services.

helm install public-edge-manager \
  oci://ghcr.io/pillars-infra/charts/public-edge-manager \
  --version 0.8.23 \
  --namespace public-edge-system --create-namespace \
  --values values-production.yaml
```

The chart defaults to `enabled: false`; installation does not publish an edge
until the required service directory, nameserver fallback and readiness
evidence are configured.

Inspect the derived state from the least-privilege CLI pod:

```sh
kubectl -n public-edge-system exec deploy/public-edge-manager-cli -- \
  edgectl status
```

Register a service, then inspect the result:

```sh
kubectl -n public-edge-system exec deploy/public-edge-manager-cli -- \
  edgectl service-register app.example.com \
  --service app --class web --probe-path /healthz \
  --accepted-statuses 200,401

kubectl -n public-edge-system exec deploy/public-edge-manager-cli -- \
  edgectl status
```

See the [CLI guide](docs/CLI.md) for every command and a safe operator
walkthrough.

## Components it works with

Public Edge Manager uses Kubernetes and Gateway API as its runtime sources of
truth and serves authoritative DNS itself. Optional integrations provide
network evidence, external measurements, or DNS-provider publication:

- **ExternalDNS + PowerDNS**: Public Edge Manager selects the target and updates
  a dedicated Ingress annotation; ExternalDNS performs the RFC 2136 write to
  PowerDNS. Public Edge Manager never stores the PowerDNS credential.
- **Globalping**: supplies bounded external DNS, HTTP, and edge-quality
  observations; it is observe-only by default.
- **NetworkPathAssessment producer**: supplies provider-neutral path evidence.
- **Cloudflare**: optional parent-delegation reconciliation.
- **RouterOS or another independent authority**: optional secondary authority
  qualified through public UDP and TCP probes.

These integrations are not all required. Read the
[dependency and responsibility map](docs/DEPENDENCIES.md) before choosing a
deployment shape.

Explicit `routingPolicy.regions` order takes precedence over measurement scores.
A healthy fallback returns to a recovered preferred entry only after the
configured candidate ready and hold windows. Score changes alone keep a healthy
selection stable when there is no stronger explicit policy preference.

## Scenario simulation

The [multi-node simulation study](research/MULTI_NODE_SIMULATION.md) executes the
production scoring function across a deterministic network/resource nine-grid.
It publishes candidate-level CSV data, five text-only SVG figures, an English
article and a [complete Chinese translation](research/MULTI_NODE_SIMULATION.zh-CN.md).

![PublicEdge nine-grid availability and fail-closed results](research/charts/nine-grid-availability.svg)

Reproduce every table and chart without contacting a cluster:

```sh
python -m pip install --require-hashes -r requirements-research.lock
PYTHONPATH=src python research/generate.py
git diff --exit-code -- research
```

The shorter [scenario matrix](docs/SCENARIO-MATRIX.md) remains the operator
overview. The study is a deterministic policy-model analysis, not an Internet
performance benchmark or a representation of production traffic.

## Documentation

Detailed documentation lives in the
[project Wiki](https://github.com/pillars-infra/public-edge-manager/wiki):

- [Architecture and decision model](https://github.com/pillars-infra/public-edge-manager/wiki/Architecture-and-decision-model)
- [Installation and configuration](https://github.com/pillars-infra/public-edge-manager/wiki/Installation-and-configuration)
- [Operations and security](https://github.com/pillars-infra/public-edge-manager/wiki/Operations-and-security)
- [Releases and artifact verification](https://github.com/pillars-infra/public-edge-manager/wiki/Releases-and-artifact-verification)

Wiki pages are reviewed in [`wiki/`](wiki/) and mirrored to the Wiki and to
[pbedge.org/wiki](https://pbedge.org/wiki/) on merge.

The machine-readable list of everything this repository publishes is
[`artifacts.json`](artifacts.json). See
[GitHub Releases](https://github.com/pillars-infra/public-edge-manager/releases)
for signed release manifests and immutable package identities.

## Project links

- [Supply chain and multi-node simulation project](https://github.com/orgs/pillars-infra/projects/1)
- [Helm and container packages](https://github.com/orgs/pillars-infra/packages)
- [Issues](https://github.com/pillars-infra/public-edge-manager/issues)
- [Contributing](CONTRIBUTING.md)
- [Security policy and private reporting](SECURITY.md)
- [Apache-2.0 license](LICENSE)

### Explicit AmongCluster public-ingress references (opt-in)

Existing federated declarations remain compatible. To consume a reviewed
`ServiceAdvertisement.publicIngress` dynamically, set both exact references in
`PublicEdge.spec.discovery`, alongside `source: AmongCluster`, `endpointId`
(the stable ID selected from `publicIngress.endpoints`), `clusterRef`
(the publisher), `serviceRef` (the exact SPIFFE service identity), and `protocol`:

```yaml
advertisementRef: {namespace: peering, name: canary, uid: ad-object-uid}
importedServiceRef: {namespace: peering, name: canary-import, uid: import-object-uid}
```

Grant read-only access only to reviewed namespaces through
`federation.readableNamespaces: [peering]`. No cross-namespace list or write access
is added. The consumer validates object UIDs, publisher/identity/protocol,
publication TTL, revocation, targeted peer and the import's observed revision.
It never turns an AmongCluster QUIC gateway endpoint into an HTTPS endpoint.

One real Service identity/publisher can export several site endpoints without
creating fake per-site Services. Endpoint list reordering does not change selection;
removing the selected ID rejects it. A valid typed selected endpoint updates candidate address, TLS SNI, port and probe
path. Only the matching service hostname is exposed. Changed endpoints clear
old health; an in-flight response for an earlier endpoint revision cannot qualify
the replacement. Revocation, expiry, missing references and stale import state
reject eligibility without the normal transport-failure DNS grace period.
The same holds when a bound candidate is removed. A control-plane outage cannot
extend the cached advertisement's explicit expiry.

Explicitly bound candidates must pass fresh Service AF NPA evidence, even when
compatibility mode is Optional, Shadow or Disabled. Add an explicit
`discovery.assessmentRef` with `{name, uid, sourceNode, targetId, paddingBytes}`,
or `assessmentRefs` keyed by authority source-node name. Only the current
`NODE_NAME` reference is consumed; a single reference must name that same node.
The subject must match the advertised Service identity and the full scope must
match endpoint, port, TLS SNI, path and expected size array (including >=2048-byte
padding). Both host/pod transfer completeness and latency-budget evidence must be
fresh and successful. Node readiness alone never substitutes for that evidence.
No missing-source fallback or cross-node borrowing is allowed. An optional
`expectedConfigurationDigest` on each assessment reference strictly binds the
producer-owned `scope.targetConfigurationDigest`; the consumer records the full
scope and does not duplicate the producer's digest algorithm.

Controlled acceptance uses an isolated hostname: keep endpoint A healthy while
advertising B, prove B is independently probed, then revoke or expire the source
while HTTP stays healthy and verify authoritative DNS removes it. Record source
and import revisions, NPA provenance, endpoint revision and DNS answer/TTL. This
contract does not claim that legacy declarations already follow advertisement
changes; migrate their references through a reviewed GitOps change.

For a newly bound service, set `requireFederatedContract: true` in its service
definition before publishing any DNS record. This rejects legacy/unbound
candidates and disables literal global fallbacks even before the first reference
refresh, so bootstrap cannot masquerade as verified federation. The default
remains false for existing services; migrate production definitions explicitly.

## Independent API and artifacts

[Released native API, CLI and Helm charts](https://github.com/pillars-infra/public-edge-manager/releases/tag/api-v0.1.0-candidate.1) · [OpenAPI JSON](https://github.com/pillars-infra/public-edge-manager/releases/download/api-v0.1.0-candidate.1/openapi.json)

![Artifact/schema/source checks](https://github.com/pillars-infra/public-edge-manager/actions/workflows/component-health.yml/badge.svg)

This workflow badge covers scoped artifact integrity, document and source behavior
checks; it is not a deployed API availability badge. See
[delivery/status/README.md](delivery/status/README.md) and the run's JSON for exact
source, dates and coverage. Customer live API configuration is optional and absent
configuration remains unknown; Artifact Hub/OCI availability is a separate check.
Scalar documentation is embedded at the running API's /docs, not a claimed hosted
public playground. Network integration consumes these immutable owner artifacts.

### Independent UDP transit for Among

PublicEdge can expose customer-selected edge nodes without enabling DNS or
terminating Among's end-to-end QUIC identity. Render or install with
`examples/udp-transit.yaml`, replacing the example nodes, upstream and permitted
source CIDRs. Configure Among's peer endpoint candidates with those edge
addresses and the transit listen port. Each client flow retains its own upstream
UDP socket; idle flows expire after 60 seconds. Among owns authentication,
authorization and reconnection. PublicEdge owns only the L4 transit workload.
The upstream must be reachable without an established Among session.

### Live TLS management entry

With discovery enabled, configure the management hostname in
`redirector.sniRoutes` as its static baseline. Under
`redirector.runtimeSni[hostname]`, bind installation-specific aliases to
upstreams with a host and port. Both upstreams must terminate TLS for the
same hostname and serve the same runtime UID. Keep a separate recovery
hostname exclusively in the static map.

Use the existing `route.set` plan with service `sni:<lowercase-hostname>`
and one path object containing only `via` set to an approved alias. After
applying the reviewed plan, allow for ConfigMap projection and the one-second
refresh. Verify a fresh TLS connection on every ingress node with a distinct
backend receipt. Existing sessions keep their upstream. A saved
`runtime.restore` plan restores the previous selection when applied, or
`route.delete` removes the override and restores the static baseline.

An unknown alias or malformed selection retains the last valid map in
memory. On cold start the fallback is the static baseline. A persisted plan
alone does not establish that a redirector accepted the selection.

### Verify a management route change

Before changing the route that serves the API, save a private `runtime-export`
and test an independent recovery endpoint for the same target UID. Keep the
reviewed plan file. After applying it, use the changed public endpoint:

```sh
edgectl-http --profile "$PUBLIC_PROFILE" verify-entry "$OPERATION_ID" --plan-file "$PLAN"
```

This reads the operation and status over HTTPS and compares the active runtime
with the reviewed plan. It does not establish which proxy served a cached or
unchanged route. Check the customer backend separately with a unique request
and correlate its receipt with network observations. If the entry fails,
use the recovery profile to review a fresh `runtime-restore` plan for the backup,
check for concurrent changes before applying, and verify the restored endpoint.

### When HAProxy already owns TCP 443

Set `redirector.mode=behind-proxy` and define exact lowercase
`redirector.sniRoutes` hostnames. This selects a private redirector Deployment
and the ClusterIP Service `public-edge-manager-private-entry:8443`. The
redirector uses no host ports or service account token. It requires no
Gateway discovery and closes connections with unknown or missing SNI.
The default `node` mode still uses the original host listeners.

Keep the existing HAProxy frontend. Forward only the chosen names in TCP
passthrough mode, preserving the original TLS ClientHello without a PROXY
protocol header. Point its backend at the private Service in the release
namespace. Configure the upstreams with direct backend addresses to avoid
sending traffic back to the public listener. Keep existing unmatched traffic
and the recovery path independent. Validate a new TLS connection per hostname
before directing customer traffic to this backend.
