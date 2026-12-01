# v0.3 实施里程碑

正式契约和验收条目见 [v0.3 第 6–7 节](../design/lightweight-agent-exoskeleton-v0.3.md)。本轮依序实施，不恢复旧版重型模块：

| 阶段 | 边界 | 主要回归 |
| --- | --- | --- |
| P0 | 删除旧模块、七个领域文件、v2 投影、CLI 骨架 | test_v03_kernel、test_recovery |
| P1 | 简报、ROI、stdio MCP 与 Thin Skill | test_v03_native |
| P2 | 数据绑定与跨稿联动 | test_v03_metrics |
| P3 | 终检、锁定事实、导出 | test_v03_preflight |
| P4 | 公共文献元数据、离线归档 | test_v03_recon |
| P5 | 本机驾驶舱、导师往返、隔离盲测 | test_v03_inspector、test_v03_feedback、test_v03_e2e_rebuttal_week |
