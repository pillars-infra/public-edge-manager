# Operations and security

## Services and exposure

The chart creates two Services:

- `public-edge-manager-dns` carries authoritative UDP/TCP 53 and may be exposed
  as a `LoadBalancer`.
- `public-edge-manager` remains `ClusterIP` and carries health and discovery on
  port 8080.

Ingress mutation is disabled by default. Enable `publication.enabled` and
`rbac.mutateIngresses` together only when a reviewed publication adapter needs
them. Normal delegated DNS operation requires read-only Ingress access.

## Runtime changes

The CLI stores service domains, scoring overrides and routing metadata in the
controller-owned runtime ConfigMap:

```sh
kubectl -n public-edge-system exec deploy/public-edge-manager-cli -- \
  python -m public_edge_manager.edgectl model-set capacityWeight 12

kubectl -n public-edge-system exec deploy/public-edge-manager-cli -- \
  python -m public_edge_manager.edgectl route-set app \
  '{"via":"canonical-gateway"}'
```

Use GitOps for durable policy. Runtime changes are appropriate for bounded
operations and should be reconciled back into reviewed desired state.

## External authorities

`discovery.externalAuthorities` can register independently operated DNS
authorities such as RouterOS or PowerDNS. An external authority joins election
only after authoritative UDP and TCP SOA probes pass for every delegated zone
and required address records resolve correctly.

External authorities are never treated as Kubernetes ingress candidates. They
do not receive Node labels, Gateway ownership or routing state. Disable and
remove an authority from election before retiring its listener.

## Failure behaviour

- A new edge is not published until positive evidence satisfies readiness
  gates.
- Short transport failures preserve the last verified answer for the configured
  grace period.
- Explicit application failure withdraws an edge without returning NXDOMAIN for
  a declared service.
- Invalid dynamic configuration preserves the last known-good configuration.
- `Required` network evidence fails closed when facts are absent or stale.

## Security controls

- TLS probes require TLS 1.2 or newer.
- Release images and manifests use keyless Cosign signatures.
- GitHub Actions are pinned to immutable commit SHAs.
- Dependabot covers Actions, Python and container dependencies.
- Pull requests run dependency review and CodeQL.
- OpenSSF Scorecard results are published to GitHub Code Scanning.

Report vulnerabilities through
[GitHub Security Advisories](https://github.com/pillars-infra/public-edge-manager/security/advisories/new).
Do not place exploit details, credentials or production topology in a public
issue.
