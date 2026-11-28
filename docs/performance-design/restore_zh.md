# 本地与按需恢复：从持久化数据到可运行 RAM

[English](restore.md)

[返回总览](README_zh.md)

核心目标是复用已经认证、已经存在的数据表示，减少读取与解码的重复工作，而不是为每个快照再创造一套内存填充体系。实现入口见[源码地图 S14—S17](source-map_zh.md#s14)。

## 三种数据形态，三种处理方式

```mermaid
flowchart TB
  S["Authenticate Snapshot S and dependency scope"] --> L["Resolve final layered sparse view"]
  L --> File["Authenticated local file ranges"]
  L --> Delta["Small bounded missing delta"]
  L --> Missing["General missing data"]
  File --> Map["Read-only FD handoff + MAP_PRIVATE"]
  Delta --> Read["Bounded verified reads"]
  Read --> Install["Install private delta before guest consumers"]
  Missing --> UFFD["Native UFFD fault path"]
  Map --> RAM["Per-VM private RAM"]
  Install --> RAM
  UFFD --> RAM
```

这是按实际数据能力选择的路径。不是所有 remote 数据都直接映射，也不是所有恢复都要经过 UFFD 逐页复制。最终分层视图必须先正确解析：远端新层没有读到，不能偷用本地旧父层代替。

当前小增量直接初始化只适用于 missing 数据和本地映射均满足页对齐、missing 总量不超过 16 MiB 的方案。这个上限约束适用范围；64 KiB 则是传输处理的 payload buffer，两者不是同一个预算。较大或不兼容的缺失范围保留一般按需路径。

## 已认证本地范围直接映射

`LocalFileRange` 能力把已认证源的只读 FD 与物理偏移传到恢复层。私有映射方案校验文件只读属性、范围、逻辑 RAM 布局和引用生命周期，通过 Unix FD 交接给 CH。

这样避免从同一个载体解码/复制出第二个完整内存文件，再把它复制到 Guest RAM。对尚未得到的非本地范围保留 missing 标记；明确的零范围与 Data 分开处理。

持有 FD 和源租约直到 VM/读取者结束，是正确性的一部分。文件路径被改名或删除不应使已有映射意外指向另一个 inode；缓存回收不得截断活跃映射。

## 真正缺页时复用原生 UFFD

```mermaid
sequenceDiagram
  participant VM as Guest / KVM
  participant U as UFFD handler
  participant V as Layered source
  participant F as Authenticated fetcher
  participant C as Cache / store
  VM->>U: Missing page event
  U->>U: Validate address, ownership and generation
  U->>V: Resolve required logical range
  V->>F: Read required chunk or file range
  F->>C: Get encoded payload
  C-->>F: Payload with source accounting
  F->>F: Verify, decrypt and decode
  F-->>U: Verified logical bytes
  U->>U: Recheck page lifecycle and install
  U-->>VM: Fault resolved
```

路径保持 Kuasar 的认证源、稀疏视图与缺页安装语义。urgent 页优先满足；可复用 chunk window 避免为了同一块中相邻页反复读取/解码。非必需 tail 只是有界尝试，不能阻碍必要页的正确恢复。

安装还要处理 REMOVE/UNMAP、取消、部分进展和已经安装的页。读取开始时有效，不代表 I/O 返回后仍能把旧字节写进目标地址；必须重新检查生命周期，失败不能用零掩盖。

## 如何证明“重复”而不是误判

同一个来源出现多次日志，不一定是相同字节被重复解码：可能是不同 chunk、不同区间、等待同一个填充，或需要执行的安全校验。应记录 request/run、chunk 身份、逻辑范围、读取字节、解码次数、安装字节和线程/阶段时间，并注意日志自身开销。

当前修复包括：

- 让私有 RAM 的一般缺页路径使用已有原生 handler，保留可复用 chunk-window 能力。
- 传递本地只读范围能力，避免中间层丢掉它后重新走读取/复制。
- 不启动无法复用认证作用域的推测来源读取。
- 保留分层覆盖语义，避免把“缺失的新数据”错误当成“可复用旧数据”。

这些工作与扩大 cache、调 GC 或多预热解释器不同：它们改变实际执行的操作数量和交接方式。

## 最新修复：小增量读取有界并行

最新 Python remote 专项中，内存初始化阶段读取了 611 个不同的认证 chunk，不能将这些读简单认定为重复。串行路径累加了缓存 GET 等待与验证/解码时间。

`writePrivateDelta` 现在使用 4 个 worker 处理一个批次内互不重叠的区间，复用原来总计 64 KiB 的 payload buffer；每批最多登记有限数量的作业，全部完成后按既定 wire 顺序发送。失败会取消并 join worker，CH 在完整增量安装前不会注册为可供 Guest 消费的 RAM。

```mermaid
flowchart LR
  Plan["Resolve bounded batch"] --> W1["Read worker 1"]
  Plan --> W2["Read worker 2"]
  Plan --> W3["Read worker 3"]
  Plan --> W4["Read worker 4"]
  W1 --> Join["Join + check every read"]
  W2 --> Join
  W3 --> Join
  W4 --> Join
  Join --> Wire["Emit in logical wire order"]
  Wire --> CH["CH installs complete delta"]
  Buffer["One 64 KiB payload buffer"] -.-> W1
  Buffer -.-> W2
  Buffer -.-> W3
  Buffer -.-> W4
```

“payload buffer 没有增大”不等于理论上零额外内存：worker 有栈和管理结构，源内部也可能有解码状态。需用总内存观测验证，而不是只数这个 buffer。

相同持久快照、各 50 次的受控实验中，Ready 中位数从 92.00 ms 降到 68.31 ms，Python print 从 116.35 ms 降到 92.64 ms；内联增量阶段从 43.27 ms 降到 18.47 ms。证据范围和最大值见[测量章节](evaluation_zh.md#verified-results)。这不是新一套 full bench，也不能外推为所有 remote 快照都有同样收益。

## 来源统计比“命中内存”标签更重要

remote 使用 Manifest/chunk 路径，RocksDB 的普通 block-cache hit 不足以证明 chunk payload 全来自内存。记录实际返回 payload 的 memory/file/unknown/origin 字节更有解释力。

其中 file 读取可能命中宿主页缓存，并不等于物理设备 I/O。进程 `read_bytes` 又可能包括元数据和后台活动，不能直接作为 chunk 来源百分比的分母。重复返回的 payload 应重复计入字节，才能看出实际数据路径成本。

## 后续研究方向

把恢复总时间拆成来源解析、认证/解码、缺页安装、KVM/设备、Guest 初始化和首次命令。对于每种存储/缓存状态单独测量，避免将“热模板的本地共享”优势误称为远端对象存储冷恢复优势。
