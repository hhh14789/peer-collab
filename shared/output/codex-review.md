# 架构设计文档审查报告

**文档**: Xiaoru Chat 完整重构方案设计  
**审查人**: Codex (codex-mimo)  
**日期**: 2026-06-12  

---

## 1. 总体评价：⚠️ 需要修改

设计方向正确，分层架构清晰，问题诊断准确。但存在过度设计风险、迁移策略不够安全、部分关键细节缺失。建议修改后再进入实施阶段。

---

## 2. P0 问题（必须修复）

### P0-1: 迁移计划缺乏安全网

**问题**: 7 个 Phase 没有任何回滚机制、灰度验证或 Feature Flag。Phase 5 一次性切换 UI + Service 层，一旦出错，整个应用不可用。

**建议**:
- 每个 Phase 结束时保留旧代码可运行状态
- 引入 Feature Flag 机制，新旧模块可并行切换
- Phase 5 拆分为 Phase 5a（Service 层先接入）和 Phase 5b（UI 层逐步替换）
- 增加 Phase 0：建立自动化测试基线（至少覆盖核心对话流程）

### P0-2: EventBus 作为唯一跨层通信机制过于脆弱

**问题**: 文档声明"通过 EventBus 实现跨层通信"，但 EventBus 是松散的字符串事件，没有类型安全、没有调用链追踪、没有错误边界。一个 handler 抛异常会阻断后续 handler。

**建议**:
- EventBus 必须实现 try-catch 隔离（单个 handler 失败不影响其他 handler）
- 增加事件调试工具（事件流可视化、handler 耗时统计）
- 关键路径（如 `message:send` → Agent 调用）不应纯依赖事件驱动，应保留直接调用作为主路径，事件作为通知机制

### P0-3: 纯 JS + script 标签加载与 DI 容器矛盾

**问题**: 文档决定不引入构建工具（8.5 节），但 `app.js` 作为 DI 容器需要按序加载所有模块并注入依赖。没有 ES Module 或打包工具，DI 容器的实现会退化为手动 `new` + 传递依赖，文件加载顺序成为隐式依赖。

**建议**:
- 要么接受轻量打包（Vite 库模式，配置极简），获得真正的模块系统
- 要么明确放弃 DI 容器，改用 Service Locator 模式（所有模块从一个全局 registry 获取依赖），与现有 `window.Xiaoru` 模式更兼容

---

## 3. P1 问题（建议修复）

### P1-1: 插件系统过度设计

**问题**: 当前项目处于重构阶段，没有已知的第三方插件需求。Plugin Sandbox（沙箱隔离、权限控制、超时控制）是高复杂度模块，实现成本高且难以测试。

**建议**:
- Phase 6 的插件系统推迟到重构完成后作为独立迭代
- 先保留 ToolRegistry 的 `register/unregister` 接口，为未来插件化预留扩展点
- `plugin.json` 清单格式和 `PluginAPI` 可以先定义接口但不实现

### P1-2: 配置 Schema 校验方案未明确

**问题**: `config/schema.json` 定义了 JSON Schema，但 `_validate` 方法标注为 `/* ... */`。没有说明使用哪个 JSON Schema 校验库（ajv？自研？），也没有说明校验失败时的行为（拒绝写入？警告？）。

**建议**:
- 明确使用 ajv（体积小、性能好、生态成熟）
- 校验失败：拒绝写入 + 发出 `config:validation-error` 事件
- 增加配置迁移版本号（`configVersion`），支持自动升级旧配置

### P1-3: ModelRouter 的路由评分机制过于简单

**问题**: 当前评分基于关键词匹配 + 正则，没有上下文感知（不考虑对话历史、不考虑用户偏好、不考虑 token 预算）。`minTokens` 判断需要 token 估算，但 `tokenEstimate` 从何而来未说明。

**建议**:
- 明确 token 估算方案（简单：字符数 / 4；精确：tiktoken）
- 路由规则增加 `excludeKeywords` 支持
- 增加用户历史偏好权重（用户经常手动切换到某个模型时自动提升该模型权重）

### P1-4: 流式渲染路径不清晰

**问题**: `LLMClient.stream()` 返回 `AsyncGenerator`，但 `AgentLoop.run()` 使用的是 `this._llm.call()`（非流式）。流式渲染如何从 LLM 层传递到 UI 层没有说清楚。`ChatService.sendMessage` 中的 `onProgress` 回调与 EventBus 的 `message:stream` 事件是两套机制，容易混淆。

**建议**:
- 统一为一条路径：`LLMClient.stream()` → EventBus `message:stream` → UI 渲染
- `AgentLoop` 应该使用 `stream()` 而非 `call()`，逐步 yield 内容给上层
- 删除 `onProgress` 回调模式，全部走 EventBus

### P1-5: ContextManager 缺乏设计

**问题**: `src/llm/context.js` 在目录结构中列出，但正文没有设计。`AgentLoop` 中调用了 `this._context.compress(messages)`，但压缩策略、token 上限、截断规则全部缺失。

**建议**:
- 补充 ContextManager 设计：token 上限配置、滑动窗口策略、摘要压缩时机
- 明确与 PromptManager 的协作（系统提示词是否参与 token 计算）

---

## 4. P2 问题（可选优化）

### P2-1: 错误类型定义过于简略

**问题**: `src/core/errors.js` 仅列出文件名，没有定义具体的错误类型层次。

**建议**: 定义 `LLMError`、`ToolError`、`ConfigError`、`NetworkError` 等，便于上层按类型处理。

### P2-2: Storage 双写策略需要明确

**问题**: 文档提到"localStorage + 文件双写"，但没有说明一致性保障、冲突解决、写入失败处理。

**建议**: 明确以文件为 source of truth，localStorage 作为缓存层，启动时从文件同步。

### P2-3: 主题系统可以更简单

**问题**: `themes/manager.js` + `light.css` + `dark.css` 对于当前项目规模来说是独立模块，但实际就是 CSS 变量切换。

**建议**: 用 `data-theme` 属性 + CSS 变量即可，不需要独立的 Manager 类。

### P2-4: 事件名常量应独立为常量文件

**问题**: `Events` 常量定义在 `event-bus.js` 内部，所有依赖事件的模块都需要 import event-bus.js。

**建议**: 将 `Events` 抽取为 `src/core/events.js` 常量文件，避免循环依赖风险。

### P2-5: 缺少性能考量

**问题**: 没有讨论性能相关的约束：消息列表虚拟滚动、大对话的内存占用、配置变更的防抖策略。

**建议**: 在 UI 层设计中补充长列表渲染策略（虚拟滚动或分页加载）。

---

## 5. 具体修改建议

| # | 位置 | 建议 |
|---|------|------|
| 1 | 第 7 节迁移计划 | 增加 Phase 0（测试基线），Phase 5 拆分为 5a/5b |
| 2 | 3.1 EventBus | 增加 handler 错误隔离、事件调试工具 |
| 3 | 8.5 构建工具决策 | 要么引入 Vite（推荐），要么明确改用 Service Locator |
| 4 | 4.1-4.5 插件系统 | 推迟到后续迭代，Phase 6 仅做集成测试 |
| 5 | 3.5 ModelRouter | 补充 token 估算方案，增加 excludeKeywords |
| 6 | 3.4 LLMClient | stream() 应作为主路径，call() 作为辅助 |
| 7 | 缺失 | 补充 ContextManager 设计（至少一节） |
| 8 | 3.2 ConfigManager | 明确 ajv 校验，增加 configVersion 迁移机制 |
| 9 | 3.8 ChatService | 统一事件驱动，删除 onProgress 回调 |
| 10 | 目录结构 | 增加 `src/core/events.js`（事件常量独立文件） |

---

## 6. 风险评估

| 风险 | 等级 | 描述 | 缓解措施 |
|------|------|------|----------|
| **迁移中断** | 🔴 高 | 6 个 Phase 线性执行，中间任何一步失败都可能导致新旧代码都不工作 | 每个 Phase 独立可验证，保留旧代码直到全部完成 |
| **EventBus 调试困难** | 🟡 中 | 事件驱动增加调用链追踪难度，生产环境难以定位问题 | 实现事件历史记录 + 可视化调试面板 |
| **无构建工具的模块管理** | 🟡 中 | 纯 script 标签加载在 30+ 文件时会变得难以维护 | 早期引入 Vite（仅用于模块解析，不做复杂打包） |
| **配置迁移数据丢失** | 🟡 中 | 旧配置格式到新格式的迁移可能丢失用户自定义数据 | 迁移前备份旧文件，迁移后校验数据完整性 |
| **插件沙箱安全** | 🟢 低 | 当前阶段不需要插件系统，推迟即可 | 推迟到 Phase 6 后 |
| **测试覆盖不足** | 🔴 高 | 文档没有提及任何测试策略 | Phase 0 建立测试基线，每个 Phase 有验收标准 |

---

## 总结

这是一份质量较高的架构设计文档，问题诊断准确、分层合理、模块职责清晰。主要问题集中在：
1. **迁移安全性不足** — 需要增加回滚机制和灰度验证
2. **过度设计** — 插件系统应推迟，EventBus 不应作为唯一通信机制
3. **技术决策矛盾** — 无构建工具 + DI 容器的组合需要重新评估

建议修改 P0 问题后进入实施，P1 问题在对应 Phase 开始前解决，P2 问题可作为后续优化。
