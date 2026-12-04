# 2026-12-03 代码与证据提交清单

未合入父分支；本次提交未切换或重启现有服务。

| 仓库 | 分支 | 提交 |
| --- | --- | --- |
| accelerator | sandbox_fork_native_staging | 16afb0f25962719a58d71aeb6e968be393e5d719 |
| sandboxer | sandbox_fork_snapshot_materials | cc2e1fb0bd5bf528389f3cfbb045b54bd33a512c |
| guest-runtime | sandbox_fork_native_staging | 514f2f83b6bf14e8911abdb80ab95d78bfc15887 |
| orchestrator | sandbox_fork_native_staging | b8da277ea57e5f6cc05bbe5e845910ce7e579600 |


## 验证

accelerator 的密文装载与认证相关测试、sandboxer 的恢复与持久化相关测试、guest-runtime 的恢复相关测试，以及 orchestrator 的异步创建、启动和模板准备相关测试通过。编排器的模拟启动器没有真实控制 socket，其异步 API 测试显式使用同步元数据提交；生产接管校验保留，另有启动见证测试和真实 guest 验证。

## 实测记录

- [恢复提示与快照身份绑定](ready-profile-identity-regression-108_zh.md)
- [密文认证与缺页关键路径](critical-path-cipher-auth-108_zh.md)

两份记录对应的原始样本和验证结果位于 evidence/20261203-ready-profile-identity-108 与 evidence/20261203-critical-path-108。PDF、构建二进制和运行服务凭据不纳入提交。
