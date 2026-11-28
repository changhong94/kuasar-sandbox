# 源码地图

[English](source-map.md)

[返回总览](README_zh.md)

以下按机制列出实现入口和测试，源码链接相对于本文件，打开工作区中的当前代码；对应版本记录见下表和 `source-lock.json`。

## 组件版本

完整提交见 [source-lock.json](source-lock.json)。跨仓链接依赖现有多仓目录布局，适用于本地工作区；GitHub 的单仓页面不能自动跨仓解析这些路径。

| 仓库 | 提交 | 角色 |
| --- | --- | --- |
| `kuasar-sandbox` | `39fdcee409f2` | 平台集成与文档 |
| `sandboxer` | `3d5628d18aaf` | VM 运行时与资源 |
| `orchestrator` | `f33771c60989` | 控制面与资源池 |
| `accelerator` | `50af8bb941eb` | 制品、存储与缓存 |
| `guest-runtime` | `296f7763e1ce` | Guest 交付 |
| `connector` | `6b48c8f450da` | 网络能力 |
| `cloud-hypervisor` | `f1825a2d10af` | KVM 与设备恢复 |

<a id="s1"></a>
## S1：系统边界与上游基础

控制、运行时和数据访问的职责边界，以及制品身份与稀疏表示。

- [kuasar-sandbox/docs/architecture_zh.md](../architecture_zh.md)：跨组件职责。
- [sandboxer/docs/runtime_zh.md](../../../sandboxer/docs/runtime_zh.md)：Runtime 与捕获/恢复边界。
- [accelerator/docs/artifacts_zh.md](../../../accelerator/docs/artifacts_zh.md)：制品、身份与稀疏表示。

<a id="s2"></a>
## S2：镜像目录与通用恢复池

区分镜像模板材料、恢复槽、普通冷创建和运行中父实例派生。

- [orchestrator/scripts/image-template/prepare.py](../../../orchestrator/scripts/image-template/prepare.py)：镜像模板准备与首次缓存准备。
- [orchestrator/internal/orch/image_template.go](../../../orchestrator/internal/orch/image_template.go)：目录选择与兼容条件。
- [sandboxer/pkg/sandbox/imageconf.go](../../../sandboxer/pkg/sandbox/imageconf.go)：OCI 配置合并与 placeholder 语义。
- [orchestrator/cmd/node-ctl/prepared_vm.go](../../../orchestrator/cmd/node-ctl/prepared_vm.go)：准备、交接与生命周期。

<a id="s3"></a>
## S3：KVM 与 vCPU 复用

预创建 VM profile；恢复专属槽和保留父 VM 是不同复用途径。

- [cloud-hypervisor/vmm/src/lib.rs](../../../../cloud-hypervisor/vmm/src/lib.rs)：vmm_prepare 与 vm_restore。
- [cloud-hypervisor/vmm/src/vm.rs](../../../../cloud-hypervisor/vmm/src/vm.rs)：new_with_inherited_memory 与复用对象。
- [sandboxer/pkg/sandbox/prepared_restore.go](../../../sandboxer/pkg/sandbox/prepared_restore.go)：预创建 CH holder。

<a id="s4"></a>
## S4：一次性恢复方案与制品交接

保留源认证、绑定、一次性消费和清理，而不是把校验从请求路径全部删除。

- [orchestrator/internal/taskartifact/slot_material.go](../../../orchestrator/internal/taskartifact/slot_material.go)：PrepareSlot 与 Claim。
- [sandboxer/pkg/restore/slot_plan.go](../../../sandboxer/pkg/restore/slot_plan.go)：准备的恢复方案。
- [sandboxer/pkg/restore/slot_receipt.go](../../../sandboxer/pkg/restore/slot_receipt.go)：准备回执与形状绑定。
- [sandboxer/pkg/restore/prepared_disks.go](../../../sandboxer/pkg/restore/prepared_disks.go)：打开的磁盘后端转移。

<a id="s5"></a>
## S5：并行恢复及连接确认

先满足持久化，再提交 resume；回执等待与建连重叠，失败必须收敛。

- [sandboxer/pkg/restore/persistence_barrier.go](../../../sandboxer/pkg/restore/persistence_barrier.go)：beginPersistence 与恢复前 join。
- [sandboxer/pkg/restore/resume_connect.go](../../../sandboxer/pkg/restore/resume_connect.go)：resumeAndConnect。
- [sandboxer/pkg/restore/envd_init.go](../../../sandboxer/pkg/restore/envd_init.go)：恢复初始化。
- [sandboxer/pkg/restore/resume_connect_test.go](../../../sandboxer/pkg/restore/resume_connect_test.go)：次序、取消与错误处理测试。

<a id="s6"></a>
## S6：池调度与监听器就绪

库存与运行容量分开，真实可连接状态必须明确通知。

- [orchestrator/internal/orch/runpool.go](../../../orchestrator/internal/orch/runpool.go)：池状态与调度。
- [orchestrator/cmd/node-ctl/shared_listener.go](../../../orchestrator/cmd/node-ctl/shared_listener.go)：共享 listener 生命周期。
- [orchestrator/deploy/shared-vm-controller.service](../../../orchestrator/deploy/shared-vm-controller.service)：共享服务启动就绪契约。

<a id="s7"></a>
## S7：共享宿主控制器

减少每实例 Go 运行时；实例身份、cgroup 和资源所有权仍独立。

- [orchestrator/cmd/node-ctl/shared_run.go](../../../orchestrator/cmd/node-ctl/shared_run.go)：共享运行请求与能力所有权。
- [orchestrator/cmd/node-ctl/shared_controller.go](../../../orchestrator/cmd/node-ctl/shared_controller.go)：共享 holder 交接。
- [sandboxer/app/ctl/embedded.go](../../../sandboxer/app/ctl/embedded.go)：嵌入式实例执行入口。
- [orchestrator/cmd/node-ctl/shared_recovery_test.go](../../../orchestrator/cmd/node-ctl/shared_recovery_test.go)：恢复与生命周期测试。

<a id="s8"></a>
## S8：共享不可变索引与按需位图

只读共享不包括实例可写位图。

- [accelerator/pkg/immutableindex/cache_linux.go](../../../accelerator/pkg/immutableindex/cache_linux.go)：预算、认证、只读映射与淘汰。
- [accelerator/pkg/immutableindex/README.md](../../../accelerator/pkg/immutableindex/README.md)：缓存作用域与占用解释。
- [sandboxer/pkg/diffstore/single_presence.go](../../../sandboxer/pkg/diffstore/single_presence.go)：presence 数据结构。
- [sandboxer/pkg/diffstore/bitmap_lazy_test.go](../../../sandboxer/pkg/diffstore/bitmap_lazy_test.go)：按需位图测试。

<a id="s9"></a>
## S9：模板内存缓存与重复驻留

原始快照是权威来源；可选的展开缓存有预算和活跃租约。

- [sandboxer/pkg/restore/template_memory.go](../../../sandboxer/pkg/restore/template_memory.go)：只读稀疏 RAM 缓存与租约。
- [sandboxer/pkg/restore/packed_source_cache.go](../../../sandboxer/pkg/restore/packed_source_cache.go)：打包源页缓存回收提示。
- [sandboxer/pkg/restore/template_residency.go](../../../sandboxer/pkg/restore/template_residency.go)：驻留观察、有界预读与退出回收。
- [sandboxer/pkg/restore/template_compare.go](../../../sandboxer/pkg/restore/template_compare.go)：复用认证基线和文件能力。

<a id="s10"></a>
## S10：磁盘父层与 checkpoint

保留不可变载体及 pin，不共享活跃可写头。

- [sandboxer/pkg/artifact/checkpoint_link.go](../../../sandboxer/pkg/artifact/checkpoint_link.go)：不可变载体保留。
- [sandboxer/pkg/artifact/checkpoint_materialize.go](../../../sandboxer/pkg/artifact/checkpoint_materialize.go)：磁盘重建与回退。
- [sandboxer/pkg/diffstore/durable_flush.go](../../../sandboxer/pkg/diffstore/durable_flush.go)：持久化 flush。
- [sandboxer/pkg/artifact/checkpoint_pin_release_test.go](../../../sandboxer/pkg/artifact/checkpoint_pin_release_test.go)：pin 生命周期测试。

<a id="s11"></a>
## S11：事务写放大与 redo 预留

事务内合并工作，不减少持久化屏障。

- [sandboxer/pkg/diffstore/internal/versioned/transaction.go](../../../sandboxer/pkg/diffstore/internal/versioned/transaction.go)：事务写入、redo、reserveRedo。
- [sandboxer/pkg/diffstore/internal/versioned/bitmap.go](../../../sandboxer/pkg/diffstore/internal/versioned/bitmap.go)：位图批量修改。
- [sandboxer/pkg/diffstore/internal/versioned/tree.go](../../../sandboxer/pkg/diffstore/internal/versioned/tree.go)：事务树结构更新。
- [sandboxer/pkg/diffstore/internal/versioned/direct_linux.go](../../../sandboxer/pkg/diffstore/internal/versioned/direct_linux.go)：底层写入契约。

<a id="s12"></a>
## S12：快照捕获与配置的持久化目标

一致状态捕获、内存增量表示和配置选定的持久化目标。

- [sandboxer/pkg/snapshot/take.go](../../../sandboxer/pkg/snapshot/take.go)：一致状态与 S/E 生成。
- [sandboxer/pkg/snapshot/memory_delta.go](../../../sandboxer/pkg/snapshot/memory_delta.go)：CompareFrozenMemory。
- [sandboxer/pkg/snapshot/sink.go](../../../sandboxer/pkg/snapshot/sink.go)：制品 sink。
- [sandboxer/pkg/snapshot/writeback.go](../../../sandboxer/pkg/snapshot/writeback.go)：写回提示与最终同步边界。
- [orchestrator/internal/orch/snapshot_runtime.go](../../../orchestrator/internal/orch/snapshot_runtime.go)：快照运行配置。

<a id="s13"></a>
## S13：小零区间合并与 chunk 稳定性

桥接只改变已知零的编码布局；短读取不能改变 CDC 内容边界。

- [sandboxer/pkg/snapshot/released_memory.go](../../../sandboxer/pkg/snapshot/released_memory.go)：64 KiB 区间、4 MiB 总预算。
- [sandboxer/pkg/snapshot/private_chunk_layout_test.go](../../../sandboxer/pkg/snapshot/private_chunk_layout_test.go)：逻辑字节等价及预算测试。
- [accelerator/pkg/manifest/chunker](../../../accelerator/pkg/manifest/chunker)：分块实现目录。

<a id="s14"></a>
## S14：本地文件能力与私有映射

最终分层源可暴露认证只读文件范围；缺失的新层不能被父层替代。

- [sandboxer/pkg/restore/private_local.go](../../../sandboxer/pkg/restore/private_local.go)：planPrivateLocal 与 FD 交接。
- [sandboxer/pkg/restore/private_pager.go](../../../sandboxer/pkg/restore/private_pager.go)：恢复形态选择与协议。
- [cloud-hypervisor/vmm/src/memory_manager.rs](../../../../cloud-hypervisor/vmm/src/memory_manager.rs)：私有映射、增量安装和缺页注册。
- [sandboxer/pkg/restore/private_local_test.go](../../../sandboxer/pkg/restore/private_local_test.go)：分层/范围验证测试。

<a id="s15"></a>
## S15：原生 UFFD 与 chunk 读取

保留 urgent、chunk window、生命周期和安装正确性。

- [sandboxer/pkg/restore/private_native_uffd.go](../../../sandboxer/pkg/restore/private_native_uffd.go)：私有内存接入原生 handler。
- [sandboxer/pkg/uffd/fault.go](../../../sandboxer/pkg/uffd/fault.go)：缺页与安装路径。
- [sandboxer/pkg/uffd/source_stream.go](../../../sandboxer/pkg/uffd/source_stream.go)：源读取窗口。
- [accelerator/pkg/manifest/fetch/chunk_window.go](../../../accelerator/pkg/manifest/fetch/chunk_window.go)：chunk-window 能力。

<a id="s16"></a>
## S16：有界并行小增量

4 worker 复用一个 64 KiB payload buffer，按 wire 顺序发布并 join。

- [sandboxer/pkg/restore/private_delta.go](../../../sandboxer/pkg/restore/private_delta.go)：writePrivateDelta。
- [sandboxer/pkg/restore/private_delta_test.go](../../../sandboxer/pkg/restore/private_delta_test.go)：并发、顺序、错误与边界测试。
- [accelerator/pkg/manifest/fetch/fault_trace.go](../../../accelerator/pkg/manifest/fetch/fault_trace.go)：认证读取时序记录。

<a id="s17"></a>
## S17：重复来源读取与可观测性

先判断是否能够复用，区分读取等待、解码与页面安装。

- [sandboxer/pkg/restore/source_hint.go](../../../sandboxer/pkg/restore/source_hint.go)：仅复用作用域正确的 Bundle 来源。
- [sandboxer/pkg/restore/source_hint_test.go](../../../sandboxer/pkg/restore/source_hint_test.go)：来源提示测试。
- [sandboxer/pkg/uffd/fault_timeline.go](../../../sandboxer/pkg/uffd/fault_timeline.go)：缺页阶段时间线。
- [orchestrator/internal/store/store.go](../../../orchestrator/internal/store/store.go)：控制状态持久化与认证查找时序。

<a id="s18"></a>
## S18：运行中父实例直接派生

继承私有 RAM 与父 KVM 保留；不能替换为模板恢复。

- [sandboxer/pkg/runtime/native_fork.go](../../../sandboxer/pkg/runtime/native_fork.go)：ForkNative。
- [cloud-hypervisor/vmm/src/fork.rs](../../../../cloud-hypervisor/vmm/src/fork.rs)：安全宿主 fork 与父子重建。
- [sandboxer/pkg/sandbox/private_ram.go](../../../sandboxer/pkg/sandbox/private_ram.go)：私有 RAM 模式。
- [sandboxer/pkg/runtime/private_ram_kvm_test.go](../../../sandboxer/pkg/runtime/private_ram_kvm_test.go)：KVM/私有 RAM 验证。

<a id="s19"></a>
## S19：网络隔离与子进程所有权

独立能力、Guest 身份 ACK、pidfd 与有界清理。

- [sandboxer/pkg/restore/fork_network.go](../../../sandboxer/pkg/restore/fork_network.go)：恢复身份和网络隔离。
- [sandboxer/pkg/tapfd/fork_gate.go](../../../sandboxer/pkg/tapfd/fork_gate.go)：TAP 门控。
- [sandboxer/pkg/sandbox/inherited_process.go](../../../sandboxer/pkg/sandbox/inherited_process.go)：子进程所有权。
- [sandboxer/pkg/sandbox/inherited_handoff.go](../../../sandboxer/pkg/sandbox/inherited_handoff.go)：继承 VM 交接。

<a id="s20"></a>
## S20：Ready 与状态发布

恢复结果、持久化和初始化共同约束可用状态发布。

- [orchestrator/internal/orch/readiness.go](../../../orchestrator/internal/orch/readiness.go)：系统可用状态发布。
- [sandboxer/pkg/restore/readiness_test.go](../../../sandboxer/pkg/restore/readiness_test.go)：恢复就绪验证。
- [sandboxer/app/ctl/readiness.go](../../../sandboxer/app/ctl/readiness.go)：CLI/运行控制完成边界。
- [kuasar-sandbox/docs/performance_zh.md](../performance_zh.md)：平台测量方法。
