# Multi-node simulation study

PublicEdge's first public research project evaluates the production candidate
score across a deterministic network/resource nine-grid. It combines healthy,
degraded and failed external networks with scarce, adequate and abundant edge
resources.

The study performs 615 ordered boundary runs and records 2,775 candidate
observations. It scans latency from 0–1000 ms in 20 ms steps, capacities of
50/100/300/1000 Mbps, priorities of 0/10/100, and every failure mask allowed by
each candidate set. It does not query a cluster, use production data, call
Globalping, or sample random traffic.

## Main findings

- Readiness is an eligibility gate; an ineligible high-capacity node never wins.
- The declared 100,000-point same-area bonus is the dominant placement boundary.
- A local explicit failure selects a qualified alternative when one exists.
- A local explicit failure with no qualified alternative fails closed.
- Ties use node ID, making repeated evaluation deterministic.

![Nine-grid availability](https://raw.githubusercontent.com/pillars-infra/public-edge-manager/main/research/charts/nine-grid-availability.svg)

## Canonical research materials

- [English article](https://github.com/pillars-infra/public-edge-manager/blob/main/research/MULTI_NODE_SIMULATION.md)
- [Chinese article](https://github.com/pillars-infra/public-edge-manager/blob/main/research/MULTI_NODE_SIMULATION.zh-CN.md)
- [Scenario definition](https://github.com/pillars-infra/public-edge-manager/blob/main/research/scenarios.json)
- [Candidate-level CSV](https://github.com/pillars-infra/public-edge-manager/blob/main/research/data/raw-results.csv)
- [Nine-grid summary](https://github.com/pillars-infra/public-edge-manager/blob/main/research/data/nine-grid-summary.md)
- [Five SVG figures](https://github.com/pillars-infra/public-edge-manager/tree/main/research/charts)
- [GitHub Project](https://github.com/orgs/pillars-infra/projects/1)

## Reproduce

```sh
git clone https://github.com/pillars-infra/public-edge-manager.git
cd public-edge-manager
python -m pip install --require-hashes -r requirements-research.lock
PYTHONPATH=src python research/generate.py
git diff --exit-code -- research
```

This is a deterministic policy-model study, not an Internet performance
benchmark and not a representation of real production traffic.
