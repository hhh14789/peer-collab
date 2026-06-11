# TOOLS.md - orchestrator.py 使用说明

## 协调脚本
```bash
cd C:\Users\19947\.easyclaw\workspace\agents\peer-collab\scripts
```

## 命令列表

| 命令 | 用法 | 说明 |
|------|------|------|
| init | `python orchestrator.py init` | 初始化会话（清空工作区和输出） |
| analyze | `python orchestrator.py analyze <task>` | 分析任务复杂度，自动生成 decision.json |
| next-action | `python orchestrator.py next-action [--round-num N] [--review-file PATH]` | 根据当前状态决定下一步 |
| report | `python orchestrator.py report --agent NAME --round-num N --summary TEXT` | 记录子 agent 执行结果 |
| backup | `python orchestrator.py backup <round>` | 备份当前轮次代码 |
| rollback | `python orchestrator.py rollback <round>` | 回滚到指定轮次 |
| save | `echo "内容" \| python orchestrator.py save <agent> <round>` | 保存 agent 输出 |
| design | `echo "内容" \| python orchestrator.py design <agent>` | 保存设计思路 |
| status | `python orchestrator.py status` | 查看当前状态 |
| knowledge | `python orchestrator.py knowledge` | 列出知识库 |
| learn | `echo "内容" \| python orchestrator.py learn <category>` | 更新知识库 |
| progress | `python orchestrator.py progress <collab#> <date> <task> <rounds> <tokens> <quality> <lessons> <mode>` | 更新进步追踪 |

## 常用操作

### 开始新协作
```bash
python orchestrator.py init
```

### 保存工程师输出
```bash
type output.md | python orchestrator.py save codex 1
```

### 查看状态
```bash
python orchestrator.py status
```

### 回滚
```bash
python orchestrator.py rollback 1
```
