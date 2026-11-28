# 架构与三类创建路径

[English](architecture.md)

[返回总览](README_zh.md)

控制面管理实例身份、准入和资源归属，运行时协调 VM、Guest 与持久化数据。图中的箭头表示依赖或数据流，不表示实际耗时比例。实现入口见[源码地图 S1—S4](source-map_zh.md#s1)。

## 组件与数据流

```mermaid
flowchart TB
  Client["Client / E2B-compatible SDK"] -->|"Create / restore / fork"| Conductor["Orchestrator: Conductor"]
  Client -->|"Exec / files / ports"| Proxy["Orchestrator: Proxy"]
  Conductor --> DB["Durable instance and lease state"]
  Conductor --> Pool["Generic runner pool"]
  Pool --> Shared["Shared VM controller"]
  Shared --> Runtime["Sandboxer runtime: per-instance ownership"]
  Runtime --> VMM["Cloud Hypervisor + KVM"]
  VMM --> Guest["Guest kernel + executor + envd"]
  Proxy -->|"Authorized instance route"| Guest
  Runtime --> Disk["Native persistent CoW disk backend"]
  Runtime --> Memory["Private RAM mapping / UFFD handler"]
  Disk --> Data["Accelerator: authenticated sparse sources"]
  Memory --> Data
  Data --> Local["Local artifacts / disposable decoded cache"]
  Data --> Remote["Manifest + chunks / cache / durable store"]
  Conductor --> Connector["Connector: exclusive network lease"]
  Connector --> VMM
```

`orchestrator` 负责准入、实例/池状态与路由；`sandboxer` 负责 VM、磁盘、内存与生命周期；`accelerator` 负责制品表示和访问；`connector` 提供网络租约和 TAP 交接；`guest-runtime` 交付内核、Guest 执行器及 Envd 等组件。

“共享控制器”是宿主侧的进程与运行时共享，不是共享 Guest kernel。每个沙箱仍有自己的 VM、Guest 身份、私有 RAM 写入、可写磁盘头和生命周期。

## 三条路径不能混为一谈

| 路径 | 输入状态 | 可提前准备的部分 | 请求时必须完成的部分 |
| --- | --- | --- | --- |
| 从镜像创建 | OCI 镜像及配置；可选已注册的空闲镜像模板 | 导入镜像、准备模板、认证制品、通用 KVM/vCPU、磁盘空分支 | 准入、选择与重新绑定、恢复、身份更新、初始化确认、状态发布 |
| 从持久化快照恢复 | Snapshot S、Sandbox E 及其引用图 | 可重用模板基线、数据缓存、兼容恢复槽 | 认证当前快照、恢复增量和设备状态、恢复磁盘、Guest 确认 |
| 从运行中父沙箱 fork | 此刻的内存、CPU、设备、进程与文件系统状态 | 通用宿主资源和部分磁盘准备 | 冻结一致视图、安全宿主 fork、子 KVM/设备重建、身份隔离和父子恢复 |

镜像模板创建的是模板保存时的状态；运行中 fork 继承的是父实例当前状态。不能用模板替换运行中的父实例来“优化”后者。

普通新镜像、定制环境/工作区、设备或形状不匹配时，快速目录路径不一定适用。系统保留普通冷创建/恢复路径；命中与回退必须在测量中分开。

## 四层“预备”

```mermaid
flowchart LR
  subgraph Artifacts["Reusable artifacts: image-dependent"]
    A["Image A catalog"]
    B["Image B catalog"]
    C["Snapshot parent data"]
  end
  subgraph Slots["One compatible VM pool: image-independent"]
    S1["Slot 1: KVM + vCPUs"]
    S2["Slot 2: KVM + vCPUs"]
    SN["Slot N: KVM + vCPUs"]
  end
  A -.->|"Stage authenticated materials"| S1
  B -.->|"Stage authenticated materials"| S1
  C -.->|"Reuse read-only backing"| S2
  S1 -->|"Claim with Image B"| R1["Sandbox B: private RAM and disk writes"]
  S2 -->|"Claim with Image A"| R2["Sandbox A: private RAM and disk writes"]
  R1 -.->|"Vacancy triggers refill"| SN
```

1. **镜像/模板制品**：每个兼容镜像可以有自己的目录记录、空闲状态快照和数据依赖。
2. **可重建缓存**：把经过认证的数据转换成适于读取或私有映射的表示，有预算和回收策略。
3. **通用槽位**：预创建但未运行租户负载的 KVM/vCPU、控制与网络资源。恢复槽不是“预先运行了 Python 的 VM”。
4. **槽内恢复材料**：可为多个已登记目录预备配置及从未写过的磁盘分支；这会随目录数增加成本，但不是每个镜像再增加一套 VM 池。

因此，池的 VM 数与镜像数解耦，不代表元数据、缓存和准备成本也与镜像数无关。

## API 接受、系统状态与用户可用性

```mermaid
sequenceDiagram
  participant C as Client
  participant O as Conductor
  participant P as Proxy
  participant R as Runtime
  participant G as Guest
  C->>O: Create request
  O->>O: Persist starting state and route ownership
  O->>P: Publish route and await required ACK
  O-->>C: Accepted sandbox identity
  O->>R: Assign slot and restore
  C->>P: First exec request
  P->>P: Wait for authorized instance readiness
  R->>G: Resume, renew identity, initialize
  G-->>R: Required ACKs
  R-->>O: Runtime completion
  O->>P: Publish usable route/state
  P->>G: Execute requested command
  G-->>C: Native Ready marker
  G->>G: Launch a fresh interpreter
  G-->>C: Random print marker
```

API 可以先接受请求，实际恢复在后面继续。API 返回时间不能代表启动完成。客户端收到的 Ready/print 标识、系统内部的 `running`、恢复回执和 Envd 初始化各有独立边界。

## 数据的权威与派生关系

Snapshot S 描述内存和 VM 状态，并关联 Sandbox E 的磁盘/文件系统状态；底层可来自本地载体或 Manifest/chunk。缓存不是新的权威存储：丢失缓存应该能从已提交制品重新构造。

远端恢复也不意味着每个字节都从对象存储联网读取。Manifest/chunk 是组织和访问路径；chunk 可命中本地 RocksDB、宿主页缓存，也可回源。需分别记录路径和实际来源。

有关性能关键路径见[启动](startup_zh.md)，关于载体与内存的关系见[内存](memory_zh.md)及[恢复](restore_zh.md)。
