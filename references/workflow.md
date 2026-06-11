# 协作工作流 v2

> 角色定义和协调规则见 AGENTS.md

## 完整 Turn-Based 流程

### Step 0: 初始化
```bash
python scripts/orchestrator.py init
```

### Step 0.5: 方案对齐
```
# Codex 输出设计思路
sessions_spawn(agentId="codex-mimo", label="design-codex", task="
读 shared/CONTEXT.md。
分析任务，输出设计思路到 shared/output/design-codex.md：
- 技术选型
- 架构设计
- API 设计
- 数据模型
")

# Claude 审查设计思路
sessions_spawn(agentId="claude-code", label="design-claude", task="
读 shared/CONTEXT.md。
读 shared/output/design-codex.md。
审查设计思路，输出到 shared/output/design-claude.md。
如有问题，列出需要讨论的点。
")

# 如果有分歧，传递讨论直到对齐
# 对齐后生成 interface.md
```

### Step 1: 第一轮 — 工程师实现
```
sessions_spawn(agentId="codex-mimo", label="collab-codex-r1", task="
读 shared/CONTEXT.md 和 shared/knowledge/。
设计已确认（读 shared/output/design-claude.md）。
1. 在 shared/workspace/ 写代码
2. 检查 import 并安装依赖
3. 跑语法检查 + lint
4. 跑测试
5. 输出到 shared/output/codex-r1.md
")
```

### Step 1.5: 备份
```bash
python scripts/orchestrator.py backup 1
```

### Step 2: 第一轮 — 架构师审查
```
sessions_spawn(agentId="claude-code", label="collab-claude-r1", task="
读 shared/CONTEXT.md 和 shared/knowledge/。
用 read 读 shared/workspace/ 下的代码文件。
看 shared/output/codex-r1.md 的运行结果。
审查代码，标注优先级（P0/P1/P2）和精准位置。
如有歧义，输出需要澄清的问题。
输出到 shared/output/claude-r1.md
")
```

### Step 3: 暂停汇报
向用户汇报，询问下一步。

### Step 4: 第 N 轮 — 修改
```
sessions_spawn(agentId="codex-mimo", label="collab-codex-rN", task="
读 shared/CONTEXT.md。
读 shared/output/claude-r(N-1).md。
按优先级 P0→P1→P2 逐条修改。
每条标注状态。跑测试。
输出到 shared/output/codex-rN.md
")
```

### Step 4.5: 备份
```bash
python scripts/orchestrator.py backup N
```

### Step 5: 第 N 轮 — 再审
```
sessions_spawn(agentId="claude-code", label="collab-claude-rN", task="
读 shared/CONTEXT.md。
用 read 读修改后的代码。
确认每条修改是否满意。
输出到 shared/output/claude-rN.md
")
```

### 循环
审查通过 → Step 6。还有问题 → Step 3。

### Step 6: 学习 + 进化
写入 knowledge/ 文件。

### Step 7: 交付
最终报告 + 复盘。
