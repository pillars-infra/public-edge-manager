# 多节点仿真研究

PublicEdge 的第一个公开研究项目，直接使用生产候选评分函数，在外部网络的
正常、退化、故障与边缘资源的紧张、适中、充足之间构成确定性九宫格。

研究执行 615 次有序边界扫描并记录 2,775 条候选观测：延迟为 0–1000 ms、
每 20 ms 一档；容量为 50/100/300/1000 Mbps；优先级为 0/10/100；并枚举
每组候选允许的全部 failure mask。它不访问生产集群、不使用生产数据、
不调用 Globalping，也不使用随机流量或 Monte Carlo。

## 主要结论

- Readiness 是准入门；不合格的高容量节点不会获选。
- 声明的 100,000 分同 Area 奖励是主要部署边界。
- 本地明确失败且存在合格替代节点时，会选择可解释的替代节点。
- 本地明确失败且没有合格替代节点时，会失败关闭。
- 分数相同时按节点 ID 排序，重复计算具有确定性。

![九宫格可用性](https://raw.githubusercontent.com/pillars-infra/public-edge-manager/main/research/charts/nine-grid-availability.svg)

## 唯一来源

- [中文完整正文](https://github.com/pillars-infra/public-edge-manager/blob/main/research/MULTI_NODE_SIMULATION.zh-CN.md)
- [英文完整正文](https://github.com/pillars-infra/public-edge-manager/blob/main/research/MULTI_NODE_SIMULATION.md)
- [场景定义](https://github.com/pillars-infra/public-edge-manager/blob/main/research/scenarios.json)
- [候选级 CSV](https://github.com/pillars-infra/public-edge-manager/blob/main/research/data/raw-results.csv)
- [九宫格汇总](https://github.com/pillars-infra/public-edge-manager/blob/main/research/data/nine-grid-summary.md)
- [五张 SVG 图](https://github.com/pillars-infra/public-edge-manager/tree/main/research/charts)
- [GitHub Project](https://github.com/orgs/pillars-infra/projects/1)

## 复现

```sh
git clone https://github.com/pillars-infra/public-edge-manager.git
cd public-edge-manager
python -m pip install --require-hashes -r requirements-research.lock
PYTHONPATH=src python research/generate.py
git diff --exit-code -- research
```

这是确定性策略模型研究，不是互联网性能基准，也不代表真实生产流量。
