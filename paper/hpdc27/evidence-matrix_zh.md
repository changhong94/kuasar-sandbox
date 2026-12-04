# 贡献—证据矩阵（初审）

状态含义：历史支持=已有报告及线索，未完成原始数据和当前版本复核；待补=正式论文仍需证据。没有仅凭聊天确认的数字。

|候选贡献/洞见|实现/证据入口|现有支持|缺口与处理|
|---|---|---|---|
|通用执行资源与候选状态解耦|[槽与私有层](../slot-bound-lifecycle_zh.md)、[集成验证](../staging-integration_zh.md)|1/8/32候选、64槽、资源和持续领取历史实验|当前默认是否保留全部有效路径；候选是否真正不同；核对原始样本后决定复用|
|共享镜像模板支持具体快照恢复|[镜像基准保存](../image-baseline-save_zh.md)、[local/remote](../image-baseline-local-remote_zh.md)、[扩展验证](../imagebase-expanded-113_zh.md)|共享基础与差异恢复的实现及隔离记录|最终版本local/remote同源状态；不能沿用较早“多代未接通”判断而不核对后续实现|
|模板准备是产品流程而非bench专用捷径|[产品API准备](../product-template-api-108_zh.md)|缺模板首次请求、预算、正式50次记录|复核源码默认与发布构建；分别报告首次准备、热路径和淘汰后重建|
|复用必须覆盖完整生命周期|[完整缓存强对照](../full-metadata-ablation_zh.md)、[依赖作用域](../dependency-scope_zh.md)、[贡献重评](../contribution-reassessment_zh.md)|减少重复读取不必然改善请求路径；作用域不一致会重新打开依赖|不包装新认证协议；提炼跨阶段成本归属的工程洞见|
|异步持久化与恢复接管|[异步正确性](../async-startup-durability-108_zh.md)、[无注入默认对照](../async-startup-default-108_zh.md)|故障处理、同步/异步受控对照|明确Ready与持久化完成区别；无注入收益小，不外推注入结果；各对照产品确认语义|
|端到端效果应优于局部计数|[reader归因](../calibration-and-read-attribution_zh.md)、[最终时间线](../ready-full-timeline-113_zh.md)|66次读取消除不等于启动提速；精简消息收益不稳定已撤回|用作方法与负面经验，不算保留优化或新功能|
|整体性能与成本|本地fork2-current-full-113的audit、原始结果及source-commits；需逐项核对|存在多轮三语言及资源/存储报告|跨机器、模板、代码、同步语义的结果不能拼接；尚未选定最终外部对照批次|
|对并行任务的实际价值|256同时创建及持续补槽历史数据；RL评分记录待核实|工程任务背景和局部使用事件|需要公开可重放真实任务集、批次完成/吞吐/成功率；未确认长期生产采用|
|存储空间节省|local/remote快照报告与原始物理空间记录待审计|已有差异/重复内容测量|区分逻辑大小、物理分配、缓存；共享基础单列；不把压缩去重直接当新机制|

## 源码映射的当前程度

本轮直接定位orchestrator/internal/orch/image_template_prepare.go的ensureImageTemplate，以及image_template.go的selectImageTemplateContext。其余机制的文件级引用先复用历史报告，待与source-inventory.json中的当前版本核实后写入正文；不能将历史文件行号视为已验证当前行号。

## 论文数值准入

每个表格行必须具备：代码/二进制hash、guest与镜像digest、模板/快照身份、机器、资源预算、缓存与准备方法、计时边界、样本数量、失败和清理结果、原始数据及统计脚本。未满足者只能作为补测线索。

## 原始数据复核更新

见[既有证据审计](evidence-audit_zh.md)及[audit-results.json](audit-results.json)。本次已离线重算12组当前启动数据，核验24组历史公开基线启动数据及强缓存对照；完整部署可比性和部分资源统计仍有明确缺口。未重跑测试。
