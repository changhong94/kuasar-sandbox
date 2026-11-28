# 通用池与启动关键路径

[English](startup.md)

[返回总览](README_zh.md)

目标不是让“创建已受理”更早返回，而是让客户端更早收到真正执行命令的结果。相关实现见[源码地图 S2—S6](source-map_zh.md#s2)。

## 预创建 KVM/vCPU，而不是按镜像预运行 VM

恢复槽调用修改后的 Cloud Hypervisor `vmm.prepare`，预创建兼容形状的 KVM VM 和 vCPU。领取后，`vm.restore` 消费这组从未执行租户负载的对象，安装所选状态。这里省掉的是领取时的 KVM 创建和基础初始化，不是把业务解释器提前运行。

适用条件包括 CPU profile、设备与内存形状、恢复模式和制品兼容性。没有匹配资源就走普通路径。验证复用必须同时看 CH PID、准备回执和恢复日志；仅配置 `prepared_restore` 不足以证明命中，必要时跟踪 KVM 创建 ioctl。

### 通用性包括 OCI 配置语义

镜像导入与启动配置不能只对一个 Python 镜像成立。原生镜像配置投影保留 ENV、WORKDIR、USER、ENTRYPOINT 和 CMD 的合并语义；显式运行参数可以覆盖镜像默认值。用于空闲模板的 placeholder 不启动镜像业务程序，命令应由实际请求执行。

镜像模板目录的快速匹配有自己的限制；自定义环境、工作区等条件不匹配时保留普通创建路径，而不是静默忽略用户配置。这个兼容边界应与“多个镜像使用同一 VM 池”一起说明，源码见[镜像配置与目录选择](source-map_zh.md#s2)。

## 把可复用制品准备成一次性领取方案

| 阶段 | 做什么 | 为什么不能全部删去领取检查 |
| --- | --- | --- |
| 目录准备 | 验证镜像/模板、源版本和访问凭据；建立来源与配置绑定 | 后续请求可能属于其他租户或已撤销授权 |
| 槽位准备 | 读取认证制品、解析拓扑、准备配置重写、创建空的持久磁盘分支 | 一份材料可能对应多个目录，不能误选 |
| 槽位就绪前 | 同步文件与目录；保留打开的 writer 和只读源；发布可领取状态 | 不能把未持久化空分支交给用户 |
| 领取 | 验证身份、内容/版本、设备图和一次性消费；持久化归属 | 旧准备结果不等于永久授权 |
| 恢复 | 转移打开的后端与材料，完成剩余恢复屏障 | 不能让未完成的异步任务脱离实例生命周期 |

配置文件不能只比较 inode、大小或 mtime：领取仍核对关键字节及版本，拒绝同大小篡改和源替换。成功路径复用的是已经完成的计算和打开的资源，不是绕过认证。

## 直接消除的重复工作

- 同一次认证缓存读取产出形状信息、来源版本和恢复材料，避免每个消费者各读、各解密一次。
- 传递已打开的空 CoW writer，避免领取时重复打开与恢复扫描；失败时按所有权关闭。
- 保留已验证的内存/磁盘来源及引用解析结果，避免跨 RPC 后丢弃再构造。
- `Sandbox E` 来源提示只对能安全复用作用域的 Bundle 提前读取。旧非 Bundle 路径不再先解密一遍、随后因认证作用域不同而丢弃重读。
- 专属预创建 VM 的同步 `vm.restore(resume=false)` 回执已经证明恢复到暂停状态，不再为同一事实重复轮询 `vm.info`；其他恢复路径仍保留所需确认。

最后一项的前提是独占槽位、匹配请求和可信回执。不能把它推广为所有异步 API 都不需要确认。

## 并行必须服从依赖

```mermaid
flowchart TB
  A["Admit and bind request"] --> B["Validate staged material"]
  B --> D["Disk retention and persistence"]
  B --> V["Restore KVM and devices: paused"]
  D --> J["Join before vCPU release"]
  V --> J
  J --> S["Submit complete vm.resume request"]
  S --> H["Guest connection and identity ACK"]
  S --> R["Wait for resume response"]
  H --> F["Join required results"]
  R --> F
  F --> E["Envd init / MUX / route readiness"]
  E --> C["Publish running state"]
```

磁盘保留和持久化可以与 VM 的暂停态恢复重叠，但 `resumeAndConnect` 会先等待持久化成功，再提交完整的 resume 请求。之后重叠的是 resume 回执等待与 Guest 建连，而不是在恢复请求尚未提交时盲目建连。

任一路失败，要取消并 join 另一条路径，关闭连接，禁止发布成功。把阻塞移动到后台但遗漏 join，不属于有效优化。

## Guest 连接与首次命令

恢复 Guest 后仍需完成身份更新、必要网络清理、MUX 和 Envd 初始化。不能把整个阶段简单视作“vsock 建连”，其中还可能有首次访问快照数据的缺页、服务初始化和控制面状态等待。

已实现的缩短方式包括：

- 在支持的 Guest ABI 与配置下，通过既有恢复握手携带 Envd 初始化，由 Guest 内执行 `/init`；只有实际成功后才确认。旧快照不支持时回退原初始化路径。
- 对原始转发连接保留有界备用 transport；备用连接没有用户请求或解释器执行，暂停、取消和代际变化仍使旧连接失效。
- 减少共享宿主控制流程中的进程启动和串行 RPC，正确传播授权与运行身份。

这些技术只减少初始化/传输开销，不消除 Python、Node.js、Ruby 自身的启动成本，也不通过提前执行解释器制造结果。

## 补槽与突发创建

64 个预备槽表示准备库存，不是最多运行 64 个实例。领取后运行实例转入独立所有权；库存出现缺口时立即调度补槽，不设置人为的一秒冷却。

```mermaid
stateDiagram-v2
  state Split <<fork>>
  [*] --> Preparing
  Preparing --> ReadySlot: Required preparation completed
  ReadySlot --> Claimed: Durable one-shot assignment
  Claimed --> Split
  Split --> ActiveSandbox: Restore and readiness barriers
  Split --> RefillQueued: Reserve vacancy
  RefillQueued --> Preparing: Worker available
  ActiveSandbox --> Deleted: Independent teardown
  Preparing --> Failed: Preparation failure
  Claimed --> Failed: Restore failure
  Failed --> RefillQueued: Cleanup completed
```

图中的“运行实例”和“补槽任务”是领取后分离的两条生命周期。实际补槽仍会受 worker、CPU、磁盘、内存与准入预算限制；“无固定延迟”不代表无限并发。

增加并发数不一定更快：同时准备会竞争认证读取、同步 I/O、调度和共享控制器。当前正式池口径是 64 槽、8 路准备/补槽；优化必须同时观察整池时间、单槽尾部和 256 请求全完成时间。

共享监听器还存在一个重要完成条件：进程已启动不等于 Unix socket 已可连接。采用明确的 listener-ready 通知后，避免将 `ENOENT`、重试和注册堆积当作正常准备开销。

## 成本与进一步研究

快路径需要支付目录准备、缓存构建、打开的磁盘分支和预备槽成本。多目录材料会增加 FD 与空间；应记录目录数、命中率和回退率，而不只展示热启动延迟。

可继续做的消融：关闭 KVM 复用、关闭准备材料复用、关闭有依赖约束的重叠，各自比较请求到 Ready/print、准备成本与总内存。只能将单独控制的差异归因于某项机制。
