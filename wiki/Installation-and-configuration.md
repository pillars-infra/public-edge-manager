# Installation and configuration

## Prerequisites

- Kubernetes with Nodes that expose routable public `ExternalIP` facts.
- A programmed Gateway whose status contains the canonical VIP.
- A DNS zone that can be delegated to one or more authorities.
- Public UDP and TCP port 53 reachability for every elected authority.
- Application health endpoints suitable for publication decisions.

## Install

Start from the public example and replace every example address and domain:

```sh
cp examples/values-example.yaml values-production.yaml

helm install public-edge-manager \
  oci://ghcr.io/pillars-infra/charts/public-edge-manager \
  --version 0.8.19 \
  --namespace public-edge-system --create-namespace \
  --values values-production.yaml
```

The chart defaults to `enabled: false`. Enable it only after the service
directory, delegated zones and startup nameserver fallback are ready.

## Candidate inventory

Public IPs and Pod addresses do not belong in chart values. Candidates are
derived from Kubernetes facts. An optional shared ConfigMap can restrict
membership and provide region and capacity:

```yaml
discovery:
  clusterInventoryConfigMap:
    namespace: flux-system
    name: cluster-node-inventory
    key: nodes.json
```

The referenced key is JSON keyed by Node name. Each entry can declare
`capacityMbps` and `region`. When inventory is configured, unlisted Nodes are
ineligible.

## Service registration

Services may be declared in values or registered at runtime through the
least-privilege CLI pod:

```sh
kubectl -n public-edge-system exec deploy/public-edge-manager-cli -- \
  python -m public_edge_manager.edgectl service-register app.example.com \
  --service app --class web --probe-path /healthz --accepted-statuses 200,401
```

Inspect the derived runtime state:

```sh
kubectl -n public-edge-system exec deploy/public-edge-manager-cli -- \
  python -m public_edge_manager.edgectl status
```

## Nameserver election

For an elected NS set, configure `dns.nameserversConfigMap` to reference a
ConfigMap in the release namespace with a `nameservers.json` key:

```json
{"nameservers":["ns1.edge.example.","ns2.edge.example."]}
```

Invalid updates leave the last valid set in service. The configured static
`nameservers` value remains the startup fallback. The election controller or
operator must update parent delegation and glue; Public Edge Manager does not
own the parent zone.

## Validate

```sh
kubectl -n public-edge-system get pods
kubectl get publicedges.networking.re8ch.com
dig +norecurse @AUTHORITY_IP edge.example. SOA
dig +tcp +norecurse @AUTHORITY_IP app.edge.example. A
```

Verify both UDP and TCP authoritative answers before changing parent delegation.
