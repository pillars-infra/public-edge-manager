# Upgrade notes: 0.8.21 to 0.8.23

**English** | [简体中文](Upgrade-notes.zh-CN)

Releases 0.8.22 and 0.8.23 let DNS authorities join by rule, share signed records
between clusters and publish one name for many hosts. This page says what changes on
upgrade from 0.8.21 and what to check first.

| Change | Since | On after an upgrade? |
| --- | :--: | --- |
| Authorities are elected by one rule, including edges of federated clusters | 0.8.22 | **Yes** |
| Host names of one service are probed separately when their probes differ | 0.8.22 | **Yes** |
| Wildcard service names such as `*.share.example.com` | 0.8.22 | Only when you register one |
| Signed records shared between clusters | 0.8.22 | No, off by default |
| Pinned transfer Pods stay on an unreachable node instead of piling up | 0.8.23 | **Yes** |
| Replicas answer NS with the owner's elected name servers | 0.8.23 | With record sharing |

> [!WARNING]
> An authority node without a declared capacity, or with less than 100 Mbps, is no
> longer elected. If this applies to all of your nodes, no local authority is left.

## Before you upgrade

- [ ] Every authority node declares its capacity, or `minimumAuthorityCapacityMbps` is
      lowered on purpose.
- [ ] Every delegated zone answers over public UDP **and** TCP port 53 on each authority.
- [ ] Peer authorities already hold the records of the delegated zones.
- [ ] A restart of the authority Pods is acceptable now. The configuration checksum changes.

```yaml
discovery:
  minimumAuthorityCapacityMbps: 100   # the default since 0.8.22
```

## How an authority is admitted

```mermaid
flowchart TD
  accTitle: Admission of a DNS authority
  accDescr: A candidate needs a public address, enough capacity and correct answers for every zone over UDP and TCP.
  candidate["Local node or federated edge"] --> address{"Public IPv4, enabled,<br/>not draining?"}
  address -->|no| out["Not elected"]
  address -->|yes| capacity{"At least the minimum<br/>capacity?"}
  capacity -->|no| out
  capacity -->|yes| zones{"Every delegated zone answers<br/>over UDP and TCP?"}
  zones -->|no| out
  zones -->|yes| elected["Can be elected"]
```

## Share records with another cluster

The owner of a zone publishes its records as one signed document. A second cluster
verifies it and answers for the zones it was granted, with its own health probes and
region policy. When the owner cannot be reached, the last accepted copy stays in use
without a time limit, so alert on `stalenessSeconds` in `/v1/status`.

Setup: [Records shared between clusters](https://github.com/pillars-infra/public-edge-manager/blob/main/docs/records-replica.md).

## Publish one name for many hosts

`--probe-host` is required and must be one label below the wildcard. PublicEdge
publishes the name only; the certificate and the HTTP route are yours.

```bash
edgectl service-register '*.share.example.com' --service share \
  --probe-host health.share.example.com --probe-path /healthz
```

A name that only has names below it now returns an empty `NOERROR` answer instead of
`NXDOMAIN`. Rules: [CLI reference](https://github.com/pillars-infra/public-edge-manager/blob/main/docs/CLI.md).

## See also

- [Releases and artifact verification](Releases-and-artifact-verification)
- [Operations and security](Operations-and-security)
- [Architecture and decision model](Architecture-and-decision-model)
