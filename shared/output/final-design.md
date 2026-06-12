# Xiaoru Chat 完整重构方案设计（最终版）

> 本文档基于初版设计 + Codex 审查意见修订。  
> 审查意见处理：所有 P0 问题已修复，P1 问题已修复，P2 问题已纳入。  
> 最终修订日期：2026-06-12

---

## 1. 架构总览

### 1.1 当前问题诊断

| 问题 | 具体表现 |
|------|----------|
| **全局命名空间污染** | 所有模块挂在 `window.Xiaoru` 上，互相直接访问 |
| **职责混乱** | `message.js` 既处理 UI 渲染又处理 API 调用和流式解析 |
| **重复代码** | `agentLoop.js`、`collab.js`、`message.js` 三处各自实现 LLM 调用 |
| **硬编码配置** | Provider 列表、路由规则、系统提示词全部硬编码在代码中 |
| **无模块边界** | UI 层直接调用 Storage、Provider 等底层模块 |
| **无错误边界** | 错误处理散落各处，无统一策略 |

### 1.2 目标架构（分层）

```
┌─────────────────────────────────────────────────┐
│                  UI Layer (渲染层)                │
│  Components │ Views │ Themes │ Events            │
├─────────────────────────────────────────────────┤
│               Application Layer (应用层)          │
│  ChatService │ CollabService │ ExportService     │
├─────────────────────────────────────────────────┤
│                Domain Layer (领域层)              │
│  AgentLoop │ ModelRouter │ ContextManager        │
├─────────────────────────────────────────────────┤
│             Infrastructure Layer (基础设施层)      │
│  LLMClient │ ToolRegistry │ Storage │ EventBus   │
├─────────────────────────────────────────────────┤
│               Platform Layer (平台层)             │
│  Electron Main │ Preload Bridge │ IPC            │
└─────────────────────────────────────────────────┘
```

**依赖规则**：上层可依赖下层，同层可互相依赖，下层不可依赖上层。

**通信策略**（修订）：
- **关键路径**（如 `sendMessage` → `AgentLoop.run`）：**直接调用**为主，EventBus 作为通知/旁路
- **非关键路径**（如 UI 状态更新、日志、插件通知）：EventBus 驱动
- EventBus 仅作**解耦通知层**，不作**调用链主路径**

### 1.3 核心设计原则

1. **依赖注入** — 模块通过构造函数接收依赖，不直接 import 全局单例
2. **事件通知** — 模块间通过 EventBus 解耦通知（非调用），关键路径保留直接调用
3. **接口隔离** — 每个模块只暴露必要的公共接口
4. **配置外置** — 所有可变配置移至配置文件，代码只读取配置
5. **构建工具辅助** — 使用 Vite（库模式）提供 ES Module 支持，实现真正的 DI 容器

---

## 2. 目录结构规划

```
F:\XiaoruChat\
├── electron/
│   ├── main.js              # Electron 主进程（精简：窗口、IPC、托盘）
│   ├── preload.js           # 预加载脚本（API 桥接，保持最小暴露面）
│   └── ipc-handlers.js      # IPC 处理器独立模块
│
├── src/
│   ├── app.js               # 应用入口（DI 容器初始化、模块组装）
│   │
│   ├── core/                # 基础设施层
│   │   ├── event-bus.js     # 全局事件总线（含错误隔离）
│   │   ├── events.js        # 事件名常量（独立文件，避免循环依赖）
│   │   ├── storage.js       # 持久化存储（文件为主，localStorage 为缓存）
│   │   ├── config.js        # 配置管理器（ajv 校验、configVersion 迁移）
│   │   ├── state.js         # 全局状态管理（响应式状态树）
│   │   ├── errors.js        # 统一错误类型定义
│   │   └── feature-flags.js # Feature Flag 控制
│   │
│   ├── llm/                 # LLM 通信层
│   │   ├── client.js        # 统一 HTTP 客户端（fetch 封装、重试、超时）
│   │   ├── providers.js     # Provider 注册表（从配置加载）
│   │   ├── router.js        # 模型路由（规则引擎 + 用户覆盖 + token 估算）
│   │   ├── stream-parser.js # SSE 流式解析器
│   │   └── context.js       # 上下文压缩与 token 管理（ContextManager）
│   │
│   ├── agent/               # Agent 逻辑层
│   │   ├── loop.js          # Agent 主循环（流式优先，工具调用编排）
│   │   ├── prompt.js        # 系统提示词管理（模板 + 变量替换）
│   │   └── collab.js        # 多 Agent 协作编排
│   │
│   ├── tools/               # 工具系统
│   │   ├── registry.js      # 工具注册中心（register/unregister 接口）
│   │   ├── builtin/         # 内置工具
│   │   │   ├── file.js      # 文件操作
│   │   │   ├── shell.js     # Shell 命令
│   │   │   ├── search.js    # 搜索工具
│   │   │   └── memory.js    # 记忆工具
│   │   └── agents/          # 子 Agent 工具
│   │       ├── cli-agent.js # CLI 子 Agent（Codex/Claude）
│   │       └── sub-agent.js # 子 Agent 管理
│   │
│   ├── services/            # 应用服务层
│   │   ├── chat-service.js  # 聊天业务逻辑（消息收发、历史管理）
│   │   ├── export-service.js# 导出功能
│   │   └── cron-service.js  # 定时任务
│   │
│   └── ui/                  # UI 层
│       ├── components/      # 可复用组件
│       │   ├── message.js   # 消息气泡组件
│       │   ├── input.js     # 输入框组件
│       │   ├── sidebar.js   # 侧边栏组件
│       │   └── toast.js     # 提示组件
│       ├── views/           # 页面视图
│       │   ├── chat.js      # 聊天视图（组装组件）
│       │   ├── settings.js  # 设置视图
│       │   └── collab.js    # 协作视图
│       └── dom.js           # DOM 工具函数
│
├── config/
│   ├── default.json         # 默认配置（随应用分发）
│   ├── schema.json          # 配置 JSON Schema（ajv 校验用）
│   └── providers.json       # Provider 定义（可由用户扩展）
│
├── assets/
│   ├── images/              # 图标资源
│   └── fonts/               # 字体资源
│
├── index.html               # 主页面（Vite 入口）
├── styles/
│   ├── base.css             # 基础样式 reset + CSS 变量（含主题切换）
│   ├── layout.css           # 布局样式
│   ├── components.css       # 组件样式
│   └── utilities.css        # 工具类样式
│
├── vite.config.js           # Vite 配置（库模式，极简）
├── package.json
└── tests/                   # 测试目录
    ├── unit/                # 单元测试
    └── e2e/                 # 端到端测试
```

### 2.1 文件命名规范

| 类型 | 规范 | 示例 |
|------|------|------|
| 模块文件 | kebab-case.js | `chat-service.js` |
| CSS 文件 | kebab-case.css | `components.css` |
| 配置文件 | kebab-case.json | `providers.json` |
| 目录 | kebab-case | `src/llm/` |

### 2.2 与原方案的差异

| 变更 | 原方案 | 新方案 | 原因 |
|------|--------|--------|------|
| 构建工具 | 无（纯 script 标签） | **Vite 库模式** | DI 容器需要 ES Module 支持 |
| 插件目录 | `src/plugins/` | **删除** | 插件系统推迟到后续迭代 |
| 主题管理 | `ui/themes/manager.js` | **CSS 变量 + `data-theme`** | 独立 Manager 过度设计 |
| 事件常量 | 在 `event-bus.js` 内 | **独立 `events.js`** | 避免循环依赖 |
| 测试目录 | 无 | **`tests/`** | Phase 0 需要测试基线 |

---

## 3. 核心模块设计

### 3.1 EventBus（事件总线）— 含错误隔离

**职责**：解耦模块间通知，替代直接的全局变量访问。**非调用链主路径**。

**关键修订**：
- 每个 handler 用 try-catch 隔离，单个失败不影响其他 handler
- 增加 `_debug` 模式（事件流可视化、handler 耗时统计）
- 关键路径保留直接调用，EventBus 仅作通知

```javascript
// src/core/event-bus.js
class EventBus {
  constructor({ debug = false } = {}) {
    this._listeners = new Map();
    this._history = [];       // 调试用：最近 N 条事件
    this._maxHistory = 500;
    this._debug = debug;
  }

  on(event, handler) {
    if (!this._listeners.has(event)) this._listeners.set(event, new Set());
    this._listeners.get(event).add(handler);
    return () => this.off(event, handler); // 返回取消函数
  }

  once(event, handler) {
    const wrapper = (data) => { this.off(event, wrapper); handler(data); };
    wrapper._original = handler;
    return this.on(event, wrapper);
  }

  /**
   * 发布事件 — 错误隔离：单个 handler 失败不影响其他 handler
   */
  emit(event, data) {
    const startTime = this._debug ? performance.now() : 0;
    const handlers = this._listeners.get(event);
    if (!handlers || handlers.size === 0) return;

    const errors = [];
    for (const handler of handlers) {
      try {
        handler(data);
      } catch (err) {
        errors.push({ event, error: err });
        console.error(`[EventBus] Handler error for "${event}":`, err);
      }
    }

    // 调试模式：记录事件历史
    if (this._debug) {
      const elapsed = performance.now() - startTime;
      this._history.push({
        event,
        data,
        timestamp: Date.now(),
        handlerCount: handlers.size,
        elapsed: `${elapsed.toFixed(2)}ms`,
        errors: errors.length,
      });
      if (this._history.length > this._maxHistory) this._history.shift();
    }
  }

  off(event, handler) {
    const handlers = this._listeners.get(event);
    if (handlers) handlers.delete(handler);
  }

  /** 调试工具：获取事件历史 */
  getHistory() { return [...this._history]; }

  /** 调试工具：获取某个事件的 handler 数量 */
  listenerCount(event) {
    return this._listeners.get(event)?.size ?? 0;
  }

  /** 调试工具：清理所有监听器（测试用） */
  clear() { this._listeners.clear(); }
}
```

**关键路径设计原则**：

```javascript
// ✅ 正确：直接调用为主，EventBus 为通知
class ChatService {
  async sendMessage(content) {
    // 1. 直接调用 AgentLoop（关键路径）
    const reply = await this._agent.run(content, options);
    
    // 2. EventBus 通知（旁路，用于 UI 更新等）
    this._events.emit(Events.MESSAGE_RECEIVED, { content: reply });
  }
}

// ❌ 错误：纯事件驱动的关键路径
// this._events.emit('message:send', { content });
// // 然后靠某个 handler 监听并调用 Agent — 不可控
```

---

### 3.2 事件名常量（独立文件）

```javascript
// src/core/events.js
// 独立常量文件，避免循环依赖（任何模块都可以 import 而不依赖 event-bus.js）

export const Events = Object.freeze({
  // 消息
  MESSAGE_SEND: 'message:send',
  MESSAGE_RECEIVED: 'message:received',
  MESSAGE_STREAM: 'message:stream',
  MESSAGE_ERROR: 'message:error',

  // 聊天
  CHAT_NEW: 'chat:new',
  CHAT_SWITCH: 'chat:switch',
  CHAT_DELETE: 'chat:delete',
  CHAT_SAVE: 'chat:save',

  // Agent
  AGENT_START: 'agent:start',
  AGENT_TOOL_CALL: 'agent:tool-call',
  AGENT_TOOL_RESULT: 'agent:tool-result',
  AGENT_DONE: 'agent:done',
  AGENT_ERROR: 'agent:error',

  // 协作
  COLLAB_START: 'collab:start',
  COLLAB_ROUND: 'collab:round',
  COLLAB_DECISION: 'collab:decision',
  COLLAB_DONE: 'collab:done',

  // 配置
  CONFIG_CHANGE: 'config:change',
  CONFIG_VALIDATION_ERROR: 'config:validation-error',
  THEME_CHANGE: 'theme:change',
  PROVIDER_CHANGE: 'provider:change',
});
```

---

### 3.3 ConfigManager（配置管理器）— ajv 校验

**职责**：统一管理所有配置的读写、校验、变更通知。

**关键修订**：
- 使用 **ajv** 进行 JSON Schema 校验（体积小、性能好、生态成熟）
- 校验失败：**拒绝写入** + 发出 `config:validation-error` 事件
- 增加 `configVersion` 字段，支持自动升级旧配置

```javascript
// src/core/config.js
import Ajv from 'ajv';
import schema from '../../config/schema.json';

class ConfigManager {
  constructor(storage, events) {
    this._storage = storage;
    this._events = events;
    this._cache = null;
    this._ajv = new Ajv({ allErrors: true });
    this._validate = this._ajv.compile(schema);
  }

  async init() {
    this._cache = await this._storage.loadConfig();
    this._cache = this._mergeDefaults(this._cache);
    this._migrateIfNeeded();
  }

  get(path, defaultValue) { /* 点路径读取 */ }

  set(path, value) {
    const testConfig = this._cloneWithPath(this._cache, path, value);
    const valid = this._validate(testConfig);
    if (!valid) {
      this._events.emit(Events.CONFIG_VALIDATION_ERROR, {
        path,
        errors: this._validate.errors,
      });
      return false; // 拒绝写入
    }
    this._setByPath(this._cache, path, value);
    this._persist();
    this._events.emit(Events.CONFIG_CHANGE, { path, value });
    return true;
  }

  getAll() { return structuredClone(this._cache); }

  getProvider(providerId) {
    return this.get(`providers.${providerId}`, null);
  }

  /** 配置版本迁移 */
  _migrateIfNeeded() {
    const currentVersion = this._cache.configVersion ?? 1;
    if (currentVersion < CONFIG_VERSION) {
      this._cache = ConfigMigration.migrate(this._cache, currentVersion);
      this._cache.configVersion = CONFIG_VERSION;
      this._persist();
    }
  }
}

const CONFIG_VERSION = 2; // 每次配置格式变更递增
```

**配置 Schema** (`config/schema.json`)：
```json
{
  "type": "object",
  "properties": {
    "configVersion": { "type": "integer", "minimum": 1 },
    "providers": {
      "type": "object",
      "additionalProperties": {
        "type": "object",
        "properties": {
          "apiKey": { "type": "string" },
          "baseUrl": { "type": "string", "format": "uri" },
          "model": { "type": "string" }
        }
      }
    },
    "temperature": { "type": "number", "minimum": 0, "maximum": 2 },
    "maxTokens": { "type": "integer", "minimum": 256, "maximum": 128000 },
    "stream": { "type": "boolean" },
    "theme": { "type": "string", "enum": ["light", "dark", "auto"] },
    "brainPrompt": { "type": "string" },
    "collabMaxRounds": { "type": "integer", "minimum": 1, "maximum": 20 },
    "contextWindow": { "type": "integer", "minimum": 1024, "maximum": 200000 }
  }
}
```

---

### 3.4 LLMClient（LLM 客户端）— 流式优先

**职责**：统一的 LLM API 调用封装。

**关键修订**：
- `stream()` 作为**主路径**，`call()` 作为辅助（非流式场景）
- `stream()` 返回 `AsyncGenerator`，供 `AgentLoop` 逐步消费

```javascript
// src/llm/client.js
class LLMClient {
  constructor(config, events) {
    this._config = config;
    this._events = events;
  }

  /**
   * 流式调用（主路径）
   * @returns {AsyncGenerator<{type, content}>}
   */
  async *stream(providerId, params, signal) {
    const { url, body, apiKey } = this._buildRequest(providerId, { ...params, stream: true });
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${apiKey}` },
      body: JSON.stringify(body),
      signal,
    });
    if (!response.ok) throw new LLMError(`HTTP ${response.status}: ${await response.text()}`);

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const lines = buffer.split('\n');
      buffer = lines.pop(); // 保留不完整行

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const data = line.slice(6).trim();
        if (data === '[DONE]') { yield { type: 'done' }; return; }

        try {
          const parsed = JSON.parse(data);
          const delta = parsed.choices?.[0]?.delta;
          if (delta?.content) yield { type: 'content', content: delta.content };
          if (delta?.reasoning_content) yield { type: 'reasoning', content: delta.reasoning_content };
          if (delta?.tool_calls) yield { type: 'tool_calls', toolCalls: delta.tool_calls };
          if (parsed.usage) yield { type: 'usage', usage: parsed.usage };
        } catch (e) { /* 忽略解析错误 */ }
      }
    }
  }

  /**
   * 非流式调用（辅助，用于简单场景如 testConnection）
   */
  async call(providerId, params, signal) {
    const { url, body, apiKey } = this._buildRequest(providerId, { ...params, stream: false });
    const response = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${apiKey}` },
      body: JSON.stringify(body),
      signal,
    });
    if (!response.ok) throw new LLMError(`HTTP ${response.status}: ${await response.text()}`);
    const data = await response.json();
    return {
      content: data.choices?.[0]?.message?.content ?? '',
      toolCalls: data.choices?.[0]?.message?.tool_calls ?? [],
      usage: data.usage,
    };
  }

  async testConnection(providerId) { /* call() 的简单包装 */ }

  _buildRequest(providerId, params) { /* 构建请求体 */ }
}
```

---

### 3.5 ModelRouter（模型路由器）— 增强版

**关键修订**：
- 增加 token 估算方案（字符数 / 4，简单但足够）
- 增加 `excludeKeywords` 支持
- 增加用户历史偏好权重

```javascript
// src/llm/router.js
class ModelRouter {
  constructor(config) {
    this._config = config;
    this._rules = [];
    this._userOverride = null;
    this._preferences = {}; // { providerId: weight } 用户偏好
  }

  init() {
    this._rules = this._config.get('routing.rules', []).map(r => new RoutingRule(r));
  }

  select(message) {
    if (this._userOverride) return { ...this._userOverride, category: 'override', confidence: 1 };

    const tokenEstimate = this._estimateTokens(message);
    let best = null;
    let bestScore = -1;

    for (const rule of this._rules) {
      let score = rule.score(message, tokenEstimate);
      // 应用用户偏好权重
      score += (this._preferences[rule.providerId] ?? 0) * 2;
      if (score > bestScore) { bestScore = score; best = rule; }
    }

    return best
      ? { providerId: best.providerId, model: best.model, category: best.category, confidence: bestScore }
      : this._getDefault();
  }

  /** 记录用户手动切换偏好 */
  recordPreference(providerId) {
    this._preferences[providerId] = (this._preferences[providerId] ?? 0) + 1;
  }

  /** 简单 token 估算：字符数 / 4 */
  _estimateTokens(text) {
    // 中文约 1 字 = 1.5 token，英文约 4 字符 = 1 token
    const cjkChars = (text.match(/[\u4e00-\u9fff]/g) || []).length;
    const otherChars = text.length - cjkChars;
    return Math.ceil(cjkChars * 1.5 + otherChars / 4);
  }
}

class RoutingRule {
  constructor(config) {
    this.category = config.category;
    this.model = config.model;
    this.providerId = config.providerId;
    this.keywords = config.keywords || [];
    this.excludeKeywords = config.excludeKeywords || []; // 新增
    this.patterns = (config.patterns || []).map(p => new RegExp(p, 'i'));
    this.priority = config.priority || 0;
    this.minTokens = config.minTokens;
  }

  score(message, tokenEstimate) {
    const msgLower = message.toLowerCase();

    // 排除关键词（命中则直接返回 0）
    for (const kw of this.excludeKeywords) {
      if (msgLower.includes(kw.toLowerCase())) return 0;
    }

    let score = 0;
    for (const kw of this.keywords) {
      if (msgLower.includes(kw.toLowerCase())) score += 10;
    }
    for (const pat of this.patterns) {
      if (pat.test(message)) score += 15;
    }
    if (this.minTokens && tokenEstimate >= this.minTokens) score += this.priority * 5;
    return score + this.priority;
  }
}
```

---

### 3.6 ContextManager（上下文管理器）— 新增

**职责**：管理对话上下文的 token 预算，实现压缩策略。

**压缩策略**：
1. 保留系统提示词（不压缩）
2. 保留最近 N 条消息（滑动窗口）
3. 超出部分用截断摘要替代
4. token 上限通过配置 `contextWindow` 控制

```javascript
// src/llm/context.js
class ContextManager {
  constructor(config, prompts) {
    this._config = config;
    this._prompts = prompts;
  }

  /**
   * 压缩消息列表以适应 token 上限
   * @param {Array} messages - 完整消息列表
   * @returns {Array} 压缩后的消息列表
   */
  compress(messages) {
    const maxTokens = this._config.get('contextWindow', 32000);
    const reserveTokens = 4096; // 预留给回复
    const budget = maxTokens - reserveTokens;

    let totalTokens = this._estimateTotal(messages);
    if (totalTokens <= budget) return messages; // 无需压缩

    // 策略：保留系统提示词 + 最近 N 条消息
    const systemMsgs = messages.filter(m => m.role === 'system');
    const nonSystemMsgs = messages.filter(m => m.role !== 'system');

    const systemTokens = this._estimateTotal(systemMsgs);
    const remaining = budget - systemTokens;

    // 从最新消息向前保留
    const kept = [];
    let usedTokens = 0;
    for (let i = nonSystemMsgs.length - 1; i >= 0; i--) {
      const msgTokens = this._estimateOne(nonSystemMsgs[i]);
      if (usedTokens + msgTokens > remaining) {
        // 插入摘要占位符
        const dropped = nonSystemMsgs.slice(0, i + 1);
        kept.unshift({
          role: 'system',
          content: `[以下是 ${dropped.length} 条历史消息的摘要]\n${this._summarize(dropped)}`,
        });
        break;
      }
      usedTokens += msgTokens;
      kept.unshift(nonSystemMsgs[i]);
    }

    return [...systemMsgs, ...kept];
  }

  /**
   * 是否需要压缩
   */
  needsCompression(messages) {
    const maxTokens = this._config.get('contextWindow', 32000);
    return this._estimateTotal(messages) > maxTokens - 4096;
  }

  /** token 估算：CJK 字符 1.5 token/字，其他 4 字符/token */
  _estimateOne(msg) {
    const text = typeof msg.content === 'string' ? msg.content : JSON.stringify(msg.content);
    const cjkChars = (text.match(/[\u4e00-\u9fff]/g) || []).length;
    const otherChars = text.length - cjkChars;
    return Math.ceil(cjkChars * 1.5 + otherChars / 4) + 10; // +10 for role overhead
  }

  _estimateTotal(messages) {
    return messages.reduce((sum, m) => sum + this._estimateOne(m), 0);
  }

  /** 简单摘要：取每条消息的前 100 字符（未来可接入 LLM 生成摘要） */
  _summarize(messages) {
    return messages
      .map(m => `[${m.role}] ${(m.content || '').slice(0, 100)}`)
      .join('\n');
  }
}
```

---

### 3.7 AgentLoop（Agent 主循环）— 流式优先

**关键修订**：
- 使用 `stream()` 作为主路径，逐步 yield 内容
- 统一通过 EventBus `MESSAGE_STREAM` 发布流式内容
- 删除 `onProgress` 回调模式

```javascript
// src/agent/loop.js
class AgentLoop {
  constructor(llm, router, tools, prompts, context, events) {
    this._llm = llm;
    this._router = router;
    this._tools = tools;
    this._prompts = prompts;
    this._context = context;
    this._events = events;
    this._running = false;
    this._abortCtrl = null;
    this._maxIterations = 20;
  }

  /**
   * 执行一次对话（流式优先）
   * @param {string} userMessage
   * @param {object} options - { chatHistory }
   * @returns {Promise<string>} 最终完整回复
   */
  async run(userMessage, options = {}) {
    if (this._running) return;
    this._running = true;
    this._abortCtrl = new AbortController();

    try {
      const routing = this._router.select(userMessage);
      const systemPrompt = this._prompts.build('agent', { tools: this._tools.getDefinitions() });
      let messages = [
        { role: 'system', content: systemPrompt },
        ...(options.chatHistory || []),
        { role: 'user', content: userMessage },
      ];

      for (let i = 0; i < this._maxIterations; i++) {
        messages = this._context.compress(messages);

        let fullContent = '';
        let toolCalls = [];

        for await (const chunk of this._llm.stream(routing.providerId, {
          model: routing.model,
          messages,
          tools: this._tools.getToolDefinitions(),
        }, this._abortCtrl.signal)) {
          switch (chunk.type) {
            case 'content':
              fullContent += chunk.content;
              this._events.emit(Events.MESSAGE_STREAM, { content: chunk.content });
              break;
            case 'reasoning':
              this._events.emit(Events.MESSAGE_STREAM, { type: 'reasoning', content: chunk.content });
              break;
            case 'tool_calls':
              toolCalls = chunk.toolCalls;
              break;
          }
        }

        // 处理工具调用
        if (toolCalls.length > 0) {
          messages.push({ role: 'assistant', content: fullContent, tool_calls: toolCalls });
          for (const tc of toolCalls) {
            this._events.emit(Events.AGENT_TOOL_CALL, { name: tc.function.name });
            const result = await this._tools.execute(tc.function.name, JSON.parse(tc.function.arguments));
            messages.push({ role: 'tool', tool_call_id: tc.id, content: JSON.stringify(result) });
            this._events.emit(Events.AGENT_TOOL_RESULT, { name: tc.function.name, result });
          }
          continue;
        }

        return fullContent || '';
      }

      return '达到最大迭代次数';
    } finally {
      this._running = false;
      this._abortCtrl = null;
    }
  }

  stop() { this._abortCtrl?.abort(); }
}
```

---

### 3.8 StateManager（状态管理）

```javascript
// src/core/state.js
class StateManager {
  constructor(events) {
    this._events = events;
    this._state = {
      chat: { currentId: null, chats: [], pinnedMsgs: {}, systemPrompt: '' },
      ui: { generating: false, sidebarOpen: true, settingsOpen: false, activePanel: 'chat' },
      agent: { running: false, currentRound: 0, mode: 'idle', lastUsedModel: null, lastCategory: null },
      connection: { status: 'unknown', lastCheck: null },
      collab: { discussion: [], running: false },
    };
  }

  get(path) { /* 点路径读取 */ }

  set(path, value) {
    const oldValue = this.get(path);
    this._setByPath(this._state, path, value);
    this._events.emit('state:change', { path, value, oldValue });
    this._events.emit(`state:${path}`, value);
  }

  batch(updates) {
    const changes = [];
    for (const [path, value] of Object.entries(updates)) {
      const oldValue = this.get(path);
      this._setByPath(this._state, path, value);
      changes.push({ path, value, oldValue });
    }
    this._events.emit('state:batch', changes);
  }
}
```

---

### 3.9 ToolRegistry（工具注册中心）

```javascript
// src/tools/registry.js
class ToolRegistry {
  constructor(events) {
    this._tools = new Map();
    this._events = events;
  }

  register(name, def) {
    if (this._tools.has(name)) console.warn(`Tool "${name}" already registered, overwriting`);
    this._tools.set(name, def);
    this._events.emit(Events.TOOL_REGISTERED, { name });
  }

  unregister(name) {
    this._tools.delete(name);
    this._events.emit(Events.TOOL_UNREGISTERED, { name });
  }

  getDefinitions() {
    return Array.from(this._tools.entries()).map(([name, def]) => ({
      type: 'function',
      function: { name, description: def.description, parameters: def.parameters },
    }));
  }

  getToolDefinitions() { return this.getDefinitions(); }

  async execute(name, params) {
    const tool = this._tools.get(name);
    if (!tool) return { error: `未知工具: ${name}` };
    try {
      return await tool.execute(params);
    } catch (e) {
      return { error: e.message };
    }
  }
}
```

---

### 3.10 ChatService（聊天服务）

**关键修订**：直接调用 AgentLoop，EventBus 仅作通知。删除 `onProgress` 回调。

```javascript
// src/services/chat-service.js
class ChatService {
  constructor(agent, state, config, events) {
    this._agent = agent;
    this._state = state;
    this._config = config;
    this._events = events;
  }

  async sendMessage(content) {
    const chatId = this._state.get('chat.currentId');
    if (!chatId) this.createChat();

    this._appendMessage(chatId, { role: 'user', content });
    this._events.emit(Events.MESSAGE_SEND, { chatId, content }); // 通知

    this._state.batch({ 'agent.running': true, 'ui.generating': true });
    try {
      const history = this._getHistory(chatId);
      // 直接调用（关键路径），不依赖 EventBus 调用链
      const reply = await this._agent.run(content, { chatHistory: history });
      this._appendMessage(chatId, { role: 'assistant', content: reply });
      this._events.emit(Events.MESSAGE_RECEIVED, { chatId, content: reply }); // 通知
    } catch (e) {
      this._events.emit(Events.MESSAGE_ERROR, { error: e.message }); // 通知
    } finally {
      this._state.batch({ 'agent.running': false, 'ui.generating': false });
    }
  }

  createChat() { /* ... */ }
  switchChat(id) { /* ... */ }
  deleteChat(id) { /* ... */ }
  searchChats(query) { /* ... */ }

  _appendMessage(chatId, msg) {
    const chats = this._state.get('chat.chats');
    const chat = chats.find(c => c.id === chatId);
    if (chat) {
      chat.messages.push({ ...msg, timestamp: Date.now() });
      this._state.set('chat.chats', chats);
      this._events.emit(Events.CHAT_SAVE);
    }
  }

  _getHistory(chatId) {
    const chats = this._state.get('chat.chats');
    const chat = chats.find(c => c.id === chatId);
    return chat ? chat.messages.map(m => ({ role: m.role, content: m.content })) : [];
  }
}
```

---

### 3.11 PromptManager（提示词管理）

```javascript
// src/agent/prompt.js
class PromptManager {
  constructor(config) {
    this._config = config;
    this._templates = new Map();
  }

  init() {
    this._templates.set('agent', AgentLoop.SYSTEM_PROMPT);
    this._templates.set('brain', Collab.BRAIN_PROMPT);
    this._templates.set('codex', '你是 Codex ⚡，一位高效工程师...');
    this._templates.set('claude', '你是 Claude 🏗️，一位资深架构师...');

    const overrides = this._config.get('prompts', {});
    for (const [key, value] of Object.entries(overrides)) {
      if (value) this._templates.set(key, value);
    }
  }

  build(templateName, variables = {}) {
    let template = this._templates.get(templateName);
    if (!template) throw new Error(`Unknown prompt template: ${templateName}`);
    for (const [key, value] of Object.entries(variables)) {
      template = template.replace(new RegExp(`\\{${key}\\}`, 'g'), value);
    }
    return template;
  }

  set(templateName, content) {
    this._templates.set(templateName, content);
  }
}
```

---

### 3.12 错误类型定义

```javascript
// src/core/errors.js
class AppError extends Error {
  constructor(message, code, details) {
    super(message);
    this.name = this.constructor.name;
    this.code = code;
    this.details = details;
  }
}

class LLMError extends AppError {
  constructor(message, details) {
    super(message, 'LLM_ERROR', details);
  }
}

class ToolError extends AppError {
  constructor(message, details) {
    super(message, 'TOOL_ERROR', details);
  }
}

class ConfigError extends AppError {
  constructor(message, details) {
    super(message, 'CONFIG_ERROR', details);
  }
}

class NetworkError extends AppError {
  constructor(message, details) {
    super(message, 'NETWORK_ERROR', details);
  }
}
```

---

### 3.13 Storage（存储层）

```javascript
// src/core/storage.js
class Storage {
  constructor() {
    this._fileBackupDir = null;
  }

  /** 加载配置 — 文件为 source of truth */
  async loadConfig() {
    try {
      const fileConfig = await this._loadFromFile();
      if (fileConfig) {
        this._syncToLocalStorage(fileConfig);
        return fileConfig;
      }
    } catch (e) { /* 文件读取失败 */ }
    return this._loadFromLocalStorage();
  }

  async saveConfig(config) {
    await this._saveToFile(config);
    this._saveToLocalStorage(config);
  }

  async loadChats() { /* 类似逻辑 */ }
  async saveChats(chats) { /* 类似逻辑 */ }

  _loadFromLocalStorage() {
    const raw = localStorage.getItem('xiaoru-chat-config');
    return raw ? JSON.parse(raw) : null;
  }
  _saveToLocalStorage(data) {
    localStorage.setItem('xiaoru-chat-config', JSON.stringify(data));
  }
  _syncToLocalStorage(data) {
    localStorage.setItem('xiaoru-chat-config', JSON.stringify(data));
  }
}
```

---

## 4. 配置管理方案

### 4.1 配置层次

```
用户配置 (userData/xiaoru-chat-config.json)
    ↓ 覆盖
应用配置 (config/default.json)
    ↓ 合并
运行时状态 (内存)
```

### 4.2 配置分类

| 类别 | 存储位置 | 示例 |
|------|----------|------|
| **Provider 配置** | 用户配置 | apiKey, baseUrl, model |
| **路由规则** | 应用配置（可覆盖） | keywords, patterns, priority |
| **UI 偏好** | 用户配置 | theme, sidebarOpen, fontSize |
| **Agent 设置** | 用户配置 | temperature, maxTokens, maxRounds |
| **提示词** | 应用配置 + 用户覆盖 | systemPrompt, brainPrompt |
| **窗口状态** | 用户配置 | windowBounds |

### 4.3 配置迁移策略

```javascript
class ConfigMigration {
  static migrate(config, fromVersion) {
    if (fromVersion < 2) {
      config.contextWindow = config.contextWindow ?? 32000;
    }
    return config;
  }
}
```

迁移时：读取旧配置 → 按版本号逐级迁移 → 校验新 Schema → 写入 → 保留旧文件备份（`*.legacy.json`）。

---

## 5. 主题系统（简化版）

使用 `data-theme` 属性 + CSS 变量，不需要独立 Manager 类。

```css
/* styles/base.css */
:root {
  --bg-primary: #ffffff;
  --bg-secondary: #f5f5f5;
  --text-primary: #1a1a1a;
  --text-secondary: #666;
  --border-color: #e0e0e0;
}

[data-theme="dark"] {
  --bg-primary: #1a1a1a;
  --bg-secondary: #2a2a2a;
  --text-primary: #e0e0e0;
  --text-secondary: #999;
  --border-color: #404040;
}
```

```javascript
// 主题切换（一行代码）
function setTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  localStorage.setItem('theme', theme);
}
```

---

## 6. 迁移计划（7 Phase，含 Phase 0）

### Phase 0: 测试基线（1 天）

**目标**：建立自动化测试基线，为后续迁移提供安全网。

1. **搭建测试框架** — 安装 vitest（Vite 原生测试框架）
2. **核心流程测试** — 至少覆盖：
   - 消息发送 → LLM 调用 → 回复显示
   - 多轮对话上下文保持
   - 工具调用流程
   - 配置读写
3. **E2E 测试** — Playwright 覆盖：
   - 新建对话 → 发送消息 → 收到回复
   - 侧边栏对话切换
   - 设置页面配置修改
4. **记录当前性能基线** — 首次加载时间、消息响应时间

**验收标准**：所有测试通过，测试覆盖率 > 60%（核心模块）。  
**安全网**：后续每个 Phase 完成后运行此测试套件，确保不回退。

---

### Phase 1: 基础设施 + Vite 配置（1-2 天）

**目标**：搭建新架构骨架，引入 Vite 构建工具。

1. **引入 Vite** — `vite.config.js`（库模式，极简配置）
2. **实现核心基础设施**
   - `src/core/events.js` — 事件名常量
   - `src/core/event-bus.js` — 事件总线（含错误隔离）
   - `src/core/config.js` — 配置管理器（ajv 校验）
   - `src/core/state.js` — 状态管理
   - `src/core/errors.js` — 错误类型
   - `src/core/storage.js` — 存储层
3. **配置文件** — `config/default.json`、`config/schema.json`
4. **DI 容器骨架** — `src/app.js`

**验收标准**：所有基础设施模块有单元测试，Vite dev server 正常启动。

---

### Phase 2: LLM 层抽取（1 天）

**目标**：将分散在 3 个文件中的 LLM 调用统一。

1. **实现 `src/llm/client.js`** — 流式优先的统一客户端
2. **实现 `src/llm/stream-parser.js`** — SSE 解析
3. **实现 `src/llm/router.js`** — 路由规则配置驱动 + token 估算
4. **实现 `src/llm/providers.js`** — Provider 注册表
5. **实现 `src/llm/context.js`** — ContextManager（压缩策略）

**验收标准**：通过新 LLM 层能正常流式调用 API，ContextManager 单元测试通过。

---

### Phase 3: Agent 层重构（1 天）

**目标**：将 Agent 逻辑从 UI 中分离。

1. **实现 `src/agent/loop.js`** — 流式优先的 Agent 主循环
2. **实现 `src/agent/prompt.js`** — 提示词管理
3. **实现 `src/agent/collab.js`** — 协作逻辑

**验收标准**：Agent 循环可独立运行，流式内容通过 EventBus 正确发布。

---

### Phase 4: 工具系统重构（0.5 天）

**目标**：工具系统标准化。

1. **重构 `src/tools/registry.js`** — register/unregister 接口
2. **迁移内置工具** — `builtin/file.js`、`shell.js`、`search.js`、`memory.js`
3. **迁移 Agent 工具** — `agents/cli-agent.js`、`sub-agent.js`

**验收标准**：所有工具通过新注册中心正常工作。

---

### Phase 5a: Service 层接入（1 天）

**目标**：业务逻辑与旧 UI 分离，新 Service 层接入旧 UI。

1. **实现 `src/services/chat-service.js`** — 直接调用 AgentLoop
2. **实现 `src/services/export-service.js`
3. **Feature Flag 控制** — 新旧 Service 可切换
4. **旧 UI 通过兼容层调用新 Service**

**验收标准**：通过新 Service 层，旧 UI 的所有功能正常工作。运行 Phase 0 测试套件通过。

---

### Phase 5b: UI 层重构（1-2 天）

**目标**：UI 组件重构，主题系统简化。

1. **重构 UI 组件** — `components/message.js`、`input.js`、`sidebar.js`、`toast.js`
2. **重构 UI 视图** — `views/chat.js`、`settings.js`、`collab.js`
3. **主题系统** — CSS 变量化（`data-theme` 切换）
4. **删除 `window.Xiaoru` 兼容层**

**验收标准**：UI 通过 EventBus 接收流式更新，主题切换正常。运行 Phase 0 测试套件通过。

---

### Phase 6: 集成测试 + 清理（1 天）

**目标**：全面集成测试，清理旧代码。

1. **集成测试** — 完整对话流程、工具调用、多 Agent 协作、配置热更新
2. **性能测试** — 与 Phase 0 基线对比
3. **清理旧代码** — 删除已迁移的旧文件
4. **更新文档**

**验收标准**：所有测试通过，性能不低于基线，无旧代码残留。

---

### Feature Flag 机制

```javascript
// src/core/feature-flags.js
class FeatureFlags {
  constructor(config) {
    this._flags = config.get('featureFlags', {});
  }

  isEnabled(flag) {
    return this._flags[flag] ?? false;
  }
}

// 用法示例
if (flags.isEnabled('useNewChatService')) {
  return newChatService.sendMessage(content);
} else {
  return oldSendMessage(content);
}
```

---

### 迁移顺序图

```
Phase 0 (测试基线) ← 安全网：后续每个 Phase 都运行此测试
       ↓
Phase 1 (基础设施 + Vite)
  ├── events.js, event-bus.js
  ├── config.js, state.js, errors.js, storage.js
  └── app.js (DI 容器)
       ↓
Phase 2 (LLM 层)              Phase 4 (工具系统)
  ├── client.js (流式优先)       ├── registry.js
  ├── stream-parser.js           ├── builtin/*.js
  ├── router.js                  └── agents/*.js
  ├── providers.js
  └── context.js (新增)
       ↓                            ↓
Phase 3 (Agent 层)             Phase 5a (Service 层)
  ├── loop.js (流式优先)          ├── chat-service.js
  ├── prompt.js                   ├── export-service.js
  └── collab.js                   └── Feature Flag 切换
       ↓                            ↓
                    Phase 5b (UI 层重构)
                      ├── components/*.js
                      ├── views/*.js
                      └── 删除 window.Xiaoru
                           ↓
                    Phase 6 (集成测试 + 清理)
                      ├── 全量测试
                      ├── 性能对比
                      └── 清理旧代码
```

---

## 7. 关键决策清单

| # | 决策 | 理由 |
|---|------|------|
| 1 | **引入 Vite（库模式）** | DI 容器需要 ES Module 支持；Vite 配置极简，dev server 开箱即用；原方案"不引入构建工具"与 DI 矛盾（Codex P0-3） |
| 2 | **EventBus 仅作通知，关键路径保留直接调用** | EventBus 是松散的字符串事件，无类型安全、无调用链追踪；纯事件驱动的关键路径不可控（Codex P0-2） |
| 3 | **EventBus 实现 handler 错误隔离** | 单个 handler 抛异常不应阻断其他 handler；增加 `_debug` 模式支持事件流可视化（Codex P0-2） |
| 4 | **增加 Phase 0 测试基线** | 6 个 Phase 线性执行，中间任何一步失败都可能导致新旧代码都不工作；测试基线是唯一安全网（Codex P0-1） |
| 5 | **Phase 5 拆分为 5a/5b** | Phase 5a 先接入新 Service 层（旧 UI 不变），验证通过后再 Phase 5b 重构 UI；降低一次性切换风险（Codex P0-1） |
| 6 | **插件系统推迟到后续迭代** | 当前处于重构阶段，无已知第三方插件需求；Plugin Sandbox 实现成本高；ToolRegistry 的 register/unregister 已预留扩展点（Codex P1-1） |
| 7 | **使用 ajv 进行配置 Schema 校验** | ajv 体积小（~50KB）、性能好、生态成熟；校验失败拒绝写入 + 发出事件（Codex P1-2） |
| 8 | **configVersion 迁移机制** | 支持自动升级旧配置格式，避免用户手动迁移（Codex P1-2） |
| 9 | **流式渲染统一走 EventBus `MESSAGE_STREAM`** | 删除 `onProgress` 回调模式，统一路径：`LLMClient.stream()` → AgentLoop → EventBus → UI；减少混淆（Codex P1-4） |
| 10 | **LLMClient.stream() 作为主路径** | 流式是主要使用场景；`call()` 仅用于 testConnection 等简单场景（Codex P1-4） |
| 11 | **新增 ContextManager** | token 预算管理、滑动窗口压缩、摘要策略；避免超长对话导致 API 报错（Codex P1-5） |
| 12 | **token 估算采用字符数/4 方案** | 简单但足够准确；中文 1 字 ≈ 1.5 token，英文 4 字符 ≈ 1 token；无需引入 tiktoken 依赖 |
| 13 | **事件名常量独立为 `events.js`** | 避免循环依赖风险；任何模块都可以 import 常量而不依赖 event-bus.js（Codex P2-4） |
| 14 | **错误类型分层定义** | LLMError、ToolError、ConfigError、NetworkError 继承 AppError；便于上层按类型处理（Codex P2-1） |
| 15 | **Storage 文件为主、localStorage 为缓存** | 文件为 source of truth，启动时从文件同步到 localStorage；解决双写一致性问题（Codex P2-2） |
| 16 | **主题系统用 CSS 变量 + data-theme** | 独立 ThemeManager 类过度设计；CSS 变量 + 属性选择器即可实现主题切换（Codex P2-3） |
| 17 | **保留 `window.Xiaoru` 过渡兼容层** | 一次性改造所有模块风险高；兼容层允许新旧模块共存；Phase 5b 完成后删除 |
| 18 | **Feature Flag 控制新旧模块切换** | 每个 Phase 可通过 Feature Flag 灰度验证；出错可快速回退 |

---

## 8. 立即开始的 Phase 0 具体任务清单

### 任务 1：搭建测试框架（2 小时）
- [ ] 安装 vitest + @vitest/ui
- [ ] 安装 playwright（E2E 测试）
- [ ] 创建 `tests/unit/` 和 `tests/e2e/` 目录
- [ ] 配置 `vitest.config.js`
- [ ] 编写一个简单的 smoke test 确认框架工作

### 任务 2：核心对话流程测试（3 小时）
- [ ] 测试：用户输入消息 → 调用 LLM API → 返回回复
- [ ] 测试：流式消息正确拼接
- [ ] 测试：多轮对话上下文保持
- [ ] 测试：对话历史持久化（localStorage + 文件）
- [ ] 测试：对话切换、删除

### 任务 3：工具调用流程测试（1.5 小时）
- [ ] 测试：Agent 检测到工具调用意图
- [ ] 测试：工具执行返回结果
- [ ] 测试：工具结果反馈给 LLM 继续对话
- [ ] 测试：工具执行错误处理

### 任务 4：配置读写测试（1 小时）
- [ ] 测试：默认配置加载
- [ ] 测试：用户配置覆盖默认配置
- [ ] 测试：Provider 配置读取
- [ ] 测试：路由规则配置读取

### 任务 5：E2E 测试（2 小时）
- [ ] 测试：新建对话 → 发送消息 → 收到回复
- [ ] 测试：侧边栏对话列表显示
- [ ] 测试：对话切换后消息正确显示
- [ ] 测试：设置页面打开/关闭
- [ ] 测试：主题切换（亮色/暗色）

### 任务 6：记录性能基线（0.5 小时）
- [ ] 记录首次加载时间
- [ ] 记录消息发送到首次 token 返回时间
- [ ] 记录 10 轮对话后的内存占用
- [ ] 保存基线数据到 `tests/baseline.json`

---

**Phase 0 总工时**：约 1 天  
**Phase 0 完成标志**：所有测试通过，基线数据记录完成，后续每个 Phase 结束后重新运行此测试套件。

---

## 附录 A: 模块依赖关系图

```
                    ┌─────────────┐
                    │   app.js    │
                    │ (DI 容器)   │
                    └──────┬──────┘
                           │
          ┌────────────────┼────────────────┐
          │                │                │
    ┌─────▼─────┐   ┌─────▼─────┐   ┌─────▼─────┐
    │ ChatService│   │  UI Views │   │ CollabSvc │
    └─────┬─────┘   └─────┬─────┘   └─────┬─────┘
          │               │               │
          │  (直接调用)    │ (EventBus)    │ (直接调用)
          │               │               │
    ┌─────▼─────┐   ┌─────▼─────┐   ┌─────▼─────┐
    │ AgentLoop │   │Components │   │ AgentLoop │
    └─────┬─────┘   └───────────┘   └───────────┘
          │
    ┌─────▼─────┐
    │ModelRouter│
    └─────┬─────┘
          │
    ┌─────▼─────┐
    │ LLMClient │
    └─────┬─────┘
          │
    ┌─────▼──────────────────────────────┐
    │  EventBus (通知) + Config (ajv)    │
    │  StateManager + Storage (文件优先)  │
    └────────────────────────────────────┘
```

## 附录 B: 事件清单

| 事件名 | 触发时机 | 数据 |
|--------|---------|------|
| `message:send` | 用户发送消息 | `{ chatId, content }` |
| `message:received` | 收到 AI 回复 | `{ chatId, content }` |
| `message:stream` | 流式内容到达 | `{ content, type? }` |
| `message:error` | 消息处理错误 | `{ error }` |
| `chat:new` | 创建新对话 | `{ chatId }` |
| `chat:switch` | 切换对话 | `{ chatId }` |
| `chat:delete` | 删除对话 | `{ chatId }` |
| `chat:save` | 对话数据变更 | `{}` |
| `agent:start` | Agent 开始运行 | `{ message }` |
| `agent:tool-call` | 调用工具 | `{ name }` |
| `agent:tool-result` | 工具返回结果 | `{ name, result }` |
| `agent:done` | Agent 完成 | `{ content }` |
| `agent:error` | Agent 错误 | `{ error }` |
| `collab:start` | 协作开始 | `{ task }` |
| `collab:round` | 协作轮次 | `{ round, maxRounds }` |
| `collab:decision` | Brain 决策 | `{ decision }` |
| `collab:done` | 协作完成 | `{}` |
| `config:change` | 配置变更 | `{ path, value }` |
| `config:validation-error` | 配置校验失败 | `{ path, errors }` |
| `theme:change` | 主题变更 | `{ theme }` |
| `provider:change` | Provider 变更 | `{ providerId }` |
| `state:*` | 状态变更 | `{ path, value }` |
| `tool:registered` | 工具注册 | `{ name }` |
| `tool:unregistered` | 工具注销 | `{ name }` |

## 附录 C: Codex 审查意见处理追踪

| 编号 | 级别 | 问题 | 处理方式 | 对应章节 |
|------|------|------|----------|----------|
| P0-1 | 🔴 | 迁移计划无安全网 | 增加 Phase 0 测试基线，Phase 5 拆分为 5a/5b，增加 Feature Flag | §6 |
| P0-2 | 🔴 | EventBus 脆弱 | 增加 handler 错误隔离，关键路径保留直接调用，增加调试工具 | §3.1 |
| P0-3 | 🔴 | 无构建工具 vs DI 矛盾 | 引入 Vite（库模式） | §1.3, §2.2 |
| P1-1 | 🟡 | 插件系统过度设计 | 推迟到后续迭代，仅保留 ToolRegistry 扩展点 | §7 #6 |
| P1-2 | 🟡 | 配置 Schema 缺失 | 使用 ajv 校验，增加 configVersion 迁移 | §3.3 |
| P1-3 | 🟡 | 路由评分简单 | 增加 token 估算、excludeKeywords、用户偏好权重 | §3.5 |
| P1-4 | 🟡 | 流式渲染路径不清 | 统一走 EventBus `MESSAGE_STREAM`，删除 onProgress | §3.7, §3.10 |
| P1-5 | 🟡 | ContextManager 缺失 | 新增 §3.6，含压缩策略和 token 预算 | §3.6 |
| P2-1 | 🟢 | 错误类型简略 | 定义分层错误类型 | §3.12 |
| P2-2 | 🟢 | Storage 双写不明确 | 文件为 source of truth，localStorage 为缓存 | §3.13 |
| P2-3 | 🟢 | 主题系统过度设计 | 简化为 CSS 变量 + data-theme | §5 |
| P2-4 | 🟢 | 事件常量循环依赖风险 | 独立为 events.js | §3.2 |
| P2-5 | 🟢 | 缺少性能考量 | Phase 0 记录基线，Phase 6 对比 | §6 Phase 0/6 |