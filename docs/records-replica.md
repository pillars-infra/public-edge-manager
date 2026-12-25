# Records shared between clusters

One cluster owns a DNS zone. Authorities in another cluster can answer for it
from the owner's signed records, while still choosing addresses with their own
candidates, region policy and health probes.

**Owner:** create an Ed25519 key, store it as `private-key.pem` in a Secret,
enable `recordsPublisher`, and expose its ClusterIP Service at an HTTPS URL. The
document is `GET /v1/authority-records`. It contains hostnames and probe paths.

**Replica:** put the public key in a ConfigMap as `<clusterRef>.pem` and list
the owner under `recordsReplicas.sources` with the exact zones it may supply.

- Only granted zones are replaced. A zone the replica owns, including one nested
  below a granted zone, is never changed by the owner.
- Local records already present in a granted zone are the starting copy until
  the first verified document arrives. Keep them there when you switch over.
- The document also lists the name servers the owner delegates to. A replica
  answers NS for the granted zones with that list, so it matches the parent
  zone. Without a list it answers with its own name servers.
- A fetch error, bad signature, expired or older document, or invalid content
  keeps the last accepted copy, without a time limit.
- The copy survives a container restart but not a replaced Pod. A new Pod that
  cannot reach the owner uses the starting copy.
- `GET /v1/status` reports `recordsReplicas.<clusterRef>.stalenessSeconds` and
  `error`. Alert on staleness.
