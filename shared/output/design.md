# Xiaoru Chat 完整重构方案设计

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

**依赖规则**：上层可依赖下层，同层可互相依赖，下层不可依赖上层。通过 EventBus 实现跨层通信。

### 1.3 核心设计原则

1. **依赖注入** — 模块通过构造函数接收依赖，不直接 import 全局单例
2. **事件驱动** — 模块间通过 EventBus 解耦通信
3. **接口隔离** — 每个模块只暴露必要的公共接口
4. **配置外置** — 所有可变配置移至配置文件，代码只读取配置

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
│   │   ├── event-bus.js     # 全局事件总线
│   │   ├── storage.js       # 持久化存储（localStorage + 文件双写）
│   │   ├── config.js        # 配置管理器（统一读写、schema 校验）
│   │   ├── state.js         # 全局状态管理（响应式状态树）
│   │   └── errors.js        # 统一错误类型定义
│   │
│   ├── llm/                 # LLM 通信层
│   │   ├── client.js        # 统一 HTTP 客户端（fetch 封装、重试、超时）
│   │   ├── providers.js     # Provider 注册表（从配置加载，不再硬编码）
│   │   ├── router.js        # 模型路由（规则引擎 + 用户覆盖）
│   │   ├── stream-parser.js # SSE 流式解析器
│   │   └── context.js       # 上下文压缩与 token 管理
│   │
│   ├── agent/               # Agent 逻辑层
│   │   ├── loop.js          # Agent 主循环（工具调用编排）
│   │   ├── prompt.js        # 系统提示词管理（模板 + 变量替换）
│   │   └── collab.js        # 多 Agent 协作编排
│   │
│   ├── tools/               # 工具系统
│   │   ├── registry.js      # 工具注册中心（插件化注册）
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
│   ├── ui/                  # UI 层
│   │   ├── components/      # 可复用组件
│   │   │   ├── message.js   # 消息气泡组件
│   │   │   ├── input.js     # 输入框组件
│   │   │   ├── sidebar.js   # 侧边栏组件
│   │   │   └── toast.js     # 提示组件
│   │   ├── views/           # 页面视图
│   │   │   ├── chat.js      # 聊天视图（组装组件）
│   │   │   ├── settings.js  # 设置视图
│   │   │   └── collab.js    # 协作视图
│   │   ├── themes/          # 主题系统
│   │   │   ├── manager.js   # 主题管理器
│   │   │   ├── light.css    # 亮色主题变量
│   │   │   └── dark.css     # 暗色主题变量
│   │   └── dom.js           # DOM 工具函数
│   │
│   └── plugins/             # 插件系统
│       ├── loader.js        # 插件加载器
│       ├── api.js           # 插件 API（暴露给插件开发者）
│       └── sandbox.js       # 插件沙箱（隔离执行）
│
├── config/
│   ├── default.json         # 默认配置（随应用分发）
│   ├── schema.json          # 配置 JSON Schema（校验用）
│   └── providers.json       # Provider 定义（可由用户扩展）
│
├── assets/
│   ├── images/              # 图标资源
│   └── fonts/               # 字体资源
│
├── index.html               # 主页面
├── styles/
│   ├── base.css             # 基础样式 reset
│   ├── layout.css           # 布局样式
│   ├── components.css       # 组件样式
│   └── utilities.css        # 工具类样式
│
└── package.json
```

### 2.1 文件命名规范

| 类型 | 规范 | 示例 |
|------|------|------|
| 模块文件 | kebab-case.js | `chat-service.js` |
| CSS 文件 | kebab-case.css | `components.css` |
| 配置文件 | kebab-case.json | `providers.json` |
| 目录 | kebab-case | `src/llm/` |

---

## 3. 核心模块设计

### 3.1 EventBus（事件总线）

**职责**：解耦模块间通信，替代直接的全局变量访问。

```javascript
// src/core/event-bus.js
class EventBus {
  constructor() {
    this._listeners = new Map();
    this._history = []; // 调试用
  }

  /**
   * 订阅事件
   * @param {string} event - 事件名
   * @param {Function} handler - 处理函数
   * @returns {Function} 取消订阅函数
   */
  on(event, handler) { /* ... */ }

  /**
   * 一次性订阅
   */
  once(event, handler) { /* ... */ }

  /**
   * 发布事件
   * @param {string} event - 事件名
   * @param {*} data - 事件数据
   */
  emit(event, data) { /* ... */ }

  /**
   * 取消所有订阅
   */
  off(event, handler) { /* ... */ }
}

// 预定义事件名常量
const Events = {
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
  THEME_CHANGE: 'theme:change',
  PROVIDER_CHANGE: 'provider:change',
};
```

**依赖**：无  
**被依赖**：所有模块

---

### 3.2 ConfigManager（配置管理器）

**职责**：统一管理所有配置的读写、校验、变更通知。

```javascript
// src/core/config.js
class ConfigManager {
  /**
   * @param {Storage} storage - 存储后端
   * @param {EventBus} events - 事件总线
   */
  constructor(storage, events) {
    this._storage = storage;
    this._events = events;
    this._cache = null;
    this._schema = null;
  }

  /**
   * 初始化：加载配置 + schema
   */
  async init() {
    this._schema = await this._loadSchema();
    this._cache = await this._storage.loadConfig();
    // 合并默认配置
    this._cache = this._mergeDefaults(this._cache);
  }

  /**
   * 获取配置值（支持点路径）
   * @param {string} path - 配置路径，如 'providers.brain.apiKey'
   * @param {*} defaultValue - 默认值
   * @returns {*}
   */
  get(path, defaultValue) { /* ... */ }

  /**
   * 设置配置值
   * @param {string} path - 配置路径
   * @param {*} value - 值
   */
  set(path, value) {
    // 校验 → 更新缓存 → 持久化 → 发布变更事件
    this._validate(path, value);
    this._setByPath(this._cache, path, value);
    await this._persist();
    this._events.emit(Events.CONFIG_CHANGE, { path, value });
  }

  /**
   * 获取整个配置对象（只读副本）
   */
  getAll() { return structuredClone(this._cache); }

  /**
   * 获取 Provider 配置
   */
  getProvider(providerId) {
    return this.get(`providers.${providerId}`, null);
  }

  /**
   * Schema 校验
   */
  _validate(path, value) { /* ... */ }
}
```

**配置 Schema 示例** (`config/schema.json`)：
```json
{
  "type": "object",
  "properties": {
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
    "collabMaxRounds": { "type": "integer", "minimum": 1, "maximum": 20 }
  }
}
```

**依赖**：Storage, EventBus  
**被依赖**：所有需要配置的模块

---

### 3.3 StateManager（状态管理）

**职责**：管理运行时状态，提供响应式更新。

```javascript
// src/core/state.js
class StateManager {
  constructor(events) {
    this._events = events;
    this._state = {
      // 聊天状态
      chat: {
        currentId: null,
        chats: [],
        pinnedMsgs: {},
        systemPrompt: '',
      },
      // UI 状态
      ui: {
        generating: false,
        sidebarOpen: true,
        settingsOpen: false,
        activePanel: 'chat',
      },
      // Agent 状态
      agent: {
        running: false,
        currentRound: 0,
        mode: 'idle', // idle | thinking | tool-call | collab
      },
      // 连接状态
      connection: {
        status: 'unknown', // online | offline | unknown
        lastCheck: null,
      },
    };
  }

  /**
   * 获取状态（支持点路径）
   */
  get(path) { /* ... */ }

  /**
   * 更新状态（自动发布变更事件）
   */
  set(path, value) {
    const oldValue = this.get(path);
    this._setByPath(this._state, path, value);
    this._events.emit('state:change', { path, value, oldValue });
    this._events.emit(`state:${path}`, value);
  }

  /**
   * 批量更新（只触发一次事件）
   */
  batch(updates) { /* ... */ }
}
```

**依赖**：EventBus  
**被依赖**：UI 层、Service 层

---

### 3.4 LLMClient（LLM 客户端）

**职责**：统一的 LLM API 调用封装，处理 HTTP 请求、重试、超时。

```javascript
// src/llm/client.js
class LLMClient {
  /**
   * @param {ConfigManager} config
   * @param {EventBus} events
   */
  constructor(config, events) {
    this._config = config;
    this._events = events;
  }

  /**
   * 调用 LLM（非流式）
   * @param {string} providerId - Provider ID
   * @param {object} params - { model, messages, tools, temperature, maxTokens }
   * @param {AbortSignal} signal
   * @returns {Promise<object>} { content, toolCalls, usage }
   */
  async call(providerId, params, signal) { /* ... */ }

  /**
   * 调用 LLM（流式）
   * @returns {AsyncGenerator<{type, content}>}
   */
  async *stream(providerId, params, signal) {
    // yield { type: 'content', content: '...' }
    // yield { type: 'reasoning', content: '...' }
    // yield { type: 'tool_calls', toolCalls: [...] }
    // yield { type: 'done', usage: {...} }
  }

  /**
   * 测试连接
   */
  async testConnection(providerId) { /* ... */ }

  /**
   * 内部：构建请求
   */
  _buildRequest(providerId, params) {
    const provider = this._config.getProvider(providerId);
    const baseUrl = provider.customUrl || provider.defaultBaseUrl;
    const body = {
      model: params.model,
      messages: params.messages,
      temperature: params.temperature ?? 0.3,
      max_tokens: params.maxTokens ?? 8192,
      stream: params.stream ?? false,
    };
    if (params.tools?.length) {
      body.tools = params.tools;
      body.tool_choice = 'auto';
    }
    return { url: `${baseUrl}/chat/completions`, body, apiKey: provider.apiKey };
  }
}
```

**依赖**：ConfigManager, EventBus  
**被依赖**：AgentLoop, CollabService

---

### 3.5 ModelRouter（模型路由器）

**职责**：根据消息内容选择最优模型，管理 fallback 链。

```javascript
// src/llm/router.js
class ModelRouter {
  /**
   * @param {ConfigManager} config
   */
  constructor(config) {
    this._config = config;
    this._rules = [];  // 从配置加载
    this._userOverride = null;
    this._stats = { total: 0, byCategory: {}, fallbacks: 0 };
  }

  /**
   * 初始化：从配置加载路由规则
   */
  init() {
    const rulesConfig = this._config.get('routing.rules', []);
    this._rules = rulesConfig.map(r => new RoutingRule(r));
  }

  /**
   * 选择模型
   * @param {string} message - 用户消息
   * @returns {{ providerId, model, category, confidence }}
   */
  select(message) {
    if (this._userOverride) return { ...this._userOverride, category: 'override', confidence: 1 };
    // 对每条规则计算分数，返回最高分
    return this._scoreRules(message);
  }

  /**
   * 获取 fallback 链
   */
  getFallbackChain(primaryModel) { /* ... */ }

  /**
   * 设置用户覆盖
   */
  setOverride(providerId, model) { /* ... */ }
}

/**
 * 路由规则（从配置实例化）
 */
class RoutingRule {
  constructor(config) {
    this.category = config.category;
    this.model = config.model;
    this.providerId = config.providerId;
    this.keywords = config.keywords || [];
    this.patterns = (config.patterns || []).map(p => new RegExp(p, 'i'));
    this.priority = config.priority || 0;
    this.minTokens = config.minTokens;
  }

  score(message, tokenEstimate) {
    let score = 0;
    // 关键词匹配
    const msgLower = message.toLowerCase();
    for (const kw of this.keywords) {
      if (msgLower.includes(kw.toLowerCase())) score += 10;
    }
    // 正则匹配
    for (const pat of this.patterns) {
      if (pat.test(message)) score += 15;
    }
    // 长文本
    if (this.minTokens && tokenEstimate >= this.minTokens) score += this.priority * 5;
    return score + this.priority;
  }
}
```

**配置示例** (`config/default.json` 片段)：
```json
{
  "routing": {
    "rules": [
      {
        "category": "simple_chat",
        "model": "mimo-v2.5",
        "providerId": "brain",
        "keywords": ["你好", "谢谢", "hi", "hello"],
        "priority": 1
      },
      {
        "category": "coding",
        "model": "mimo-v2.5-pro",
        "providerId": "brain",
        "keywords": ["代码", "bug", "函数", "API", "debug"],
        "patterns": ["```[\\s\\S]*```", "\\.(js|py|ts|go)\\b"],
        "priority": 3
      }
    ]
  }
}
```

**依赖**：ConfigManager  
**被依赖**：AgentLoop

---

### 3.6 AgentLoop（Agent 主循环）

**职责**：编排 LLM 调用 → 工具执行 → 结果反馈的循环。

```javascript
// src/agent/loop.js
class AgentLoop {
  /**
   * @param {LLMClient} llm
   * @param {ModelRouter} router
   * @param {ToolRegistry} tools
   * @param {PromptManager} prompts
   * @param {ContextManager} context
   * @param {EventBus} events
   */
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
   * 执行一次对话
   * @param {string} userMessage
   * @param {object} options - { chatHistory, onProgress }
   * @returns {Promise<string>} 最终回复
   */
  async run(userMessage, options = {}) {
    if (this._running) return;
    this._running = true;
    this._abortCtrl = new AbortController();

    try {
      const routing = this._router.select(userMessage);
      const systemPrompt = this._prompts.build('agent', { tools: this._tools.getDefinitions() });
      const messages = [
        { role: 'system', content: systemPrompt },
        ...(options.chatHistory || []),
        { role: 'user', content: userMessage },
      ];

      for (let i = 0; i < this._maxIterations; i++) {
        const compressed = this._context.compress(messages);
        const response = await this._llm.call(routing.providerId, {
          model: routing.model,
          messages: compressed,
          tools: this._tools.getToolDefinitions(),
        }, this._abortCtrl.signal);

        // 发布流式内容
        if (response.content) {
          this._events.emit(Events.AGENT_TOOL_RESULT, { content: response.content });
        }

        // 处理工具调用
        if (response.toolCalls?.length > 0) {
          messages.push({ role: 'assistant', content: response.content, tool_calls: response.toolCalls });
          for (const tc of response.toolCalls) {
            this._events.emit(Events.AGENT_TOOL_CALL, { name: tc.function.name });
            const result = await this._tools.execute(tc.function.name, JSON.parse(tc.function.arguments));
            messages.push({ role: 'tool', tool_call_id: tc.id, content: JSON.stringify(result) });
            this._events.emit(Events.AGENT_TOOL_RESULT, { name: tc.function.name, result });
          }
          continue;
        }

        // 无工具调用 → 返回最终回复
        return response.content || '';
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

**依赖**：LLMClient, ModelRouter, ToolRegistry, PromptManager, ContextManager, EventBus  
**被依赖**：ChatService

---

### 3.7 ToolRegistry（工具注册中心）

**职责**：管理工具的注册、定义、执行，支持插件动态注册。

```javascript
// src/tools/registry.js
class ToolRegistry {
  constructor(events) {
    this._tools = new Map();
    this._events = events;
  }

  /**
   * 注册工具
   * @param {string} name - 工具名
   * @param {ToolDefinition} def - 工具定义
   */
  register(name, def) {
    if (this._tools.has(name)) {
      console.warn(`Tool "${name}" already registered, overwriting`);
    }
    this._tools.set(name, def);
    this._events.emit('tool:registered', { name });
  }

  /**
   * 注销工具
   */
  unregister(name) {
    this._tools.delete(name);
    this._events.emit('tool:unregistered', { name });
  }

  /**
   * 获取所有工具定义（OpenAI function calling 格式）
   */
  getDefinitions() {
    return Array.from(this._tools.entries()).map(([name, def]) => ({
      type: 'function',
      function: {
        name,
        description: def.description,
        parameters: def.parameters,
      }
    }));
  }

  /**
   * 执行工具
   */
  async execute(name, params) {
    const tool = this._tools.get(name);
    if (!tool) return { error: `未知工具: ${name}` };
    try {
      // 参数校验
      this._validateParams(tool.parameters, params);
      return await tool.execute(params);
    } catch (e) {
      return { error: e.message };
    }
  }

  _validateParams(schema, params) { /* ... */ }
}

/**
 * 工具定义接口
 * @typedef {object} ToolDefinition
 * @property {string} description
 * @property {object} parameters - JSON Schema
 * @property {Function} execute - (params) => Promise<any>
 */
```

**依赖**：EventBus  
**被依赖**：AgentLoop, CollabService, Plugins

---

### 3.8 ChatService（聊天服务）

**职责**：管理对话生命周期，协调消息收发与持久化。

```javascript
// src/services/chat-service.js
class ChatService {
  /**
   * @param {AgentLoop} agent
   * @param {StateManager} state
   * @param {ConfigManager} config
   * @param {EventBus} events
   */
  constructor(agent, state, config, events) {
    this._agent = agent;
    this._state = state;
    this._config = config;
    this._events = events;
  }

  /**
   * 发送消息
   */
  async sendMessage(content) {
    const chatId = this._state.get('chat.currentId');
    if (!chatId) this.createChat();

    // 保存用户消息
    this._appendMessage(chatId, { role: 'user', content });
    this._events.emit(Events.MESSAGE_SEND, { chatId, content });

    // 调用 Agent
    this._state.set('agent.running', true);
    try {
      const history = this._getHistory(chatId);
      const reply = await this._agent.run(content, {
        chatHistory: history,
        onProgress: (text) => this._events.emit(Events.MESSAGE_STREAM, { content: text }),
      });
      this._appendMessage(chatId, { role: 'assistant', content: reply });
      this._events.emit(Events.MESSAGE_RECEIVED, { chatId, content: reply });
    } catch (e) {
      this._events.emit(Events.MESSAGE_ERROR, { error: e.message });
    } finally {
      this._state.set('agent.running', false);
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
}
```

**依赖**：AgentLoop, StateManager, ConfigManager, EventBus  
**被依赖**：UI 层

---

### 3.9 PromptManager（提示词管理）

**职责**：管理系统提示词模板，支持变量替换和版本管理。

```javascript
// src/agent/prompt.js
class PromptManager {
  constructor(config) {
    this._config = config;
    this._templates = new Map();
  }

  init() {
    // 注册内置模板
    this._templates.set('agent', AgentLoop.SYSTEM_PROMPT);
    this._templates.set('brain', Collab.BRAIN_PROMPT);
    this._templates.set('codex', '你是 Codex ⚡，一位高效工程师...');
    this._templates.set('claude', '你是 Claude 🏗️，一位资深架构师...');

    // 从配置加载用户自定义覆盖
    const overrides = this._config.get('prompts', {});
    for (const [key, value] of Object.entries(overrides)) {
      if (value) this._templates.set(key, value);
    }
  }

  /**
   * 构建提示词（模板 + 变量替换）
   * @param {string} templateName
   * @param {object} variables
   * @returns {string}
   */
  build(templateName, variables = {}) {
    let template = this._templates.get(templateName);
    if (!template) throw new Error(`Unknown prompt template: ${templateName}`);
    for (const [key, value] of Object.entries(variables)) {
      template = template.replace(new RegExp(`\\{${key}\\}`, 'g'), value);
    }
    return template;
  }

  /**
   * 覆盖模板（用户自定义）
   */
  set(templateName, content) {
    this._templates.set(templateName, content);
  }
}
```

---

## 4. 插件系统设计

### 4.1 架构

```
┌──────────────────────────────────────┐
│           Plugin Loader              │
│  - 扫描 plugins/ 目录                │
│  - 加载 plugin.json 清单             │
│  - 注入 Plugin API                   │
├──────────────────────────────────────┤
│           Plugin API                 │
│  - registerTool(name, def)           │
│  - registerPrompt(name, template)    │
│  - registerRoute(rule)               │
│  - on(event, handler)                │
│  - getConfig() / setConfig()         │
├──────────────────────────────────────┤
│           Plugin Sandbox             │
│  - 限制 API 访问范围                 │
│  - 错误隔离                         │
│  - 超时控制                         │
└──────────────────────────────────────┘
```

### 4.2 插件清单格式

```json
// plugins/my-plugin/plugin.json
{
  "name": "my-plugin",
  "version": "1.0.0",
  "description": "自定义工具插件",
  "author": "user",
  "main": "index.js",
  "permissions": ["tools", "events"],
  "config": {
    "apiKey": { "type": "string", "required": false }
  }
}
```

### 4.3 插件 API

```javascript
// src/plugins/api.js
class PluginAPI {
  /**
   * @param {ToolRegistry} tools
   * @param {EventBus} events
   * @param {ConfigManager} config
   */
  constructor(tools, events, config) {
    this._tools = tools;
    this._events = events;
    this._config = config;
  }

  /**
   * 为指定插件创建沙箱 API
   * @param {string} pluginId
   * @param {string[]} permissions
   */
  createSandbox(pluginId, permissions) {
    const api = {};

    if (permissions.includes('tools')) {
      api.registerTool = (name, def) => {
        this._tools.register(`plugin.${pluginId}.${name}`, def);
      };
    }

    if (permissions.includes('events')) {
      api.on = (event, handler) => this._events.on(event, handler);
      api.emit = (event, data) => this._events.emit(event, data);
    }

    if (permissions.includes('config')) {
      api.getConfig = () => this._config.get(`plugins.${pluginId}`, {});
      api.setConfig = (key, value) => this._config.set(`plugins.${pluginId}.${key}`, value);
    }

    // 只读访问
    api.getProviderConfig = (id) => this._config.getProvider(id);

    return Object.freeze(api);
  }
}
```

### 4.4 插件示例

```javascript
// plugins/weather/index.js
module.exports = function activate(api) {
  api.registerTool('weather', {
    description: '查询天气',
    parameters: {
      type: 'object',
      properties: {
        city: { type: 'string', description: '城市名' }
      },
      required: ['city']
    },
    async execute({ city }) {
      const res = await fetch(`https://api.weather.com/${city}`);
      return await res.json();
    }
  });

  api.on('message:send', ({ content }) => {
    console.log('Weather plugin: message sent');
  });
};
```

### 4.5 插件加载器

```javascript
// src/plugins/loader.js
class PluginLoader {
  constructor(pluginApi, config) {
    this._api = pluginApi;
    this._config = config;
    this._loaded = new Map();
  }

  /**
   * 加载所有插件
   */
  async loadAll() {
    const pluginDirs = await this._scanPluginDirs();
    for (const dir of pluginDirs) {
      await this.load(dir);
    }
  }

  /**
   * 加载单个插件
   */
  async load(dir) {
    const manifest = JSON.parse(await readFile(join(dir, 'plugin.json')));
    const enabled = this._config.get(`plugins.${manifest.name}.enabled`, true);
    if (!enabled) return;

    const sandbox = this._api.createSandbox(manifest.name, manifest.permissions);
    const plugin = require(join(dir, manifest.main));
    await plugin(sandbox);
    this._loaded.set(manifest.name, { manifest, dir, sandbox });
    console.log(`[Plugin] Loaded: ${manifest.name} v${manifest.version}`);
  }

  /**
   * 卸载插件
   */
  unload(name) { /* 清理注册的工具和事件监听 */ }
}
```

---

## 5. 配置管理方案

### 5.1 配置层次

```
用户配置 (userData/xiaoru-chat-config.json)
    ↓ 覆盖
应用配置 (config/default.json)
    ↓ 合并
运行时状态 (内存)
```

### 5.2 配置分类

| 类别 | 存储位置 | 示例 |
|------|----------|------|
| **Provider 配置** | 用户配置 | apiKey, baseUrl, model |
| **路由规则** | 应用配置（可覆盖） | keywords, patterns, priority |
| **UI 偏好** | 用户配置 | theme, sidebarOpen, fontSize |
| **Agent 设置** | 用户配置 | temperature, maxTokens, maxRounds |
| **提示词** | 应用配置 + 用户覆盖 | systemPrompt, brainPrompt |
| **插件配置** | 用户配置 | 每个插件的独立配置段 |
| **窗口状态** | 用户配置 | windowBounds |

### 5.3 配置文件格式

```json
// config/default.json（随应用分发，不修改）
{
  "version": 1,
  "providers": {
    "brain": {
      "name": "Brain 主 Agent",
      "defaultBaseUrl": "https://token-plan-cn.xiaomimimo.com/v1",
      "role": "brain",
      "models": [
        { "id": "mimo-v2.5", "name": "MiMo v2.5" },
        { "id": "mimo-v2.5-pro", "name": "MiMo v2.5 Pro" }
      ]
    },
    "claude": {
      "name": "Claude 架构师",
      "defaultBaseUrl": "https://aibot-srv.easyclaw.cn",
      "role": "architect",
      "models": [
        { "id": "claude-sonnet-4", "name": "Claude Sonnet 4" }
      ]
    }
  },
  "routing": {
    "rules": [ /* ... */ ]
  },
  "defaults": {
    "temperature": 0.7,
    "maxTokens": 8192,
    "stream": true,
    "theme": "light",
    "collabMaxRounds": 5
  }
}
```

```json
// 用户配置 (userData/xiaoru-chat-config.json)
{
  "version": 1,
  "providers": {
    "brain": {
      "apiKey": "sk-xxx",
      "baseUrl": "",
      "model": "mimo-v2.5-pro"
    }
  },
  "temperature": 0.7,
  "theme": "dark",
  "windowBounds": { "x": 100, "y": 100, "width": 1280, "height": 800 },
  "chats": [],
  "plugins": {}
}
```

### 5.4 配置迁移策略

重构时需要将当前分散在 localStorage 和文件中的配置统一迁移到新格式：

1. 读取旧 `xiaoru-chat-config.json`
2. 映射到新 schema
3. 写入新格式
4. 保留旧文件作为备份（`*.legacy.json`）

---

## 6. 状态管理方案

### 6.1 状态树结构

```javascript
{
  chat: {
    currentId: null,
    chats: [],
    pinnedMsgs: {},
    systemPrompt: '',
  },
  ui: {
    generating: false,
    sidebarOpen: true,
    settingsOpen: false,
    activePanel: 'chat',
    theme: 'light',
  },
  agent: {
    running: false,
    currentRound: 0,
    maxRounds: 5,
    mode: 'idle', // idle | thinking | tool-call | collab
    lastUsedModel: null,
    lastCategory: null,
  },
  connection: {
    status: 'unknown', // online | offline | unknown
    lastCheck: null,
  },
  collab: {
    discussion: [],
    running: false,
  }
}
```

### 6.2 状态更新模式

```javascript
// 直接更新
state.set('ui.theme', 'dark');

// 批量更新
state.batch({
  'agent.running': true,
  'agent.mode': 'thinking',
  'ui.generating': true,
});

// 函数式更新
state.update('chat.chats', chats => {
  const chat = chats.find(c => c.id === currentId);
  chat.messages.push(newMsg);
  return [...chats];
});
```

### 6.3 UI 响应式绑定

```javascript
events.on('state:ui.theme', (theme) => {
  document.documentElement.setAttribute('data-theme', theme);
});

events.on('state:agent.running', (running) => {
  sendBtn.disabled = running;
  stopBtn.style.display = running ? 'flex' : 'none';
});
```

### 6.4 持久化策略

| 状态字段 | 持久化时机 | 存储位置 |
|----------|-----------|----------|
| chat.* | 每次变更（防抖 500ms） | 文件 + localStorage |
| ui.theme | 即时 | localStorage |
| ui.windowBounds | 窗口 resize/move | 文件 |
| agent.* | 不持久化 | 内存 |
| collab.* | 不持久化 | 内存 |

---

## 7. 迁移计划

### Phase 1: 基础设施（1-2 天）

**目标**：搭建新架构骨架，不破坏现有功能。

1. **创建目录结构** — 按新结构创建所有目录和空文件
2. **实现核心基础设施**
   - `src/core/event-bus.js` — 事件总线
   - `src/core/config.js` — 配置管理器
   - `src/core/state.js` — 状态管理
   - `src/core/errors.js` — 错误类型
3. **配置文件** — `config/default.json`、`config/schema.json`、`config/providers.json`

**验证**：所有基础设施模块可独立测试。

### Phase 2: LLM 层抽取（1 天）

**目标**：将分散在 3 个文件中的 LLM 调用统一。

1. **实现 `src/llm/client.js`** — 从 `agentLoop.js` 和 `collab.js` 提取 HTTP 调用逻辑
2. **实现 `src/llm/stream-parser.js`** — 从 `message.js` 抽取 SSE 解析
3. **实现 `src/llm/router.js`** — 从 `modelRouter.js` 迁移，路由规则改为配置驱动
4. **实现 `src/llm/providers.js`** — Provider 定义改为从配置加载

**验证**：通过新 LLM 层能正常调用 API。

### Phase 3: Agent 层重构（1 天）

**目标**：将 Agent 逻辑从 UI 中分离。

1. **实现 `src/agent/loop.js`** — 从 `agentLoop.js` 提取主循环，依赖注入
2. **实现 `src/agent/prompt.js`** — 统一管理散落各处的系统提示词
3. **实现 `src/agent/collab.js`** — 从 `collab.js` 提取协作逻辑，移除 UI 代码

**验证**：Agent 循环和协作流程可独立运行。

### Phase 4: 工具系统重构（0.5 天）

**目标**：工具系统插件化。

1. **重构 `src/tools/registry.js`** — 增加参数校验
2. **迁移内置工具** — `builtin/file.js`、`shell.js`、`search.js`、`memory.js`
3. **迁移 Agent 工具** — `agents/cli-agent.js`、`sub-agent.js`

**验证**：所有工具通过新注册中心正常工作。

### Phase 5: Service 层 + UI 层（1-2 天）

**目标**：业务逻辑与 UI 分离。

1. **实现 `src/services/chat-service.js`** — 从 `chat.js` 和 `message.js` 提取业务逻辑
2. **重构 UI 组件** — `components/message.js`、`input.js`、`sidebar.js`、`toast.js`
3. **重构 UI 视图** — `views/chat.js`、`settings.js`、`collab.js`
4. **主题系统** — CSS 变量化 + 主题管理器

**验证**：UI 通过事件驱动正常更新。

### Phase 6: 插件系统 + 集成测试（1 天）

**目标**：完成插件系统，全面集成测试。

1. **实现插件系统** — `plugins/loader.js`、`api.js`、`sandbox.js`
2. **集成测试** — 完整对话流程、工具调用、多 Agent 协作、配置热更新、插件加载
3. **清理旧代码** — 删除已迁移的旧文件，更新 `index.html`

### 迁移顺序图

```
Phase 1 (基础设施)
  ├── event-bus.js
  ├── config.js
  ├── state.js
  └── errors.js
       ↓
Phase 2 (LLM 层)          Phase 4 (工具系统)
  ├── client.js              ├── registry.js
  ├── stream-parser.js       ├── builtin/*.js
  ├── router.js              └── agents/*.js
  └── providers.js
       ↓                        ↓
Phase 3 (Agent 层)         Phase 5 (Service + UI)
  ├── loop.js                  ├── chat-service.js
  ├── prompt.js                ├── components/*.js
  └── collab.js                └── views/*.js
       ↓                        ↓
            Phase 6 (插件系统 + 集成)
              ├── plugins/*.js
              └── 清理旧代码
```

---

## 8. 关键决策和理由

### 8.1 使用全局 EventBus 而非 import 依赖

**决策**：模块间通信使用 EventBus，而非直接 import。

**理由**：
- 当前代码基于 `window.Xiaoru` 全局命名空间，直接 import 改造成本高
- EventBus 天然解耦，模块可独立测试
- 为插件系统提供统一的扩展点
- 渐进式迁移友好：旧模块可以逐步接入 EventBus

**权衡**：事件驱动增加了调试难度（通过事件历史记录缓解）。

### 8.2 配置外置而非硬编码

**决策**：Provider 列表、路由规则、提示词模板全部移至配置文件。

**理由**：
- 用户需要自定义 Provider（添加新的 AI 服务）
- 路由规则需要根据使用场景调整
- 提示词需要个性化定制
- 配置文件可版本控制、可分享

### 8.3 保留 window.Xiaoru 过渡方案

**决策**：重构初期保留 `window.Xiaoru` 命名空间作为兼容层，逐步迁移。

**理由**：
- 当前所有模块都通过 `window.Xiaoru` 互相访问
- 一次性改造所有模块风险高
- 兼容层允许新旧模块共存

**迁移路径**：
```javascript
// 兼容层（临时）
window.Xiaoru = window.Xiaoru || {};
window.Xiaoru.Tools = toolRegistry; // 指向新实例
window.Xiaoru.Storage = storage;     // 指向新实例
// ...逐步删除
```

### 8.4 流式渲染与业务逻辑分离

**决策**：SSE 解析在 LLM 层，渲染在 UI 层，通过事件连接。

**理由**：
- 当前 `message.js` 混合了 SSE 解析、DOM 操作、业务逻辑
- 分离后可独立测试 SSE 解析逻辑
- 流式渲染可替换为其他 UI 框架

### 8.5 不引入构建工具

**决策**：保持纯 JavaScript + script 标签加载，不引入 Webpack/Vite。

**理由**：
- Electron 应用不需要打包优化
- 降低复杂度，便于调试
- 当前项目规模不需要构建工具
- 保持开发体验简单

**替代方案**：如果未来项目增长到 50+ 文件，可考虑引入 Vite。

### 8.6 工具系统支持热插拔

**决策**：工具通过注册中心管理，支持运行时注册/注销。

**理由**：
- 插件系统需要动态注册工具
- 子 Agent 可能需要临时工具
- 测试时可 mock 工具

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
    │ ChatService│   │  UI Views │   │  Plugins  │
    └─────┬─────┘   └─────┬─────┘   └─────┬─────┘
          │               │               │
    ┌─────▼─────┐   ┌─────▼─────┐   ┌─────▼─────┐
    │ AgentLoop │   │Components │   │ PluginAPI │
    └─────┬─────┘   └───────────┘   └─────┬─────┘
          │                               │
    ┌─────▼─────┐                   ┌─────▼─────┐
    │ModelRouter│                   │ToolRegistry│
    └─────┬─────┘                   └───────────┘
          │
    ┌─────▼─────┐
    │ LLMClient │
    └─────┬─────┘
          │
    ┌─────▼──────────────────────────────┐
    │         EventBus + Config           │
    │         StateManager + Storage      │
    └────────────────────────────────────┘
```

## 附录 B: 事件清单

| 事件名 | 触发时机 | 数据 |
|--------|---------|------|
| `message:send` | 用户发送消息 | `{ chatId, content }` |
| `message:received` | 收到 AI 回复 | `{ chatId, content }` |
| `message:stream` | 流式内容到达 | `{ content }` |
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
| `theme:change` | 主题变更 | `{ theme }` |
| `provider:change` | Provider 变更 | `{ providerId }` |
| `state:*` | 状态变更 | `{ path, value }` |
| `tool:registered` | 工具注册 | `{ name }` |
| `tool:unregistered` | 工具注销 | `{ name }` |