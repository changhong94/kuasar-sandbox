# HPDC论文骨架

暂定11页正文，以下是内容预算，不是强制页数。

1. **Introduction（1.5页）**：并行代码执行面临的启动、密度及状态保存成本；RESTO提供的可用能力；贡献与HPDC关联。不给未经审计的领先比例，不把使用量写成事实。
2. **Workload and Requirements（1页）**：短任务、并发突发、有状态恢复；认证、owner、CoW及持久化语义；Ready与print定义；不预执行解释器。
3. **Architecture（2页）**：通用执行槽、共享基础模板、私有差异的所有权及绑定；镜像与local/remote恢复；模板预算和回收。图内英文。
4. **Implementation and Engineering Lessons（2页）**：依赖作用域与跨阶段资源归属；安全交接、异步发布和接管；准备/请求的成本转移；哪些尝试撤回及原因。只描述当前有效代码，不堆微优化清单。
5. **Evaluation（3.5页）**：统一方法；公开产品对照；固定预算并发任务；模板/快照规模与回收；机制强对照；准备成本；正确性和失败行为。内存与存储分别记账，展示不利条件。
6. **Related Work, Limitations and Conclusion（1页）**：SnapFaaS等base/delta先例；本工具能力边界；机器环境敏感性；有限采用与评估覆盖；总结可迁移的工程认识。

## 待证明的三项贡献表述

- 一套可复现的VM隔离执行工具，在同一实现中支持通用槽复用、共享模板及具体快照状态恢复。
- 在统一预算和正确性边界下，对启动、运行时内存、持久化空间及并发任务效果进行系统评估。
- 从生命周期、资源归属和完整时间线中得到可推广的工程经验，明确准备优化何时改善请求、何时仅移动成本。

以上是写作目标，不是实验已经全部成立的结论。若只能证明其中一部分，缩小贡献，不补造创新或采用事实。

## 计划图表

- Figure 1: Architecture and Ownership（槽/模板/差异、绑定和回收）
- Figure 2: Request and Preparation Timeline（含异步持久化边界）
- Figure 3: Latency–Memory Trade-off（相同预算）
- Figure 4: Concurrent Workload Completion and Throughput
- Figure 5: Snapshot Scaling and Physical Storage（local/remote）
- Table 1: Configuration and Measurement Boundaries
- Table 2: End-to-End Comparison and Preparation Cost
- Table 3: Correctness, Failure Handling and Limitations
