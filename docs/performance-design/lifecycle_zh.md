# 安全屏障、生命周期与运行中派生

[English](lifecycle.md)

[返回总览](README_zh.md)

快路径必须明确区分资源准备、请求接受、运行时完成和用户工作完成，并在状态转移时保持授权、持久化与所有权约束。实现入口见[源码地图 S18—S20](source-map_zh.md#s18)。

## 生命周期的三个层次

| 层次 | 代表状态或对象 | 可以承诺什么 |
| --- | --- | --- |
| 控制面接受 | 实例 ID、starting、持久化分配与路由 | 请求被接受并有可追踪归属 |
| Runtime 完成 | 磁盘提交、VM 恢复、Guest ACK、必要初始化 | 对应恢复步骤完成，可进入可用状态发布 |
| 用户工作完成 | 实际命令结果、文件同步、应用健康检查 | 仅承诺这个工作负载实际完成 |

SQLite 承担控制状态的持久化职责。预创建文件或并行 I/O 可以减少等待，但实例权威状态必须经过持久化提交，状态发布仍受完成顺序和最终屏障约束。

## 授权结果可以复用，但不能脱离作用域

槽位材料绑定确切来源、凭据作用域、配置、文件版本与设备图，领取是一次性消费。共享控制器收到的是受约束的能力，不应通过用户提供的任意路径或 PID 操纵宿主资源。

只读文件能力与实际内容校验共同约束本地快路径；密钥不交给 Guest 或不需要它的 VMM。缓存缺失或源变化要回退/拒绝，不能跳过校验来保住延迟。

## 运行中父沙箱直接 fork

这是与预备模板恢复不同的能力。当前 `native-private` 继承实际运行状态，用宿主私有 RAM 的 CoW 实现父子写隔离；父 VM 保留已有 KVM 对象，子 VM 建立独立的 KVM/设备状态。

```mermaid
sequenceDiagram
  participant H as Host control
  participant P as Parent VM
  participant D as Disk owners
  participant F as Single-threaded VMM fork point
  participant C as Child VM
  H->>P: Drain execution and quiesce guest
  H->>D: Pause, drain and commit checkpoint
  H->>P: Pause vCPUs and freeze device state
  P->>F: Stop and join required host workers
  F->>F: Verify safe thread and resource state
  F->>C: Host fork with inherited private RAM
  F-->>P: Retain parent KVM and rebuild required workers
  C->>C: Create independent KVM and restore devices
  D-->>C: Bind independent persistent disk head
  H->>P: Reattach and resume parent
  H->>C: Renew identity and resume child
  C-->>H: Guest and transport ACKs
  H-->>H: Publish completion after required joins
```

图表示依赖关系，不保证所有实现操作严格按图上的串行位置执行。父暂停应测量 pause ACK 到 resume ACK；不能以 fork API 返回时间或某个 KVM 内部调用替代。

### 为什么不能直接对普通多线程 VMM 调用 fork

宿主其他线程可能持有锁、分配器状态或正在写 Guest RAM。子进程只保留调用线程，会继承无法完成的锁状态；外部 vhost-user 通过共享映射写内存，也不会自动服从匿名私有 RAM 的 CoW。

当前直接私有 RAM 路径使必要的 Guest 内存写入者受 VMM 的安全屏障约束；磁盘后端通过有界磁盘偏移读写/flush 协议工作，不靠外部进程直接写共享 Guest RAM。fork 前停止并 join 相关线程、验证安全状态；fork 后分别重建需要的线程、FD 与设备连接。

尚在按需恢复的实例要派生时，必须先满足对应剩余页和 handler 收敛要求，再进入安全 fork 边界。这部分成本属于请求，不能隐藏到计时之外。

### CoW 不等于所有状态自动隔离

宿主页表的私有写入隔离不能替代磁盘分支、网络身份、Guest 熵状态和连接处理。子 VM 必须拥有自己的 API/serial/vsock 路径和身份；进程中复制来的应用 PRNG 状态也不会因为宿主注入新熵而自动全部变化。

## 网络身份与连接隔离

子实例拥有独占 TAP/provider lease、MAC 和对应网络配置。身份更新完成前，门控阻止继承状态产生不应出现的网络流量。Guest ACK 与所需 MUX/初始化完成后才释放相应边界。

运行中父实例派生时，子侧继承的外部 TCP 连接不能继续假扮父侧连接；清理和确认必须在子侧完成，父侧连接不受影响。不能把固定模板中“没有已建立连接”的假设强加给任意运行中父实例；Envd 的监听状态也必须按真实 Guest ABI 处理。

不影响本地命令的外部网络工作可按依赖关系提前或并行；必需的身份更新和网络隔离仍属于 Ready 的前置条件。

## 所有权让取消、删除和回收有边界

```mermaid
flowchart TB
  Lease["Instance lease / authenticated run identity"] --> VM["VM + pidfd / reaper ownership"]
  Lease --> Net["Exclusive network capability"]
  Lease --> Disk["Private writer + checkpoint pins"]
  Lease --> Source["Read-only source and cache leases"]
  Lease --> Jobs["Owned async tasks"]
  Stop["Cancel / delete"] --> Join["Cancel and join jobs"]
  Join --> Close["Close instance resources"]
  Close --> Release["Release pins and leases"]
  Release --> GC["Reclaim only unreferenced data"]
```

子进程使用经验证的 pidfd/所有权交接，避免只凭可复用的数字 PID 删除其他进程。领取失败关闭未转移资源；已成功转移的资源只能由新所有者清理。异步恢复、持久化和连接任务都要在退出前收敛。

删除父实例不能使子实例仍依赖的不可变数据失效。反过来，删除子实例也不能回收父实例的磁盘或网络。应测试两种删除顺序、父目录移除后子实例读取，以及连续派生后的 FD 与存储回收。

## 崩溃恢复的准确承诺

可从已经完成持久化的快照恢复进程/文件状态，不等于宿主掉电时自动保留未快照的 RAM。缓存可以重建；已确认提交的制品和状态必须能通过正常恢复路径重新验证。

真实 Guest 验证、嵌套宿主重启和文件/SQLite FULL 写入能覆盖一部分生命周期问题，但不能代替物理设备断电一致性验证。
