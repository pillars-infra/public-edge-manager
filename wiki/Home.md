# Public Edge Manager Wiki

Public Edge Manager selects healthy public Kubernetes ingress edges and serves
the authoritative DNS answers that direct clients to them. It bases publication
on live readiness, reachability, Gateway, capacity and application-probe
evidence rather than a static address list.

## Documentation

- [Architecture and decision model](Architecture-and-decision-model)
- [Installation and configuration](Installation-and-configuration)
- [Operations and security](Operations-and-security)
- [Releases and artifact verification](Releases-and-artifact-verification)
- [Upgrade notes](Upgrade-notes)
- [升级说明](Upgrade-notes.zh-CN)
- [Multi-node simulation study](Multi-node-simulation-study)
- [多节点仿真研究](Multi-node-simulation-study.zh-CN)

The product site [pbedge.org](https://pbedge.org) publishes these pages as
crawlable documentation at [pbedge.org/wiki](https://pbedge.org/wiki/) and
lists community discussions and releases at
[pbedge.org/community](https://pbedge.org/community/).

For the five-minute introduction, supported artifacts and contribution links,
start with the [repository README](https://github.com/pillars-infra/public-edge-manager#readme).

## Product boundary

Public Edge Manager owns candidate discovery, eligibility, deterministic
selection, authoritative DNS and optional publication adapters. It does not
configure provider routers, NAT, BGP, certificates, application routes or raw
telemetry storage.

Runtime state belongs to Kubernetes. GitHub contains source, desired changes,
release evidence and actionable issues—not private topology or bulk telemetry.

The repository is the single source for the reproducible simulation inputs,
candidate-level CSV and SVG charts. Wiki pages provide a stable summary and
navigation rather than a second copy of the research dataset.
