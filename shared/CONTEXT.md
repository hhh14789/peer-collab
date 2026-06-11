# 🤝 同伴协作上下文

## 角色
- **工程师 (Codex+MiMo)**：写代码、跑测试，输出到 `shared/output/codex-rN.md`
- **架构师 (Claude Code)**：审查代码、提建议，输出到 `shared/output/claude-rN.md`

## 目录
- `shared/workspace/` — 代码
- `shared/output/` — 每轮输出
- `shared/knowledge/` — 知识库

## 输出格式
工程师：代码 + 依赖 + 质量检查 + 修改说明（逐条回应架构师问题）
架构师：优点 + 问题（文件+函数+行号+优先级）+ 建议 + 总结

## 终止条件
1. 架构师输出"可以合并：是"
2. 达到 MAX_ROUNDS (5)
3. 双方同意停止

## 规则
- 审查必须标注 P0/P1/P2 + 精准位置
- 修改后逐条回应：✅ 已修复 / 💡 不同意+理由
- 发现方向问题立即输出 "⚠️ 中途发现"
