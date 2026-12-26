# 升级说明：0.8.21 到 0.8.23

[English](Upgrade-notes) | **简体中文**

0.8.22 和 0.8.23 两个版本让 DNS 权威服务器按规则加入，让集群之间共享签名的记录，也能用一个名字
覆盖多个主机。本页说明从 0.8.21 升级会改变什么，以及升级前要检查什么。

| 变化 | 起始版本 | 升级后是否生效 |
| --- | :--: | --- |
| 权威服务器按同一条规则选出，联邦集群的边缘也参加 | 0.8.22 | **是** |
| 同一服务的各个主机名探测方式不同时，分别探测 | 0.8.22 | **是** |
| 通配服务名，如 `*.share.example.com` | 0.8.22 | 登记之后才有 |
| 集群之间共享签名的记录 | 0.8.22 | 否，默认关闭 |
| 固定在某节点的传送 Pod 在节点失联时原地等待，不再堆积 | 0.8.23 | **是** |
| 副本用所有者选出的名称服务器回答 NS | 0.8.23 | 随记录共享启用 |

> [!WARNING]
> 没有声明带宽、或带宽低于 100 Mbps 的权威节点不再当选。如果你的所有节点都是这样，
> 本地就没有权威服务器了。

## 升级之前

- [ ] 每个权威节点都声明了带宽，或者有意调低了 `minimumAuthorityCapacityMbps`。
- [ ] 每台权威服务器上，每个委派的区域都能在公网 53 端口用 UDP **和** TCP 应答。
- [ ] 对方集群的权威服务器已经装入委派区域的记录。
- [ ] 现在可以接受权威 Pod 重启，因为配置校验和会变化。

```yaml
discovery:
  minimumAuthorityCapacityMbps: 100   # 0.8.22 起的默认值
```

## 权威服务器如何入选

```mermaid
flowchart TD
  accTitle: DNS 权威服务器的准入
  accDescr: 候选者需要公网地址、足够的带宽，并用 UDP 和 TCP 正确应答每个区域。
  candidate["本地节点或联邦边缘"] --> address{"有公网 IPv4、已启用、<br/>没有在下线？"}
  address -->|否| out["不当选"]
  address -->|是| capacity{"达到最低带宽？"}
  capacity -->|否| out
  capacity -->|是| zones{"每个委派区域都能用<br/>UDP 和 TCP 应答？"}
  zones -->|否| out
  zones -->|是| elected["可以当选"]
```

## 与另一个集群共享记录

区域的所有者把记录发布成一份签名文档。另一个集群验证后，只为获准的区域应答，健康探测和地区策略
仍用自己的。连不上所有者时，会一直使用最后接受的副本，没有时间限制，所以请对 `/v1/status` 里的
`stalenessSeconds` 设置告警。

配置方法：[集群之间共享记录](https://github.com/pillars-infra/public-edge-manager/blob/main/docs/records-replica.md)。

## 用一个名字覆盖多个主机

必须给出 `--probe-host`，并且正好比通配名低一级。PublicEdge 只发布名字，证书和 HTTP 路由由你准备。

```bash
edgectl service-register '*.share.example.com' --service share \
  --probe-host health.share.example.com --probe-path /healthz
```

只有下级名字、自己没有记录的名字，现在返回空的 `NOERROR`，不再返回 `NXDOMAIN`。
规则见 [CLI 参考](https://github.com/pillars-infra/public-edge-manager/blob/main/docs/CLI.md)。

## 相关页面

- [发布与制品验证](Releases-and-artifact-verification)
- [运维与安全](Operations-and-security)
- [架构与决策模型](Architecture-and-decision-model)
