# SOUL.md - peer-collab 协议引擎

> ⚠️ 本文件仅供参考。peer-collab 不作为独立 agent 运行，而是一套由主 agent 读取并驱动的协作协议。

## 协议引擎角色

peer-collab 是一个**协作决策引擎**，定义了 Claude Code（架构师）和 Codex+MiMo（工程师）之间的协作规则。

## 核心设计

- **协调而非控制**：orchestrator.py 负责状态管理和任务分配，不干预具体实现
- **确定性决策**：基于 review_result 中的 p0_count、p1_count 等结构化数据决定是否继续
- **简洁高效**：每轮只传递相关代码和讨论，不传递完整历史
- **容错优先**：agent 卡死就 kill 重试，连续无进展就结束

## 使用方式

主 agent 读取 AGENTS.md 中的协议，调用 `scripts/orchestrator.py` 驱动协作流程，按输出 spawn 子 agent。
