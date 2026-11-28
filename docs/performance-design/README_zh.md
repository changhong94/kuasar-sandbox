# VM 隔离沙箱性能设计：技术总览

[English](README.md)

系统通过通用资源预备、认证制品复用、只读数据共享和增量持久化，缩短沙箱启动路径、降低运行内存并减少快照存储占用。

## 技术主题

| 文档 | 核心问题 |
| --- | --- |
| [架构与路径](architecture_zh.md) | 控制面、VM、Guest 和存储如何协作？镜像创建、快照恢复、运行中 fork 有什么区别？ |
| [通用池与启动关键路径](startup_zh.md) | 哪些工作提前做，哪些并行做，哪些重复操作直接消除？ |
| [内存共享与资源成本](memory_zh.md) | 如何减少每实例固定开销，并避免打包源、展开缓存和 VM RAM 重复占内存？ |
| [持久化磁盘与快照表示](storage_zh.md) | 如何共享磁盘父层、减少写放大和快照冗余，同时保持持久化？ |
| [本地与按需恢复](restore_zh.md) | 如何把已认证的持久化数据变成可运行 RAM？remote 慢在哪里，怎样消除重复读取？ |
| [安全、生命周期与运行中派生](lifecycle_zh.md) | 共享以后谁拥有资源？如何处理身份更新、取消、崩溃和独立删除？ |
| [性能验证与消融实验](evaluation_zh.md) | 如何分解时间与资源成本，并验证各项机制的收益？ |
| [源码地图](source-map_zh.md) | 每个技术点对应哪些代码、测试和提交？ |

## 五条性能主线

| 主线 | 具体技术 | 主要收益 | 必须计入的代价 |
| --- | --- | --- | --- |
| 预备通用执行资源 | 预创建 KVM/vCPU；镜像制品目录；一次性恢复方案；预建持久 CoW writer；共享池即时补槽 | 缩短领取到可执行的路径，支持突发创建 | 镜像模板制作、首次缓存构建、预备槽和补槽成本 |
| 压缩控制与恢复关键路径 | 保留认证结果；移除不可复用的推测读取；并行磁盘准备；提交 resume 后重叠握手；减少重复 RPC 和轮询 | 减少串行等待与长尾 | 并发任务必须有取消、归属和最终 join |
| 共享只读数据，按需保留私有状态 | 共享 Go 控制器；只读索引共享；磁盘位图按需分配；文件支持的 private RAM；有界缓存 | 减少实例固定内存和模板副本 | 共享控制器的故障域、缓存容量、写入后的私有页增长 |
| 缩小持久化状态与写放大 | 原生磁盘 CoW/checkpoint；保留不可变载体；内存与基线比较；稀疏零值语义；事务元数据合并写入；redo 按需预留 | 减少快照空间、保存 I/O 和运行磁盘增量 | 父层引用、加密校验、提交顺序及回收约束 |
| 按数据形态选择恢复路径 | 已认证文件直接私有映射；缺失页走原生 UFFD；小增量有界并行读取；区分缓存读取、解码和安装 | 避免完整物化、重复解码和逐页往返 | 本地明文缓存安全域、缺页延迟、源生命周期和内存预算 |

```mermaid
flowchart LR
  Goal["Efficient VM-isolated<br/>sandboxes"] --> Latency["Low startup latency"]
  Goal --> Memory["Low runtime memory"]
  Goal --> Storage["Compact durable state"]
  Latency --> Pool["Generic KVM slots<br/>Staged artifacts"]
  Latency --> Parallel["Remove duplicates<br/>Bounded parallel I/O"]
  Memory --> Shared["Shared controller<br/>Immutable indexes"]
  Memory --> Private["Read-only backing<br/>Private CoW pages"]
  Storage --> Sparse["Sparse deltas<br/>Retained disk parents"]
  Storage --> IO["Batched metadata writes<br/>On-demand redo reservation"]
  Guard["Authorization + durability<br/>Ownership barriers"] --- Goal
```

## 统一的优化思路

第一，**把可以复用的结果保留下来，而不是每次重新证明、重新生成、重新打开**。例如，同一次已认证制品读取的结果可以同时服务形状检查、恢复元数据和磁盘准备；已同步、从未写入的 CoW writer 可以转移所有权，避免领取时重新打开和扫描。

第二，**只共享不会被实例改写的状态**。共享索引、模板文件和宿主控制运行时；Guest 的私有写入、磁盘可写头、身份和连接仍按实例隔离。共享不等于让两个 VM 写同一个 RAM backing。

第三，**改变等待的位置和依赖关系，而不删除完成条件**。例如磁盘持久化可以与暂停状态下的设备恢复重叠，但释放 vCPU 前仍必须确认持久化成功。收到创建 API 的响应也不等于沙箱已经能执行命令。

第四，**先减少工作量，再考虑并行度**。先排除重复解密、丢弃后重读、逐条小写入等问题；剩下确实独立的 I/O 再用有界并行重叠。不能把缓存扩大或 GC 调参当作重复工作的修复。

## 基础机制与跨层优化

底层依赖 KVM、Linux CoW、userfaultfd、内容寻址、加密、稀疏文件和 Kuasar 的 Manifest/Store/Cache 体系。跨层优化集中在通用预备资源与有身份制品的解耦、已认证数据跨阶段复用，以及内存、磁盘和控制面固定成本的削减。

这些机制必须共同维持授权作用域、私有写入隔离、持久化顺序和资源所有权；单独优化一个组件时，需要检查是否增加了其他阶段的开销。

## 路径与适用条件

- 镜像创建、持久化快照恢复和运行中父沙箱派生使用不同的状态来源，不能互相替代。
- 暂停保存的完成边界是持久化完成；冻结内存或返回快照标识不代表保存已经完成。
- 通用池不意味着任意新镜像都无需准备。镜像导入、兼容模板与认证制品仍有成本；不兼容请求走普通路径。
- 直接 RAM fork 不需要完整 RAM 镜像；显式保存快照允许序列化内存，缓存也可能有展开表示。不同路径不能套用同一句“没有 memory.img”。
