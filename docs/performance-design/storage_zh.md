# 持久化磁盘与快照表示

[English](storage.md)

[返回总览](README_zh.md)

持久化磁盘和暂停保存使用 Kuasar 原生磁盘 CoW、checkpoint 和制品体系，共享不可变父层，并为每个实例保留独立可写状态。源码入口见[源码地图 S10—S13](source-map_zh.md#s10)。

## 不可变父层与独立可写头

```mermaid
flowchart TB
  Image["Immutable image layers"] --> Base["Retained checkpoint / disk graph"]
  Base --> HeadA["Writable head A"]
  Base --> HeadB["Writable head B"]
  HeadA --> A["Sandbox A"]
  HeadB --> B["Sandbox B"]
  HeadA --> CPA["Pinned checkpoint A"]
  CPA --> Next["New writable generation A"]
  Base -.->|"Retain while referenced"| GC["Reference-aware reclamation"]
  CPA -.->|"Release after durable handoff"| GC
```

读取先查看实例自己的变化，再查父层；写入进入自己的可写头。新建子实例不需要把未改动的镜像数据全部物化，也不能让父子同时写同一个变化文件。

运行中派生时，磁盘屏障固定一个可保留的 checkpoint。对同文件系统、身份与 codec 策略匹配的不可变载体，可通过持有 inode 和独立路径保留，不重复编码/哈希整份已经准入的载体。新变化仍按正常格式发布；活跃可写 DIFF 绝不能作为不可变父层直接硬链接共享。

跨文件系统、格式不兼容或图深度需要规整时仍走正常发布/合并回退。因此当前机制不等于“无限代 fork 恒定成本”。

## 减少磁盘提交中的工作量

原生 versioned diffstore 的优化集中在事务内部：

- 批量修改 bitmap 和 descriptor，减少同一元数据页的重复读、复制、校验与写入。
- 合并可连续提交的数据/索引写入，避免大量小系统调用。
- 把事务新建且尚不可达的页面与已有页面区分开；新页面不再重复写入已有页面的 redo 镜像。
- redo 区按实际需要预留，而不是给每个新可写磁盘预占最大范围。
- 在事务开始暴露修改前完成容量和 redo 预算判断；容量不足不能留下部分可见结构。

```mermaid
flowchart TB
  Build["Build private transaction changes"] --> Reserve["Check capacity and reserve redo"]
  Reserve --> Data["Write payload and fresh unreachable pages"]
  Data --> Redo["Write redo for existing metadata"]
  Redo --> Commit["Commit protected transaction"]
  Commit --> Apply["Apply metadata and clear redo"]
  Apply --> Flush["Required durable flush / checkpoint barrier"]
  Flush --> Publish["Acknowledge durable state"]
```

该图是提交依赖示意，不意味着图中每个箭头都执行一次 fsync。具体写入、direct-I/O 约束与 guest FLUSH/checkpoint 屏障由实现决定。优化保留事务恢复顺序和最终持久化条件，不能把“提交到了内存队列”作为持久化完成。

## Snapshot S 与 Sandbox E，local 与 remote

Snapshot S 保存 VM 配置、设备/CPU 和内存视图，并引用相应 Sandbox E；E 保留磁盘/文件系统状态及依赖。`local` 和 `remote` 是配置选择的制品持久化路径，不是 benchmark 临时更改的标签。

```mermaid
flowchart TB
  Frozen["Consistent paused state"] --> E["Sandbox E: disk graph"]
  Frozen --> S["Snapshot S: VM state + sparse RAM"]
  S -->|"Reference"| E
  S --> Sink["Configured publication sink"]
  E --> Sink
  Sink --> Local["Local immutable artifacts / bundles"]
  Sink --> Chunk["Chunking + configured encoding / encryption"]
  Chunk --> Store["Durable chunks and manifest"]
  Store --> Cache["RocksDB / other configured caches"]
```

remote 继续使用已有 Manifest/chunk、去重、编码/加密和存储契约，不另建一个绕过这些机制的最终快照目录。缓存位置与最终存储位置也不是同一概念。

内容复用受内容身份、编码策略、密钥与授权域约束；不能宣称所有租户、所有加密内容都可以无条件全局去重。

## 内存快照只保存需要表达的变化

基线已被可靠保留时，冻结内存可以与该基线比较：相同页继续继承，变化数据保存为新数据，变成零的页记录显式零值。按较大范围先比较、只有不同时进一步细分，避免每页都重新走昂贵路径；已有已认证基线可借用，不为比较再物化第二份完整明文 RAM。

必须区分三种表示：

| 表示 | 在分层视图中的含义 |
| --- | --- |
| Data | 此层提供字节 |
| Hole | 此层不提供字节，可能向父层继续查找 |
| Zero | 此层明确覆盖为零，不能回退到父层旧数据 |

删除、释放或 balloon 回收后需要表达“零”的页，不能因为看起来是空洞就恢复出父层旧内容。内存容量、驻留量、dirty bitmap 和实际保存字节是不同指标。

## 小零区间合并，减少 chunk 碎片

大量交替的小数据区和空洞会频繁打断 chunk 流，形成许多短读和解码操作。当前 standalone private capture 对已经确定为零的小区间采用显式零表示，让 chunker 可以连续处理；上限为每个区间 64 KiB、总桥接 4 MiB。较大空洞继续保持稀疏。

```mermaid
flowchart LR
  subgraph Sparse["Before: fragmented chunk segments"]
    D1["Data"] --- H1["Small known-zero hole"] --- D2["Data"]
  end
  subgraph Bounded["After: bounded zero bridging"]
    D3["Data"] --- Z["Explicit zero"] --- D4["Data"]
  end
  Sparse -->|"Preserve logical bytes"| Bounded
  Bounded --> Chunk["Fewer segment boundaries"]
```

这不是任意填充未加载内存，也不是提前运行应用。零值由已冻结、已知逻辑状态合成；有父层时始终优先满足零值覆盖语义。合并可能增加解码后的显式数据量，因此必须有预算，不能只看 Ready 下降而忽略内存上升。

## 保存、发布与清理

保存路径需要区分冻结捕获、与基线比较、编码、写回、最终同步、发布和 checkpoint 清理。写回提示可以提前启动 I/O，但最终同步仍不可省略；源 pin 在新引用安全持久化前不可释放。

删除一个实例只能删除它拥有的可写状态和引用。其他实例还使用的不可变载体、checkpoint 或正在读取的源必须继续有效。回收需要经过引用/租约判断，不能通过先删旧层来制造较低磁盘数字。

## 存储测量的正确问题

同时记录逻辑长度、实际分配块、去重后的物理 extent，以及快照准备基线。两个实例写相同内容与不同内容应分开测；去重父层不能重复计数，缓存/临时文件也不能遗漏。

下一步可研究每层的数据写放大、元数据写放大、同步次数与时间、checkpoint 数和图深度。32 MiB 写入端到端时间不全是磁盘设备写入耗时，还包括命令、Guest 文件系统与同步链路。
