# 🤝 协作编程协议 (peer-collab)

> 这不是一个独立 agent，而是一套协作协议和决策引擎。
> 主 agent 读取本协议后，调用 orchestrator.py 驱动协作流程。

## 协作架构

```
┌─────────────────────────────────────────────────┐
│  主 agent（协调者，唯一有 spawn 权限的实体）      │
│  读协议 → 调用 orchestrator.py → 按输出 spawn    │
│  → 收集结果 → 再调用脚本 → 循环直到完成           │
└────────┬──────────────────┬──────────────────────┘
         │                  │
    sessions_spawn      sessions_spawn
         │                  │
    ┌────▼────┐       ┌─────▼─────┐
    │codex-mimo│       │claude-code│
    │ 工程师   │       │  架构师    │
    └─────────┘       └───────────┘
```

## 快速开始

用户说"用 peer-collab 模式做 XXX"时，执行以下步骤：

### Step 1: 分析任务
```bash
python scripts/orchestrator.py analyze "任务描述"
```
输出 decision.json，包含 mode、complexity、max_rounds。

### Step 2: 执行循环
```bash
# 1. 获取下一步指令
python scripts/orchestrator.py next-action --round-num 0

# 2. 根据输出 spawn Codex
sessions_spawn(agentId="codex-mimo", task="...", label="collab-codex-r0")

# 3. 记录 Codex 结果（纯文本报告）
python scripts/orchestrator.py report --agent codex-mimo --round-num 0 --summary "..."

# 4. spawn Claude 审查
sessions_spawn(agentId="claude-code", task="...", label="collab-claude-r0")

# 5. 从 Claude 输出中提取 JSON 元数据，保存到 shared/output/claude-r0.json
#    （Claude 会在审查末尾输出 JSON 格式的 p0_count/p1_count 等）

# 6. 用 Claude 的审查结果决定下一步
python scripts/orchestrator.py next-action --round-num 0 --review-file shared/output/claude-r0.json
```

### Step 3: 结束
当 next-action 返回 `{"action": "done"}` 时，汇报结果给用户。

## 协作模式

| 模式 | 触发条件 | 流程 |
|------|----------|------|
| **direct** | 简单任务 | 不 spawn，主 agent 直接做 |
| **turn-based** | 无需先设计 | codex写→claude审→循环 |
| **expert-relay** | 需要架构设计 | claude设计→codex实现→claude审 |

## 子 agent 读取规则

| 角色 | 必须读 | 禁止读 |
|------|--------|--------|
| **Codex** | shared/CONTEXT.md | 上轮 Claude 完整审查（只读摘要） |
| **Claude** | shared/CONTEXT.md + workspace/ 代码 | Codex 内部思考 |

## 文件结构

```
peer-collab/
├── scripts/orchestrator.py    # 决策引擎
├── templates/                 # task 模板
│   ├── codex-implement-task.md
│   ├── claude-review-task.md
│   └── claude-design-task.md
├── shared/                    # 协作状态（运行时生成）
│   ├── decision.json
│   ├── state.json
│   ├── CONTEXT.md
│   └── output/
└── references/                # 参考文档
    └── workflow.md
```
