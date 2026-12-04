[English](README.md) | [简体中文](README_zh.md)

# VM 沙箱恢复：性能归因、复用边界与论文证据

## 当前HPDC 2027工作

[HPDC工作入口](hpdc27/README_zh.md)：已选择工具、数据与运行经验类别；贡献证据矩阵、提纲、最小补测计划和本地版本清单。

## 论文标题与投稿安排

[RESTO标题与HPDC → IC2E投稿计划](resto-publication-plan_zh.md)：暂定标题、两个实践类别、截止与通知日期、不重叠投稿顺序及源码发布方案。

## 系统研究主线（2026-12-02）

[通用槽、共享模板与快照差异](slots-template-delta-research_zh.md)：归档候选系统贡献、SnapFaaS比较边界、当前证据与缺口，以及后续公平对照实验。结论仍待写论文时评估，不将组合技术直接宣称为首创。该文末尾汇总最近的模板和驻留提示实验。

## 前期材料复用研究判断

后续[形状缓存与内存复核](staging-refinement_zh.md)已完成：6组各50次启动、8组各320次持续循环。新增标量校验缓存未显示稳定端到端收益，已撤回；下述有效集成保留。固定8运行实例/64预备槽未显示稳定额外常驻内存，但不据此声称瞬时峰值保证。

已将有效路径接入默认实现，并在113完成同预算验证。单候选与当前默认版各50次基本持平；多候选相对前一轮E-proof实验版明显加快，持续负载的RAM准备等待与重复设备状态内存已改善。默认版8候选准备失败、32候选准备成本增加及峰值采样波动均保留。H/R仍不是已证明的新机制。

## 先读这三份

1. [已保留的集成验证](staging-integration_zh.md)：默认路径接入、RAM等待与内存归因、串行及持续测量。
2. [贡献判断](contribution-reassessment_zh.md)：普通工程优化、实证发现与下一步强基线。
3. [本轮预注册](research-plan_zh.md)：保留原计划，并标注实际范围和偏差。

## 机制与已有实验

| 文档 | 用途 |
|---|---|
| [一次性材料交接](handoff_zh.md) | 私有writer、来源身份、采用与持久化边界；不是capability协议 |
| [认证结果复用](authenticated-reuse_zh.md) | 元数据、reader、数据表示，及必须保留的校验 |
| [相关工作](related-work_zh.md) | 通用池、状态复用、安全缓存等已有技术，及新颖性边界 |
| [最初H/R四组](ablation-results_zh.md) | 工程消融、独立开关、读取/解码和正常路径隔离 |
| [仪表校准](calibration-and-read-attribution_zh.md) | 无计数H/R主数字及调用栈归因，避免日志扰动误判 |
| [持久化作用域实验](dependency-scope_zh.md) | 前一轮依赖证明重开归因，不能与本轮样本合并 |
| [EROFS复用](erofs-reader-reuse_zh.md) | 去掉准备阶段重复操作，但启动收益很小 |
| [Result-only B/D](result-reader-ablation_zh.md) | 历史接口层对照；不能替代完整C强基线 |
| [源码审计](source-audit.json)、[验证](verification.json)、[文献](references.json) | 固定版本、测试范围和来源 |
| [本次判断依据](experiments/20261129-dependency-scope/paired-decision.json) | 关联C/D统计、当前代码观察和下一步决策 |


各批次条件、计数开关和基线不同，不合并样本，不把产品排名归因给 H/R，不把 PSS 当成全宿主物理内存。原始失败和负面结果保留。


最新32候选准备试验：[results](preparation32_zh.md). 保留约15%的CPU收益；完整准备延迟未解决，I/O试验撤回。

- [持续领取 RAM 长尾复核](ram-tail-recheck_zh.md)

- [Python Ready三轮尝试与历史对齐](python-ready-three-rounds_zh.md)

- [按候选共享配置材料的领取复用](ready-shared-materials_zh.md)

- [不可变路径与磁盘描述的候选复用](ready-path-materials_zh.md)

- [Ready闭合时间线与剩余差异](ready-critical-path_zh.md)

- [私有磁盘校验汇合](ready-bind-stages_zh.md)

- [Ready剩余差距与PSS复核](ready-memory-trace_zh.md)

- [相对原始镜像内存模板保存差异](image-baseline-save_zh.md)

- [镜像基线差异保存：local与remote接入及小范围回退检查](image-baseline-local-remote_zh.md)

- [local Ready：release口径与合批接收](local-ready-release-scatter_zh.md)

- [Remote 恢复约 719 ms 等待：TSC 恢复错误与对照验证](restore-719ms-investigation_zh.md)

- [旧版memlink与fork2活进程恢复对照](memlink-live-ram-comparison_zh.md)

- [Remote差异填充与首次exec：读取链路优化](remote-delta-exec-read-optimization_zh.md)

- [108同机活进程恢复：共享模板、原UFFD与Kuasar off/UFFD](live-state-fourway-108_zh.md)

- [共享模板恢复确认与首次输出：108分阶段诊断](guest-confirm-tail-108_zh.md)

- [Guest内部恢复确认与未解决长尾：108](guest-internal-108_zh.md)

- [同一guest、模板和快照的RPC开关对照](guest-switch-108_zh.md)

- [ACK等待期间宿主CPU与guest事件：gRPC缓冲区放大及受控修复](ack-cpu-108_zh.md)

- [ACK CPU长尾：同样本调用栈、guest阶段与执行频率](ack-tail-frequency-108_zh.md)

- [Ready到Python print：execve、动态加载、初始化与存储读取](python-exec-phases-108_zh.md)

- [密文装载与 KVM、guest 恢复重叠](prefill-overlap-108_zh.md)

- [无编译干扰交错重测](prefill-overlap-clean-108_zh.md)

- [模板绑定与差异恢复：四种实际尝试](template-delta-opt-108_zh.md)

- [镜像与快照 Ready 前补页、读取与解码实测](ready-page-audit-108_zh.md)

- [remote 取页成本分解与提前认证对照](remote-page-cost-opt-108_zh.md)

- [Guest恢复确认：可选阶段日志、两项优化对照及保留判断](guest-restore-stages-108_zh.md)

- [执行器交接与供页等待：分项、实际优化与内存归因](executor-handoff-and-page-wait-108_zh.md)
