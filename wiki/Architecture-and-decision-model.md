# Architecture and decision model

## Request path

1. The controller discovers Nodes with a global `ExternalIP` and current
   reachability evidence.
2. Programmed Gateway status supplies the canonical public VIP.
3. Listener and application probes qualify the candidate for publication.
4. Capacity, priority and application latency produce deterministic ordering
   within an area.
5. EDNS Client Subnet—or configured resolver CIDRs when ECS is absent—selects
   the nearest healthy area.
6. The authoritative DNS service answers from the current qualified set. A
   generic L4 redirector preserves HTTP/TLS traffic and Gateway API remains
   responsible for Pod selection and HTTP 503 termination.

`NodeReady` alone never qualifies an edge. A candidate must also have usable,
fresh path, Gateway and listener evidence.

## Authoritative zones

Declare every zone delegated to Public Edge Manager:

```yaml
nameservers: [ns1.edge.example., ns2.edge.example.]
dns:
  zones: [edge.example.]
  soaRname: hostmaster.edge.example.
```

The server answers NS and SOA at the zone apex, returns NXDOMAIN only for
unknown names inside a configured zone, and includes SOA records in negative
responses. Queries outside configured zones are refused.

Externally managed records can coexist in a delegated zone without being
ranked or retargeted:

```yaml
dns:
  externalRecords:
    assets.edge.example.:
      - type: CNAME
        value: customer.cdn.example.
        externalCDN: true
        provider: example-cdn
```

## Optional network evidence

The controller can consume the provider-neutral
`NetworkPathAssessment/v1alpha2` API. It never configures the evidence producer
or network dataplane.

| Mode | Behaviour |
| --- | --- |
| `Disabled` | Does not read the API or request its RBAC permission. |
| `Shadow` | Records evidence without changing eligibility. |
| `Optional` | Uses valid evidence when present and retains probe-only operation when absent. |
| `Required` | Fails closed when the API, Node or matching assessment is unavailable. |

A usable assessment must be fresh, refer to the candidate Node, report a Ready
Node and current reachable executed path, carry `EvidenceReady=True`, and use an
allowed state such as `Ready` or `Partial`.

## Optional external quality evidence

The chart can run a singleton Globalping observer. It measures concrete edge
addresses, authoritative DNS and managed HTTPS hostnames. Results are written
to the `public-edge-globalping-quality` ConfigMap and candidate summaries appear
in `PublicEdge.status.externalQuality`.

External quality is observe-only by default: it cannot withdraw an edge or
change ranking until an operator intentionally adopts a reviewed policy.

## Reproducible decision-model study

The runtime and research generator import the same pure candidate-scoring
function. The deterministic [multi-node simulation study](Multi-node-simulation-study)
crosses three network conditions with three resource levels, enumerates policy
boundaries and failure masks, and publishes candidate-level evidence without
contacting a production cluster. See also the [Chinese summary](Multi-node-simulation-study.zh-CN).
