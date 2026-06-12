# EasyClaw 风格对话列表 UI 设计

## 1. HTML 结构

```html
<div class="sidebar">
  <!-- 顶部操作区 -->
  <div class="sidebar-header">
    <button class="btn-new-chat" title="新建对话">
      <svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor">
        <path d="M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z"/>
      </svg>
      <span>新对话</span>
    </button>
    <div class="search-box">
      <svg class="search-icon" viewBox="0 0 24 24" width="16" height="16" fill="currentColor">
        <path d="M15.5 14h-.79l-.28-.27A6.471 6.471 0 0 0 16 9.5 6.5 6.5 0 1 0 9.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 11.99 14 9.5 14z"/>
      </svg>
      <input type="text" class="search-input" placeholder="搜索对话..." />
    </div>
  </div>

  <!-- 对话列表 -->
  <div class="conversation-list">
    <!-- 置顶对话分组 -->
    <div class="conversation-group pinned-group">
      <div class="group-label">
        <svg viewBox="0 0 24 24" width="12" height="12" fill="currentColor">
          <path d="M16 12V4h1V2H7v2h1v8l-2 2v2h5.2v6h1.6v-6H18v-2l-2-2z"/>
        </svg>
        置顶
      </div>
      <!-- 置顶对话项 -->
    </div>

    <!-- 普通对话分组 -->
    <div class="conversation-group normal-group">
      <div class="group-label">全部对话</div>
      <!-- 对话项列表 -->
    </div>
  </div>

  <!-- 单个对话项模板 -->
  <template id="conversation-item-tpl">
    <div class="conversation-item" data-id="">
      <div class="item-avatar">
        <div class="avatar-circle"></div>
      </div>
      <div class="item-content">
        <div class="item-header">
          <span class="item-title"></span>
          <span class="item-time"></span>
        </div>
        <div class="item-preview">
          <span class="preview-text"></span>
          <span class="unread-badge" hidden></span>
        </div>
      </div>
      <!-- 右键菜单 / 长按菜单 -->
      <div class="item-context-menu" hidden>
        <button class="menu-action" data-action="pin">📌 置顶</button>
        <button class="menu-action" data-action="rename">✏️ 重命名</button>
        <button class="menu-action" data-action="archive">📦 归档</button>
        <button class="menu-action danger" data-action="delete">🗑️ 删除</button>
      </div>
    </div>
  </template>
</div>
```

## 2. CSS 样式

```css
/* ===== 变量 ===== */
:root {
  --sidebar-width: 320px;
  --sidebar-bg: #1a1a2e;
  --sidebar-header-bg: #16213e;
  --item-hover-bg: rgba(255, 255, 255, 0.06);
  --item-active-bg: rgba(99, 102, 241, 0.2);
  --item-active-border: #6366f1;
  --text-primary: #e2e8f0;
  --text-secondary: #94a3b8;
  --text-muted: #64748b;
  --badge-bg: #ef4444;
  --search-bg: rgba(255, 255, 255, 0.08);
  --search-border: rgba(255, 255, 255, 0.1);
  --divider: rgba(255, 255, 255, 0.06);
  --danger: #ef4444;
  --radius-sm: 6px;
  --radius-md: 10px;
  --radius-lg: 12px;
  --transition: 150ms ease;
}

/* ===== 侧边栏容器 ===== */
.sidebar {
  width: var(--sidebar-width);
  height: 100vh;
  background: var(--sidebar-bg);
  display: flex;
  flex-direction: column;
  border-right: 1px solid var(--divider);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  font-size: 14px;
  color: var(--text-primary);
  user-select: none;
  overflow: hidden;
}

/* ===== 顶部区域 ===== */
.sidebar-header {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  background: var(--sidebar-header-bg);
  border-bottom: 1px solid var(--divider);
}

.btn-new-chat {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 10px 16px;
  background: linear-gradient(135deg, #6366f1, #8b5cf6);
  color: #fff;
  border: none;
  border-radius: var(--radius-md);
  cursor: pointer;
  font-size: 14px;
  font-weight: 600;
  transition: opacity var(--transition), transform var(--transition);
}

.btn-new-chat:hover {
  opacity: 0.9;
  transform: translateY(-1px);
}

.btn-new-chat:active {
  transform: translateY(0);
}

/* ===== 搜索框 ===== */
.search-box {
  position: relative;
  display: flex;
  align-items: center;
}

.search-icon {
  position: absolute;
  left: 12px;
  color: var(--text-muted);
  pointer-events: none;
}

.search-input {
  width: 100%;
  padding: 9px 12px 9px 36px;
  background: var(--search-bg);
  border: 1px solid var(--search-border);
  border-radius: var(--radius-md);
  color: var(--text-primary);
  font-size: 13px;
  outline: none;
  transition: border-color var(--transition), background var(--transition);
}

.search-input::placeholder {
  color: var(--text-muted);
}

.search-input:focus {
  border-color: #6366f1;
  background: rgba(255, 255, 255, 0.1);
}

/* ===== 对话列表 ===== */
.conversation-list {
  flex: 1;
  overflow-y: auto;
  overflow-x: hidden;
  padding: 8px;
}

.conversation-list::-webkit-scrollbar {
  width: 4px;
}

.conversation-list::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, 0.15);
  border-radius: 2px;
}

/* ===== 分组标签 ===== */
.group-label {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px 4px;
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  color: var(--text-muted);
}

/* ===== 对话项 ===== */
.conversation-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px;
  border-radius: var(--radius-md);
  cursor: pointer;
  transition: background var(--transition);
  position: relative;
}

.conversation-item:hover {
  background: var(--item-hover-bg);
}

.conversation-item.active {
  background: var(--item-active-bg);
  border-left: 3px solid var(--item-active-border);
  padding-left: 9px; /* 补偿 border 宽度 */
}

/* ===== 头像 ===== */
.item-avatar {
  flex-shrink: 0;
}

.avatar-circle {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background: linear-gradient(135deg, #334155, #475569);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 16px;
  font-weight: 700;
  color: var(--text-secondary);
}

/* ===== 内容区 ===== */
.item-content {
  flex: 1;
  min-width: 0; /* 允许子元素截断 */
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.item-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.item-title {
  font-weight: 600;
  font-size: 14px;
  color: var(--text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
}

.item-time {
  flex-shrink: 0;
  font-size: 11px;
  color: var(--text-muted);
}

.item-preview {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.preview-text {
  font-size: 13px;
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
}

/* ===== 未读徽标 ===== */
.unread-badge {
  flex-shrink: 0;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  background: var(--badge-bg);
  color: #fff;
  font-size: 11px;
  font-weight: 700;
  border-radius: 9px;
  display: flex;
  align-items: center;
  justify-content: center;
  line-height: 1;
}

/* 置顶图标 */
.conversation-item.pinned .item-title::before {
  content: "📌";
  margin-right: 4px;
  font-size: 12px;
}

/* ===== 右键菜单 ===== */
.item-context-menu {
  position: absolute;
  right: 8px;
  top: 100%;
  z-index: 100;
  background: #1e293b;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: var(--radius-md);
  padding: 4px;
  min-width: 160px;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
}

.menu-action {
  display: block;
  width: 100%;
  padding: 8px 12px;
  background: none;
  border: none;
  color: var(--text-primary);
  font-size: 13px;
  text-align: left;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: background var(--transition);
}

.menu-action:hover {
  background: rgba(255, 255, 255, 0.08);
}

.menu-action.danger {
  color: var(--danger);
}

.menu-action.danger:hover {
  background: rgba(239, 68, 68, 0.15);
}

/* ===== 移动端适配 ===== */
@media (max-width: 768px) {
  .sidebar {
    width: 100%;
    position: fixed;
    z-index: 50;
    transform: translateX(-100%);
    transition: transform 250ms ease;
  }

  .sidebar.open {
    transform: translateX(0);
  }

  /* 移动端滑动删除 */
  .conversation-item {
    transition: transform 200ms ease, opacity 200ms ease;
  }

  .conversation-item.swiping {
    transition: none;
  }

  .conversation-item.deleting {
    transform: translateX(-100%);
    opacity: 0;
    height: 0;
    padding: 0 12px;
    overflow: hidden;
  }
}
```

## 3. JavaScript 交互逻辑

```javascript
class ConversationSidebar {
  constructor(container) {
    this.container = container;
    this.conversations = [];
    this.activeId = null;
    this.searchQuery = '';

    this.listEl = container.querySelector('.conversation-list');
    this.searchInput = container.querySelector('.search-input');
    this.newChatBtn = container.querySelector('.btn-new-chat');

    this.init();
  }

  init() {
    // 搜索
    this.searchInput.addEventListener('input', (e) => {
      this.searchQuery = e.target.value.trim().toLowerCase();
      this.render();
    });

    // 新建对话
    this.newChatBtn.addEventListener('click', () => {
      this.createConversation();
    });

    // 右键菜单 & 点击外部关闭
    document.addEventListener('click', () => this.closeAllMenus());
    document.addEventListener('contextmenu', () => this.closeAllMenus());

    // 移动端滑动删除
    this.initSwipeDelete();

    this.render();
  }

  // ========== 数据操作 ==========

  createConversation() {
    const conv = {
      id: crypto.randomUUID(),
      title: '新对话',
      preview: '',
      time: new Date(),
      unread: 0,
      pinned: false,
    };
    this.conversations.unshift(conv);
    this.setActive(conv.id);
    this.render();
    // 触发外部事件
    this.container.dispatchEvent(new CustomEvent('new-chat', { detail: conv }));
  }

  deleteConversation(id) {
    this.conversations = this.conversations.filter(c => c.id !== id);
    if (this.activeId === id) {
      this.activeId = this.conversations[0]?.id || null;
    }
    this.render();
    this.container.dispatchEvent(new CustomEvent('delete-chat', { detail: { id } }));
  }

  togglePin(id) {
    const conv = this.conversations.find(c => c.id === id);
    if (conv) {
      conv.pinned = !conv.pinned;
      this.sortConversations();
      this.render();
    }
  }

  renameConversation(id, newTitle) {
    const conv = this.conversations.find(c => c.id === id);
    if (conv) {
      conv.title = newTitle;
      this.render();
    }
  }

  markRead(id) {
    const conv = this.conversations.find(c => c.id === id);
    if (conv) {
      conv.unread = 0;
      this.render();
    }
  }

  setActive(id) {
    this.activeId = id;
    this.markRead(id);
    this.render();
    this.container.dispatchEvent(new CustomEvent('select-chat', { detail: { id } }));
  }

  // ========== 排序 & 过滤 ==========

  sortConversations() {
    this.conversations.sort((a, b) => {
      if (a.pinned !== b.pinned) return a.pinned ? -1 : 1;
      return b.time - a.time;
    });
  }

  getFiltered() {
    if (!this.searchQuery) return this.conversations;
    return this.conversations.filter(c =>
      c.title.toLowerCase().includes(this.searchQuery) ||
      c.preview.toLowerCase().includes(this.searchQuery)
    );
  }

  // ========== 渲染 ==========

  render() {
    const filtered = this.getFiltered();
    const pinned = filtered.filter(c => c.pinned);
    const normal = filtered.filter(c => !c.pinned);

    let html = '';

    if (pinned.length) {
      html += `<div class="conversation-group pinned-group">
        <div class="group-label">
          <svg viewBox="0 0 24 24" width="12" height="12" fill="currentColor">
            <path d="M16 12V4h1V2H7v2h1v8l-2 2v2h5.2v6h1.6v-6H18v-2l-2-2z"/>
          </svg>
          置顶
        </div>
        ${pinned.map(c => this.renderItem(c)).join('')}
      </div>`;
    }

    if (normal.length) {
      html += `<div class="conversation-group normal-group">
        <div class="group-label">${pinned.length ? '全部对话' : ''}</div>
        ${normal.map(c => this.renderItem(c)).join('')}
      </div>`;
    }

    if (!filtered.length) {
      html = `<div style="text-align:center;padding:40px 16px;color:var(--text-muted)">
        ${this.searchQuery ? '没有找到匹配的对话' : '还没有对话，点击上方按钮开始'}
      </div>`;
    }

    this.listEl.innerHTML = html;
    this.bindItemEvents();
  }

  renderItem(conv) {
    const isActive = conv.id === this.activeId;
    const timeStr = this.formatTime(conv.time);
    const pinClass = conv.pinned ? ' pinned' : '';

    return `
      <div class="conversation-item${isActive ? ' active' : ''}${pinClass}"
           data-id="${conv.id}">
        <div class="item-avatar">
          <div class="avatar-circle">${this.getInitial(conv.title)}</div>
        </div>
        <div class="item-content">
          <div class="item-header">
            <span class="item-title">${this.escapeHtml(conv.title)}</span>
            <span class="item-time">${timeStr}</span>
          </div>
          <div class="item-preview">
            <span class="preview-text">${this.escapeHtml(conv.preview)}</span>
            ${conv.unread > 0
              ? `<span class="unread-badge">${conv.unread > 99 ? '99+' : conv.unread}</span>`
              : ''}
          </div>
        </div>
        <div class="item-context-menu" hidden>
          <button class="menu-action" data-action="pin">
            ${conv.pinned ? '📌 取消置顶' : '📌 置顶'}
          </button>
          <button class="menu-action" data-action="rename">✏️ 重命名</button>
          <button class="menu-action danger" data-action="delete">🗑️ 删除</button>
        </div>
      </div>`;
  }

  // ========== 事件绑定 ==========

  bindItemEvents() {
    this.listEl.querySelectorAll('.conversation-item').forEach(el => {
      const id = el.dataset.id;

      // 左键选择
      el.addEventListener('click', (e) => {
        if (e.target.closest('.item-context-menu')) return;
        this.setActive(id);
      });

      // 右键菜单
      el.addEventListener('contextmenu', (e) => {
        e.preventDefault();
        e.stopPropagation();
        this.closeAllMenus();
        const menu = el.querySelector('.item-context-menu');
        menu.hidden = false;
      });

      // 菜单动作
      el.querySelectorAll('.menu-action').forEach(btn => {
        btn.addEventListener('click', (e) => {
          e.stopPropagation();
          const action = btn.dataset.action;
          this.handleMenuAction(id, action);
        });
      });
    });
  }

  handleMenuAction(id, action) {
    this.closeAllMenus();
    switch (action) {
      case 'pin':
        this.togglePin(id);
        break;
      case 'rename': {
        const conv = this.conversations.find(c => c.id === id);
        const name = prompt('输入新名称', conv?.title);
        if (name?.trim()) this.renameConversation(id, name.trim());
        break;
      }
      case 'delete':
        if (confirm('确定删除此对话？')) this.deleteConversation(id);
        break;
    }
  }

  closeAllMenus() {
    this.listEl.querySelectorAll('.item-context-menu').forEach(m => m.hidden = true);
  }

  // ========== 移动端滑动删除 ==========

  initSwipeDelete() {
    let startX = 0, currentEl = null, swiping = false;

    this.listEl.addEventListener('touchstart', (e) => {
      const item = e.target.closest('.conversation-item');
      if (!item) return;
      startX = e.touches[0].clientX;
      currentEl = item;
      swiping = false;
    }, { passive: true });

    this.listEl.addEventListener('touchmove', (e) => {
      if (!currentEl) return;
      const dx = e.touches[0].clientX - startX;
      if (dx < -10) {
        swiping = true;
        currentEl.classList.add('swiping');
        currentEl.style.transform = `translateX(${Math.max(dx, -120)}px)`;
      }
    }, { passive: true });

    this.listEl.addEventListener('touchend', () => {
      if (!currentEl) return;
      const match = currentEl.style.transform.match(/-?\d+/);
      const dx = match ? parseInt(match[0]) : 0;

      if (dx < -80) {
        // 触发删除
        const id = currentEl.dataset.id;
        currentEl.classList.add('deleting');
        setTimeout(() => this.deleteConversation(id), 200);
      } else {
        currentEl.style.transform = '';
      }
      currentEl.classList.remove('swiping');
      currentEl = null;
    });
  }

  // ========== 工具方法 ==========

  formatTime(date) {
    if (!date) return '';
    const now = new Date();
    const d = new Date(date);
    const diff = now - d;

    if (diff < 60000) return '刚刚';
    if (diff < 3600000) return `${Math.floor(diff / 60000)}分钟前`;
    if (d.toDateString() === now.toDateString()) {
      return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
    }
    const yesterday = new Date(now);
    yesterday.setDate(yesterday.getDate() - 1);
    if (d.toDateString() === yesterday.toDateString()) return '昨天';

    return d.toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric' });
  }

  getInitial(title) {
    if (!title) return '?';
    // 取首个汉字或首字母
    const match = title.match(/[\u4e00-\u9fff]/);
    return match ? match[0] : title[0].toUpperCase();
  }

  escapeHtml(str) {
    const el = document.createElement('span');
    el.textContent = str || '';
    return el.innerHTML;
  }
}

// ========== 初始化 ==========
document.addEventListener('DOMContentLoaded', () => {
  const sidebar = document.querySelector('.sidebar');
  const app = new ConversationSidebar(sidebar);

  // 外部 API 示例
  window.chatSidebar = app;

  // 示例：更新对话消息
  // app.conversations[0].preview = '你好，有什么可以帮助你的？';
  // app.conversations[0].time = new Date();
  // app.render();
});
```

## 4. 使用说明

### 初始化
```html
<div class="sidebar">
  <!-- 上面的 HTML 结构 -->
</div>
<script src="sidebar.js"></script>
```

### 外部 API

| 方法 | 说明 |
|------|------|
| `createConversation()` | 新建对话 |
| `deleteConversation(id)` | 删除对话 |
| `togglePin(id)` | 切换置顶 |
| `renameConversation(id, title)` | 重命名 |
| `setActive(id)` | 设为当前对话 |
| `markRead(id)` | 标记已读 |

### 事件

| 事件 | 说明 |
|------|------|
| `new-chat` | 新建对话时触发 |
| `delete-chat` | 删除对话时触发 |
| `select-chat` | 选择对话时触发 |

### 自定义样式

覆盖 CSS 变量即可调整主题：
```css
.sidebar {
  --sidebar-width: 280px;     /* 侧边栏宽度 */
  --sidebar-bg: #0f172a;      /* 背景色 */
  --item-active-border: #22d3ee; /* 高亮色 */
}
```

## 5. 设计要点

1. **深色主题** — 与 EasyClaw 一致的暗色系，减少视觉疲劳
2. **信息层级** — 标题 > 预览 > 时间，层次清晰
3. **交互反馈** — hover、active、选中态均有明确视觉区分
4. **搜索实时过滤** — 输入即搜索，匹配标题和预览
5. **置顶分组** — 置顶对话独立展示，优先级一目了然
6. **移动端适配** — 响应式宽度 + 滑动删除手势
7. **无依赖** — 纯原生 HTML/CSS/JS，零第三方依赖
