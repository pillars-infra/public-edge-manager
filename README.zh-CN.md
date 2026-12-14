# Public Edge Manager

[English](README.md) · **简体中文**

如需按集群自动发布 Service 能力，请参阅[本地入口发布](docs/local-ingress-publication.md)。

**[官网](https://pbedge.org/zh-CN/)** · [文档](https://pbedge.org/wiki/) · [Wiki](https://github.com/pillars-infra/public-edge-manager/wiki) · [讨论区](https://github.com/pillars-infra/public-edge-manager/discussions) · [发布](https://github.com/pillars-infra/public-edge-manager/releases)

[![CI](https://github.com/pillars-infra/public-edge-manager/actions/workflows/ci.yml/badge.svg)](https://github.com/pillars-infra/public-edge-manager/actions/workflows/ci.yml)
[![安全治理](https://github.com/pillars-infra/public-edge-manager/actions/workflows/security.yml/badge.svg)](https://github.com/pillars-infra/public-edge-manager/actions/workflows/security.yml)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/pillars-infra/public-edge-manager/badge)](https://securityscorecards.dev/viewer/?uri=github.com/pillars-infra/public-edge-manager)
[![许可证](https://img.shields.io/github/license/pillars-infra/public-edge-manager)](LICENSE)

Public Edge Manager 是一个开源的 Kubernetes 控制器和权威 DNS 服务，用于决定当前应由哪个公共入口边缘承载请求。

Kubernetes 能够暴露工作负载，但不会判断某个区域边缘当前是否可从公网到达、是否有足够容量，以及应用探针是否健康。Public Edge Manager 将 Kubernetes Node、Gateway、网络路径和应用探针证据转化为确定性的 DNS 应答和可审计的 `PublicEdge` 状态。

它与具体应用和 DNS 提供方无关。它**不**配置路由器、NAT、BGP、证书或应用路由；这些仍由已有控制器和运维系统负责。

## 它解决什么问题

- 从 Kubernetes 事实发现边缘候选，而不是维护私有地址清单。
- 在发布前排除过期、不可达或未就绪的候选。
- 根据客户端区域、声明容量、优先级和延迟选择健康边缘。
- 通过 UDP 和 TCP 提供委派区域的权威 DNS。
- 在短暂探针故障时保留最后一次验证通过的边缘，并进行受控切换。
- 发布经过签名的容器镜像、OCI Helm Chart 和不可变发布清单。

## 五分钟开始使用

前提条件：已有 Kubernetes Node、状态为 Programmed 的 Gateway，以及可以委派的 DNS 区域。

```sh
cp examples/values-example.yaml values-production.yaml
# 将示例域名、地址、nameserver 和服务替换为自己的值。

helm install public-edge-manager \
  oci://ghcr.io/pillars-infra/charts/public-edge-manager \
  --version 0.8.19 \
  --namespace public-edge-system --create-namespace \
  --values values-production.yaml
```

Chart 默认 `enabled: false`。只有服务目录、nameserver 后备值和就绪证据准备完成后，才应启用公共发布。

查看控制器推导出的运行状态：

```sh
kubectl -n public-edge-system exec deploy/public-edge-manager-cli -- \
  edgectl status
```

登记一个需要自动选择边缘的服务：

```sh
kubectl -n public-edge-system exec deploy/public-edge-manager-cli -- \
  edgectl service-register app.example.com \
  --service app --class web --probe-path /healthz \
  --accepted-statuses 200,401
```

再次执行 `edgectl status`，确认 `runtime.services`、候选 `edges` 和 Gateway 地址符合预期。完整命令、修改模型参数和回滚方法见 [CLI 使用指南](docs/CLI.md)。

## 会借助哪些组件

必需或基础组件：

- **Kubernetes API**：Node、ConfigMap、Lease 和 `PublicEdge` 的运行时事实来源。
- **Gateway API**：提供已编程 Gateway 的标准状态和公共 VIP。
- **公共 DNS 委派**：将目标区域委派给 Public Edge Manager 的权威 DNS。

可选组件：

- **ExternalDNS + PowerDNS**：Public Edge Manager 只选择目标并写入专用 Ingress 注解；ExternalDNS 使用 RFC 2136 更新 PowerDNS。PowerDNS 凭据不进入 Public Edge Manager。
- **Globalping**：从外部探测 DNS、HTTP 和具体边缘地址；默认仅观察，不影响发布。
- **NetworkPathAssessment 提供方**：提供与网络实现无关的路径证据。
- **Cloudflare**：可选的父区域委派同步。
- **RouterOS 或其他独立权威 DNS**：作为经过 UDP/TCP 公网探针验证的辅助权威节点。

这些集成并非全部必需。选择部署形态前，请先阅读[依赖组件与责任图](docs/DEPENDENCIES.md)。

显式的 `routingPolicy.regions` 顺序优先于测量分数。健康的后备入口只有在候选的就绪窗口和保持窗口都满足后，
才会切回已恢复的首选入口。没有更强的显式策略偏好时，仅分数变化不会改变健康的选择。

## 网络与资源九宫格

[`PublicEdge 多节点九宫格仿真研究`](research/MULTI_NODE_SIMULATION.zh-CN.md)
直接复用生产评分函数，发布候选级 CSV、五张文本型 SVG 图表，以及
[英文研究正文](research/MULTI_NODE_SIMULATION.md)。模型推演组合两类条件：

- 外部网络：正常、退化、故障；
- 手中资源：紧张、适中、充足。

[九宫格场景说明](docs/SCENARIO-MATRIX.md)给出运维摘要；完整研究提供每格的边界扫描、数据表和反例。

![PublicEdge 九宫格可用性与失败关闭结果](research/charts/nine-grid-availability.svg)

无需连接集群即可逐字节复现：

```sh
python -m pip install --require-hashes -r requirements-research.lock
PYTHONPATH=src python research/generate.py
git diff --exit-code -- research
```

这是确定性策略模型研究，不是互联网性能基准，也不代表生产流量。

## 文档

详细文档位于[项目 Wiki](https://github.com/pillars-infra/public-edge-manager/wiki)（英文）：

- [架构与决策模型](https://github.com/pillars-infra/public-edge-manager/wiki/Architecture-and-decision-model)
- [安装与配置](https://github.com/pillars-infra/public-edge-manager/wiki/Installation-and-configuration)
- [运维与安全](https://github.com/pillars-infra/public-edge-manager/wiki/Operations-and-security)
- [版本发布与制品校验](https://github.com/pillars-infra/public-edge-manager/wiki/Releases-and-artifact-verification)

Wiki 页面在 [`wiki/`](wiki/) 中审阅，合并后同步到 Wiki 和 [pbedge.org/wiki](https://pbedge.org/wiki/)。

本仓库发布的全部内容的机器可读清单是 [`artifacts.json`](artifacts.json)。签名的发布清单和不可变的包标识见
[GitHub Releases](https://github.com/pillars-infra/public-edge-manager/releases)。

## 项目链接

- [供应链与多节点仿真 Project](https://github.com/orgs/pillars-infra/projects/1)
- [Helm 与容器包](https://github.com/orgs/pillars-infra/packages)
- [Issues](https://github.com/pillars-infra/public-edge-manager/issues)
- [CLI 使用指南](docs/CLI.md)
- [依赖组件与责任图](docs/DEPENDENCIES.md)
- [网络与资源九宫格](docs/SCENARIO-MATRIX.md)
- [多节点仿真研究](research/MULTI_NODE_SIMULATION.zh-CN.md)
- [发布物登记](artifacts.json)
- [版本与签名发布物](https://github.com/pillars-infra/public-edge-manager/releases)
- [贡献指南](CONTRIBUTING.md)
- [安全策略与私密漏洞报告](SECURITY.md)
- [Apache-2.0 许可证](LICENSE)

### 显式的 AmongCluster 公网入口引用（需主动启用）

现有的联邦声明保持兼容。要动态使用经过审阅的 `ServiceAdvertisement.publicIngress`，请在
`PublicEdge.spec.discovery` 中同时设置两个精确引用，并配合 `source: AmongCluster`、`endpointId`
（从 `publicIngress.endpoints` 中选定的稳定 ID）、`clusterRef`（发布者）、`serviceRef`
（精确的 SPIFFE 服务身份）和 `protocol`：

```yaml
advertisementRef: {namespace: peering, name: canary, uid: ad-object-uid}
importedServiceRef: {namespace: peering, name: canary-import, uid: import-object-uid}
```

只通过 `federation.readableNamespaces: [peering]` 为经过审阅的命名空间授予只读权限，
不会增加跨命名空间的 list 或写权限。消费方会校验对象 UID、发布者/身份/协议、发布 TTL、撤回状态、
目标对端以及导入对象观测到的版本。它从不把 AmongCluster 的 QUIC 网关端点当作 HTTPS 端点。

一个真实的 Service 身份/发布者可以导出多个站点端点，而不必为每个站点创建虚假的 Service。
端点列表重排不改变选择；移除选中的 ID 会使其被拒绝。有效的类型化选中端点会更新候选地址、TLS SNI、
端口和探测路径。只暴露匹配的服务主机名。端点变化会清除旧的健康状态；针对旧端点版本的进行中响应
不能让替换后的端点通过。撤回、过期、引用缺失和导入状态过时都会直接取消资格，
不享受普通传输故障时的 DNS 宽限期。绑定的候选被移除时同样如此。控制面中断不能延长缓存公告的显式过期时间。

显式绑定的候选必须通过新鲜的 Service AF NPA 证据，即使兼容模式是 Optional、Shadow 或 Disabled。
请添加显式的 `discovery.assessmentRef`，内容为 `{name, uid, sourceNode, targetId, paddingBytes}`，
或者按权威源节点名称索引的 `assessmentRefs`。只使用当前 `NODE_NAME` 的引用；单个引用必须指向同一个节点。
主体必须与公告的 Service 身份一致，完整范围必须与端点、端口、TLS SNI、路径和期望大小数组
（包括 >=2048 字节的填充）一致。主机/Pod 传输完整性和延迟预算证据都必须新鲜且成功。
节点就绪本身永远不能替代这些证据。不允许缺源回退，也不允许跨节点借用。
每个评估引用上可选的 `expectedConfigurationDigest` 严格绑定生产方拥有的 `scope.targetConfigurationDigest`；
消费方记录完整范围，不重复实现生产方的摘要算法。

受控验收使用隔离的主机名：在公告 B 时保持端点 A 健康，证明 B 被独立探测，
然后在 HTTP 保持健康的情况下撤回或让来源过期，确认权威 DNS 移除了它。记录来源和导入版本、
NPA 来源、端点版本以及 DNS 应答和 TTL。这个契约并不声称旧式声明已经跟随公告变化；
请通过经过审阅的 GitOps 变更迁移它们的引用。

对于新绑定的服务，在发布任何 DNS 记录之前，在其服务定义中设置 `requireFederatedContract: true`。
这会拒绝旧式/未绑定的候选，并在第一次刷新引用之前就禁用字面量全局回退，
让引导阶段无法冒充已验证的联邦。现有服务的默认值仍为 false；请显式迁移生产定义。

## 独立的 API 与制品

[已发布的原生 API、CLI 和 Helm chart](https://github.com/pillars-infra/public-edge-manager/releases/tag/api-v0.1.0-candidate.1) · [OpenAPI JSON](https://github.com/pillars-infra/public-edge-manager/releases/download/api-v0.1.0-candidate.1/openapi.json)

![制品/模式/源码检查](https://github.com/pillars-infra/public-edge-manager/actions/workflows/component-health.yml/badge.svg)

这个 workflow 徽章覆盖限定范围的制品完整性、文档和源码行为检查，不代表已部署 API 的可用性。
确切的来源、日期和覆盖范围请看 [delivery/status/README.md](delivery/status/README.md) 和该次运行的 JSON。
客户的在线 API 配置是可选的，未配置时状态保持未知；Artifact Hub/OCI 可用性是另一项单独检查。
Scalar 文档嵌在运行中 API 的 /docs 路径下，并非托管的公开试用环境。
网络集成使用的是这些由所有者发布的不可变制品。

### 为 Among 提供的独立 UDP 中转

PublicEdge 可以暴露客户选定的边缘节点，而无需启用 DNS，也不会终结 Among 端到端的 QUIC 身份。
使用 `examples/udp-transit.yaml` 渲染或安装，并替换示例中的节点、上游和允许的源 CIDR。
把这些边缘地址和中转监听端口配置为 Among 的对端端点候选。每个客户端流保留自己的上游 UDP 套接字；
空闲流在 60 秒后过期。Among 负责认证、授权和重连，PublicEdge 只负责 L4 中转工作负载。
上游必须在没有已建立 Among 会话的情况下也能访问。
