# RESTO：HPDC 2027工作入口

## 已确定

- 标题：**RESTO: Reducing Startup Latency, Runtime Memory, and Snapshot Storage for VM-Isolated Sandboxes**。
- 类别：**Tools, Data, and Operational Experience Papers**，以开源系统工具为主，不冒充广泛生产部署经验。
- 摘要2027-01-11、全文2027-01-18，AoE；最多11页正文，不含参考文献，双匿名。来源：[官方CFP](https://hpdc.sci.utah.edu/2027/calls-cfp.html)。当前不安排其他会议工作。
- 核心目标：服务并发代码执行，以可复用VM槽、共享基础模板和私有差异降低启动、内存及持久化成本。组成机制不宣称首创。

## 本轮已完成

初步阅读现有贡献重评、槽/模板/差异研究、强缓存对照方案、产品模板准备、异步持久化和最新启动时间线；生成本地源码版本与工作区清单。尚未逐项审计全部原始样本，也未冻结发布版本，不把HEAD等同部署二进制。没有启动远端测试、修改服务或迁移仓库。

## 文档

- [贡献与证据矩阵](evidence-matrix_zh.md)
- [论文提纲](outline_zh.md)
- [最小补测与进度](experiment-plan_zh.md)
- [本地源码盘点](source-inventory.json)

## 关键边界

历史材料仅作证据线索，不自动作为最终论文结果。旧文档“持久化后Ready”不能用于描述当前异步启动：归属记录、安全屏障与可异步发布的运行状态须分别说明；快照保存成功仍要求完成持久化。进程kill不能替代断电验证。没有可靠核实的采用量和运行规模，就写系统原型与受控工作负载。

公开论文不提内部memlink；对外产品对照用固定版本Kuasar、CubeSandbox、AgentENV。旧fork可用作内部归因线索，不能不加解释地充当独立外部产品。

## 原始数据复核更新

见[既有证据审计](evidence-audit_zh.md)及[audit-results.json](audit-results.json)。本次已离线重算12组当前启动数据，核验24组历史公开基线启动数据及强缓存对照；完整部署可比性和部分资源统计仍有明确缺口。未重跑测试。
