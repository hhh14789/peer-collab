#!/usr/bin/env python3
"""
同伴协作框架 - 协调脚本 v3 (状态机引擎)
管理 Claude Code 和 Codex+MiMo 的协作会话
新增: CollabStateMachine 确定性决策层
"""

import json
import os
import sys
import shutil
import logging
import argparse
from datetime import datetime
from pathlib import Path

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger('orchestrator')

SHARED = Path(__file__).parent.parent / "shared"
WORKSPACE = SHARED / "workspace"
OUTPUT = SHARED / "output"
BACKUP = WORKSPACE / "backup"
KNOWLEDGE = SHARED / "knowledge"
MAX_ROUNDS = 5
TEMPLATES = Path(__file__).parent.parent / "templates"


# ─────────────────────────────────────────────
# 状态机引擎 — 确定性决策层
# ─────────────────────────────────────────────

class CollabStateMachine:
    """协作状态机 — 确定性决策层

    状态转移: idle → analyzing → designing → coding → reviewing → done
    """

    def __init__(self):
        self.state = "idle"  # idle → analyzing → designing → coding → reviewing → done
        self.round = 0
        self.max_rounds = MAX_ROUNDS
        self.consecutive_agreements = 0

    def decide_mode(self, task_analysis: dict) -> str:
        """确定性模式选择"""
        complexity = task_analysis.get("complexity", "medium")
        needs_design = task_analysis.get("needs_design", False)
        estimated_lines = task_analysis.get("estimated_lines", 100)

        if complexity == "simple" or estimated_lines < 50:
            self.state = "done"  # 直接执行，不需要协作
            return "direct"
        elif needs_design:
            self.state = "analyzing"  # 进入分析阶段
            return "expert-relay"
        elif estimated_lines > 300:
            self.state = "analyzing"
            return "turn-based"
        else:
            self.state = "analyzing"
            return "turn-based"

    def should_continue(self, review_result: dict) -> tuple:
        """确定性终止判断

        Returns:
            (continue: bool, reason: str)
        """
        p0_count = review_result.get("p0_count", 0)
        p1_count = review_result.get("p1_count", 0)
        modified_lines = review_result.get("modified_lines", 0)

        if p0_count > 0:
            self.state = "coding"
            return True, "有 P0 问题未修复"
        if self.round >= self.max_rounds:
            self.state = "done"
            return False, "达到最大轮次"
        if p0_count == 0 and p1_count == 0:
            self.consecutive_agreements += 1
            if self.consecutive_agreements >= 2:
                self.state = "done"
                return False, "连续 2 轮无问题"
            self.state = "coding"
            return True, "本轮通过，等待下一轮确认"
        # P1 问题优先于修改量检查
        if p1_count > 0:
            self.consecutive_agreements = 0
            self.state = "coding"
            return True, "还有 P1 问题"
        if modified_lines < 5:
            self.state = "done"
            return False, "修改量过小"

        self.consecutive_agreements = 0
        self.state = "coding"
        return True, "还有问题待处理"

    def to_dict(self) -> dict:
        """序列化状态"""
        return {
            "state": self.state,
            "round": self.round,
            "max_rounds": self.max_rounds,
            "consecutive_agreements": self.consecutive_agreements,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "CollabStateMachine":
        """从字典恢复状态"""
        sm = cls()
        sm.state = data.get("state", "idle")
        sm.round = data.get("round", 0)
        sm.max_rounds = data.get("max_rounds", MAX_ROUNDS)
        sm.consecutive_agreements = data.get("consecutive_agreements", 0)
        return sm


def analyze_task(task_description):
    """任务分析 — 混合策略

    根据任务描述中的关键词判断复杂度和推荐模式。
    """
    indicators = {
        "simple": ["typo", "错别字", "rename", "重命名", "comment", "注释", "readme", "版本号"],
        "complex": ["分布式", "微服务", "microservice", "security", "安全", "多模块", "系统架构", "数据库设计", "重构整个"],
        "needs_design": ["架构", "重构", "refactor", "新模块", "数据库", "API", "authentication", "authorization", "认证", "授权", "登录", "权限", "缓存", "队列", "微服务"],
    }

    task_lower = task_description.lower()

    if any(kw in task_lower for kw in indicators["simple"]):
        return {"complexity": "simple", "mode": "direct", "estimated_lines": 20}

    if any(kw in task_lower for kw in indicators["complex"]):
        return {"complexity": "complex", "mode": "turn-based", "estimated_lines": 500, "needs_design": True}

    return {
        "complexity": "medium",
        "needs_design": any(kw in task_lower for kw in indicators["needs_design"]),
        "mode": "turn-based",
        "estimated_lines": 100,
    }


def generate_context(round_num):
    """为下一轮生成精炼上下文

    从上一轮的 Codex 和 Claude 输出中提取关键信息，
    避免下一轮上下文爆炸。
    """
    context_parts = []

    codex_output = OUTPUT / f"codex-r{round_num}.md"
    if codex_output.exists():
        content = codex_output.read_text(encoding="utf-8")
        context_parts.append(f"## R{round_num} Codex 实现摘要\n")
        lines = content.split("\n")
        key_lines = [
            l for l in lines
            if any(kw in l.lower() for kw in ["修改", "文件", "测试", "pass", "fail", "error"])
        ]
        context_parts.append("\n".join(key_lines[:20]))

    claude_output = OUTPUT / f"claude-r{round_num}.md"
    if claude_output.exists():
        content = claude_output.read_text(encoding="utf-8")
        context_parts.append(f"\n## R{round_num} Claude 审查摘要\n")
        lines = content.split("\n")
        key_lines = [
            l for l in lines
            if any(kw in l.lower() for kw in ["p0", "p1", "问题", "修复", "建议"])
        ]
        context_parts.append("\n".join(key_lines[:20]))

    result = "\n".join(context_parts)
    if not result.strip():
        logger.warning(f"⚠️ R{round_num} 无可用输出文件，无法生成上下文")
    return result


def save_state(state: dict):
    """保存协作状态到 state.json"""
    filepath = SHARED / "state.json"
    filepath.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("💾 协作状态已保存")


def load_state() -> dict | None:
    """从 state.json 加载协作状态"""
    filepath = SHARED / "state.json"
    if filepath.exists():
        return json.loads(filepath.read_text(encoding="utf-8"))
    return None


# ─────────────────────────────────────────────
# CLI 命令实现
# ─────────────────────────────────────────────

def load_decision() -> dict:
    """从 decision.json 加载决策"""
    filepath = SHARED / "decision.json"
    if filepath.exists():
        return json.loads(filepath.read_text(encoding="utf-8"))
    return {}


def validate_review(review: dict) -> dict:
    """验证 review JSON schema，返回标准化的 review"""
    required_fields = {
        "p0_count": 0,
        "p1_count": 0,
        "p2_count": 0,
        "can_merge": True,
        "issues": []
    }
    for field, default in required_fields.items():
        if field not in review:
            review[field] = default
    return review


def format_review_for_context(review: dict) -> str:
    """格式化审查结果为上下文文本"""
    # 兼容两种 schema：
    # 1. 旧版: {"p0": [...], "p1": [...]}
    # 2. 模板版: {"p0_count": N, "issues": [...]}
    p0_items = review.get("p0", [])
    p1_items = review.get("p1", [])
    
    # 如果旧版字段为空，尝试从 issues 列表解析
    if not p0_items and not p1_items:
        issues = review.get("issues", [])
        p0_count = review.get("p0_count", 0)
        if issues:
            p0_items = issues[:p0_count]
            p1_items = issues[p0_count:]
    
    parts = []
    if p0_items:
        parts.append("### P0 问题\n" + "\n".join(f"- {item}" for item in p0_items))
    if p1_items:
        parts.append("### P1 问题\n" + "\n".join(f"- {item}" for item in p1_items))
    return "\n\n".join(parts)


def generate_codex_task(decision: dict, round_num: int, review: dict = None) -> str:
    """生成 Codex 任务描述（从模板文件读取）"""
    template = (TEMPLATES / "codex-implement-task.md").read_text(encoding="utf-8")
    context = ""
    if review:
        context = format_review_for_context(review)
    return template.format(
        task_description=decision.get("task", ""),
        context_from_previous_round=context,
        round_number=round_num,
    )


def generate_design_task(decision: dict) -> str:
    """生成设计阶段任务描述（从模板文件读取）"""
    template = (TEMPLATES / "claude-design-task.md").read_text(encoding="utf-8")
    return template.format(task_description=decision.get("task", ""))


def generate_codex_fix_task(review: dict, round_num: int) -> str:
    """生成修复任务描述（expert-relay 模式，从模板文件读取）"""
    template = (TEMPLATES / "codex-implement-task.md").read_text(encoding="utf-8")
    context = format_review_for_context(review)
    return template.format(
        task_description="修复审查问题",
        context_from_previous_round=context,
        round_number=round_num,
    )


def generate_review_task(decision: dict, round_num: int) -> str:
    """P1-2: 生成 Claude 审查任务描述（从 claude-review-task.md 模板读取）"""
    template = (TEMPLATES / "claude-review-task.md").read_text(encoding="utf-8")
    return template.replace("{round_number}", str(round_num))


def cmd_analyze(task_description):
    """CLI: 分析任务复杂度并输出推荐模式（对齐 AGENTS.md schema）"""
    analysis = analyze_task(task_description)
    sm = CollabStateMachine()
    mode = sm.decide_mode(analysis)

    # 对齐 AGENTS.md schema
    decision = {
        "complexity": analysis["complexity"],
        "mode": mode,
        "reason": f"关键词匹配: {analysis['complexity']}",
        "max_rounds": 5 if analysis["complexity"] == "complex" else (3 if analysis["complexity"] == "medium" else 0),
        "task": task_description,
        "subtasks": [],
        "quality_gates": ["tests_pass", "lint_clean", "no_p0_remaining"],
    }

    # 自动写 decision.json
    decision_file = SHARED / "decision.json"
    decision_file.parent.mkdir(parents=True, exist_ok=True)
    decision_file.write_text(json.dumps(decision, ensure_ascii=False, indent=2), encoding="utf-8")

    # P0-4: 自动生成 CONTEXT.md
    SHARED.mkdir(parents=True, exist_ok=True)
    context_content = f"""# 任务上下文

## 任务描述
{task_description}

## 决策
- 复杂度: {decision['complexity']}
- 模式: {decision['mode']}
- 最大轮次: {decision['max_rounds']}
- 原因: {decision['reason']}
"""
    (SHARED / "CONTEXT.md").write_text(context_content, encoding="utf-8")
    logger.info(f"📄 CONTEXT.md 已生成")

    # 保存初始状态到 state.json
    sm.state = "analyzing"
    save_state(sm.to_dict())
    logger.info(f"💾 初始状态已保存")

    print(json.dumps(decision, ensure_ascii=False, indent=2))
    logger.info(f"🔍 任务分析完成: complexity={analysis['complexity']}, mode={mode}")
    logger.info(f"💾 决策已保存到 {decision_file}")
    return decision


def cmd_next_action(round_num, review_file=None):
    """CLI: 根据当前状态决定下一步"""
    state = load_state() or {}
    decision = load_decision()

    # 如果没有 review_file，说明是首轮
    if not review_file:
        mode = decision.get("mode", "turn-based")
        # 初始化状态机并保存，确保后续轮次能正确读取
        sm = CollabStateMachine.from_dict(state)
        sm.round = round_num
        save_state(sm.to_dict())
        if mode == "direct":
            result = {"action": "direct", "reason": "simple task"}
        elif mode == "expert-relay":
            result = {
                "action": "spawn",
                "agent": "claude-code",
                "task": generate_design_task(decision),
                "label": "collab-claude-design",
            }
        else:
            # P1-1: turn-based 模式根据 phase 决定 spawn 谁
            phase = state.get("phase", "codex")
            if phase == "codex":
                result = {
                    "action": "spawn",
                    "agent": "codex-mimo",
                    "task": generate_codex_task(decision, round_num),
                    "label": f"collab-codex-r{round_num}",
                }
            else:
                # phase == "claude"，从 claude 审查开始（异常恢复场景）
                result = {
                    "action": "spawn",
                    "agent": "claude-code",
                    "task": generate_review_task(decision, round_num),
                    "label": f"collab-claude-r{round_num}",
                }
                state["phase"] = "codex"
                save_state(state)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return result

    # 有 review_file，解析审查结果（带容错）
    try:
        review_text = Path(review_file).read_text(encoding="utf-8-sig")  # 自动处理 BOM
        # 尝试提取 JSON 块（Claude 可能在 markdown 中嵌入 JSON）
        import re
        json_match = re.search(r'```json\s*\n(\{.*?\})\s*\n```', review_text, re.DOTALL)
        if json_match:
            review = json.loads(json_match.group(1))
        else:
            # 尝试直接解析
            review = json.loads(review_text)
    except (json.JSONDecodeError, Exception) as e:
        logger.warning(f"⚠️ review 文件解析失败: {e}，使用默认值")
        review = {"p0_count": 0, "p1_count": 0, "p2_count": 0, "can_merge": True, "issues": []}

    review = validate_review(review)

    # P0-2: 使用状态机 should_continue 决策
    sm = CollabStateMachine.from_dict(state)
    sm.round = round_num
    # 同步 decision 中的 max_rounds 到状态机
    sm.max_rounds = decision.get("max_rounds", sm.max_rounds)
    should_cont, reason = sm.should_continue(review)
    # 保存状态机更新后的状态（保留 phase 字段）
    new_state = sm.to_dict()
    new_state["phase"] = state.get("phase", "codex")
    save_state(new_state)
    if not should_cont:
        result = {"action": "done", "reason": reason}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return result

    # 继续下一轮
    mode = decision.get("mode", "turn-based")
    if mode == "expert-relay":
        result = {
            "action": "spawn",
            "agent": "codex-mimo",
            "task": generate_codex_fix_task(review, round_num),
            "label": f"collab-codex-r{round_num + 1}",
        }
    elif mode == "turn-based":
        # P1-1: turn-based 模式根据 phase 决定 spawn 谁
        phase = state.get("phase", "codex")
        if phase == "codex":
            # Codex 完成后，下一步是 Claude 审查
            result = {
                "action": "spawn",
                "agent": "claude-code",
                "task": generate_review_task(decision, round_num),
                "label": f"collab-claude-r{round_num}",
            }
            state["phase"] = "claude"
            save_state(state)
        else:
            # Claude 审查完成后，下一步是 Codex 修复
            result = {
                "action": "spawn",
                "agent": "codex-mimo",
                "task": generate_codex_task(decision, round_num, review),
                "label": f"collab-codex-r{round_num + 1}",
            }
            state["phase"] = "codex"
            save_state(state)
    else:
        result = {
            "action": "spawn",
            "agent": "codex-mimo",
            "task": generate_codex_task(decision, round_num, review),
            "label": f"collab-codex-r{round_num + 1}",
        }

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def normalize_agent_name(agent: str) -> str:
    """P0-1: 标准化 agent 名称，确保文件名与 generate_context 匹配"""
    if "codex" in agent.lower():
        return "codex"
    if "claude" in agent.lower():
        return "claude"
    return agent


def cmd_report_sub(agent, round_num, summary):
    """CLI: 记录子 agent 的执行结果"""
    state = load_state() or {}
    output_dir = SHARED / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    # P0-1: 标准化 agent 名称
    normalized = normalize_agent_name(agent)

    # 保存结果
    out_file = output_dir / f"{normalized}-r{round_num}.md"
    out_file.write_text(summary, encoding="utf-8")

    # 只更新报告相关字段，保留状态机字段（state/round/consecutive_agreements 等）
    state["last_agent"] = normalized
    state["last_round"] = round_num
    # P1-1: 报告完成后更新 phase，让 next-action 知道该 spawn 谁
    state["phase"] = "claude" if normalized == "codex" else "codex"
    save_state(state)

    result = {"status": "ok", "saved_to": f"shared/output/{normalized}-r{round_num}.md"}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    logger.info(f"📝 子 agent 结果已保存: {normalized}-r{round_num}.md (原始: {agent})")
    return result


def cmd_context(round_num):
    """CLI: 为下一轮生成精炼上下文"""
    ctx = generate_context(round_num)
    if ctx.strip():
        print(ctx)
    else:
        print(f"⚠️ 无 R{round_num} 输出可提取")
    return ctx


def cmd_state():
    """CLI: 查看当前协作状态"""
    state = load_state()
    if state:
        print(json.dumps(state, ensure_ascii=False, indent=2))
    else:
        print("📋 当前无持久化状态（未启动过协作或已重置）")
    return state


# ─────────────────────────────────────────────
# 原有功能
# ─────────────────────────────────────────────

def init_session():
    """初始化协作会话"""
    try:
        if OUTPUT.exists():
            for f in OUTPUT.glob("*.md"):
                f.unlink()
        else:
            OUTPUT.mkdir(parents=True)

        if WORKSPACE.exists():
            for f in WORKSPACE.glob("*"):
                if f.is_file():
                    f.unlink()
                elif f.is_dir() and f.name != "backup":
                    shutil.rmtree(f)
        else:
            WORKSPACE.mkdir(parents=True)

        if BACKUP.exists():
            shutil.rmtree(BACKUP)
        BACKUP.mkdir(parents=True)

        logger.info("✅ 会话已初始化")
        logger.info(f"   工作区: {WORKSPACE}")
        logger.info(f"   输出: {OUTPUT}")
    except Exception as e:
        logger.error(f"❌ 初始化会话失败: {e}")
        raise

def backup_round(round_num):
    """备份当前轮次的代码"""
    try:
        round_backup = BACKUP / f"r{round_num}"
        round_backup.mkdir(parents=True)

        if WORKSPACE.exists():
            for f in WORKSPACE.glob("*"):
                if f.is_file():
                    shutil.copy2(f, round_backup)
                elif f.is_dir() and f.name != "backup":
                    dest = round_backup / f.name
                    shutil.copytree(f, dest, dirs_exist_ok=True)

        logger.info(f"📦 Round {round_num} 已备份到 {round_backup}")
    except Exception as e:
        logger.error(f"❌ 备份 Round {round_num} 失败: {e}")
        raise

def rollback_round(round_num):
    """回滚到指定轮次"""
    try:
        round_backup = BACKUP / f"r{round_num}"
        if not round_backup.exists():
            logger.error(f"❌ 备份 r{round_num} 不存在")
            return False

        for f in WORKSPACE.glob("*"):
            if f.is_file():
                f.unlink()
            elif f.is_dir() and f.name != "backup":
                shutil.rmtree(f)

        for f in round_backup.glob("*"):
            if f.is_file():
                shutil.copy2(f, WORKSPACE)
            elif f.is_dir():
                shutil.copytree(f, WORKSPACE / f.name, dirs_exist_ok=True)

        logger.info(f"⏪ 已回滚到 Round {round_num}")
        return True
    except Exception as e:
        logger.error(f"❌ 回滚到 Round {round_num} 失败: {e}")
        raise

def save_output(agent, round_num, content):
    """保存 agent 输出"""
    try:
        filename = f"{agent}-r{round_num}.md"
        filepath = OUTPUT / filename
        filepath.write_text(content, encoding="utf-8")
        logger.info(f"📝 已保存: {filename}")
    except Exception as e:
        logger.error(f"❌ 保存输出失败: {e}")
        raise

def save_design(agent, content):
    """保存设计思路"""
    try:
        filename = f"design-{agent}.md"
        filepath = OUTPUT / filename
        filepath.write_text(content, encoding="utf-8")
        logger.info(f"📝 已保存: {filename}")
    except Exception as e:
        logger.error(f"❌ 保存设计思路失败: {e}")
        raise

def save_final_report(report):
    """保存最终复盘报告"""
    try:
        filepath = OUTPUT / "final-report.md"
        filepath.write_text(report, encoding="utf-8")
        logger.info("📋 复盘报告已保存")
    except Exception as e:
        logger.error(f"❌ 保存复盘报告失败: {e}")
        raise

def update_knowledge(category, content):
    """更新知识库"""
    try:
        filepath = KNOWLEDGE / f"{category}.md"
        existing = filepath.read_text(encoding="utf-8") if filepath.exists() else ""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        new_entry = f"\n\n## [{timestamp}]\n{content}\n"
        filepath.write_text(existing + new_entry, encoding="utf-8")
        logger.info(f"🧠 知识库已更新: {category}")
    except Exception as e:
        logger.error(f"❌ 更新知识库失败: {e}")
        raise

def update_progress(collab_num, date, task, rounds, tokens, quality, lessons, mode):
    """更新进步追踪"""
    try:
        filepath = KNOWLEDGE / "progress.md"
        existing = filepath.read_text(encoding="utf-8") if filepath.exists() else ""
        new_row = f"| {collab_num} | {date} | {task} | {rounds} | {tokens} | {quality} | {lessons} | {mode} |\n"
        filepath.write_text(existing + new_row, encoding="utf-8")
        logger.info("📊 进步数据已更新")
    except Exception as e:
        logger.error(f"❌ 更新进步数据失败: {e}")
        raise

def get_status():
    """获取当前状态"""
    try:
        output_files = sorted(OUTPUT.glob("*.md")) if OUTPUT.exists() else []
        workspace_files = list(WORKSPACE.glob("*")) if WORKSPACE.exists() else []

        logger.info("\n📋 当前状态:")
        logger.info(f"  工作区文件: {len([f for f in workspace_files if f.is_file()])}")
        logger.info(f"  输出文件: {len(output_files)}")
        logger.info(f"  备份轮次: {len(list(BACKUP.glob('r*'))) if BACKUP.exists() else 0}")

        for f in output_files:
            logger.info(f"    - {f.name}")
    except Exception as e:
        logger.error(f"❌ 获取状态失败: {e}")
        raise

def estimate_cost(task_description=""):
    """基于历史数据估算成本"""
    filepath = KNOWLEDGE / "progress.md"
    if not filepath.exists():
        logger.info("📊 无历史数据，无法估算")
        return None

    lines = filepath.read_text(encoding="utf-8").strip().split("\n")
    data_lines = [l for l in lines if l.startswith("|") and not l.startswith("| 协作") and not l.startswith("|--")]

    if len(data_lines) < 2:
        logger.info("📊 历史数据不足（<2条），无法估算")
        return None

    total_rounds = 0
    total_tokens = 0
    count = 0
    for line in data_lines:
        parts = [p.strip() for p in line.split("|") if p.strip()]
        if len(parts) >= 5:
            try:
                total_rounds += int(parts[3])
                total_tokens += int(parts[4])
                count += 1
            except ValueError:
                continue

    if count == 0:
        return None

    avg_rounds = total_rounds / count
    avg_tokens = total_tokens / count

    logger.info(f"📊 历史平均: {avg_rounds:.1f} 轮, {avg_tokens:.0f} tokens")
    logger.info(f"📊 基于 {count} 次协作数据")
    return {"avg_rounds": avg_rounds, "avg_tokens": avg_tokens}


def list_knowledge():
    """列出知识库"""
    try:
        logger.info("\n🧠 知识库:")
        for f in sorted(KNOWLEDGE.glob("*.md")):
            content = f.read_text(encoding="utf-8")
            lines = [l for l in content.split("\n") if l.strip() and not l.startswith("#") and not l.startswith("-->")]
            logger.info(f"  {f.name}: {len(lines)} 条记录")
    except Exception as e:
        logger.error(f"❌ 列出知识库失败: {e}")
        raise


def build_parser():
    """构建 argparse 子命令解析器"""
    parser = argparse.ArgumentParser(
        prog="orchestrator",
        description="同伴协作框架 - 协调脚本 v3 (状态机引擎)",
    )
    sub = parser.add_subparsers(dest="command")

    # next-action
    p_next = sub.add_parser("next-action", help="根据当前状态决定下一步")
    p_next.add_argument("--round-num", type=int, default=0, help="当前轮次")
    p_next.add_argument("--review-file", default=None, help="审查结果文件路径")

    # report
    p_report = sub.add_parser("report", help="记录子 agent 的执行结果")
    p_report.add_argument("--agent", required=True, help="子 agent 名称")
    p_report.add_argument("--round-num", type=int, required=True, help="轮次")
    p_report.add_argument("--summary", required=True, help="执行摘要")

    # analyze
    p_analyze = sub.add_parser("analyze", help="分析任务复杂度")
    p_analyze.add_argument("task", nargs="+", help="任务描述")

    # P1-3: progress 子命令
    p_progress = sub.add_parser("progress", help="更新进步追踪")
    p_progress.add_argument("--collab", required=True, help="协作编号")
    p_progress.add_argument("--date", required=True, help="日期")
    p_progress.add_argument("--task", required=True, help="任务描述")
    p_progress.add_argument("--rounds", required=True, help="轮次数")
    p_progress.add_argument("--tokens", required=True, help="token 数量")
    p_progress.add_argument("--quality", required=True, help="质量评估")
    p_progress.add_argument("--lessons", required=True, help="经验教训")
    p_progress.add_argument("--mode", required=True, help="协作模式")

    return parser


def show_help():
    """显示帮助信息"""
    print("""同伴协作框架 - 协调脚本 v3 (状态机引擎)

用法: python orchestrator.py <command> [args...]

=== 状态机命令 (argparse) ===
  analyze <task>                    分析任务复杂度，输出推荐模式和参数
  next-action [--round-num N] [--review-file PATH]
                                      根据当前状态决定下一步
  report --agent NAME --round-num N --summary TEXT
                                      记录子 agent 的执行结果

=== 状态机命令 (legacy) ===
  context <round>                   为下一轮生成精炼上下文（从上轮输出提取）
  state                             查看当前持久化状态 (state.json)

=== 会话管理 ===
  init                              初始化协作会话
  backup <round>                    备份当前轮次的代码
  rollback <round>                  回滚到指定轮次

=== 输出管理 ===
  save <agent> <round>              保存 agent 输出（从 stdin 读取）
  design <agent>                    保存设计思路（从 stdin 读取）
  final-report                      保存最终复盘报告（从 stdin 读取）

=== 知识管理 ===
  status                            查看当前状态
  knowledge                         列出知识库
  learn <category>                  更新知识库（从 stdin 读取）
  progress <num> [date] [task]...   更新进步追踪
  estimate [task_desc]              基于历史数据估算成本""")


if __name__ == "__main__":
    # 先尝试 argparse 子命令
    if len(sys.argv) >= 2 and sys.argv[1] in ("next-action", "report", "analyze", "progress"):
        parser = build_parser()
        args = parser.parse_args()

        if args.command == "next-action":
            cmd_next_action(args.round_num, args.review_file)
        elif args.command == "report":
            cmd_report_sub(args.agent, args.round_num, args.summary)
        elif args.command == "analyze":
            task_desc = " ".join(args.task)
            cmd_analyze(task_desc)
        elif args.command == "progress":
            update_progress(args.collab, args.date, args.task, args.rounds, args.tokens, args.quality, args.lessons, args.mode)
        sys.exit(0)

    # 传统命令走原有逻辑 (legacy)
    if len(sys.argv) < 2 or sys.argv[1] in ("--help", "-h", "help"):
        show_help()
        sys.exit(0)

    cmd = sys.argv[1]

    if cmd == "context":
        if len(sys.argv) < 3:
            print("❌ 缺少参数。用法: python orchestrator.py context <round>")
            sys.exit(1)
        try:
            round_num = int(sys.argv[2])
        except ValueError:
            print(f"❌ 无效轮次: '{sys.argv[2]}'，必须是整数")
            sys.exit(1)
        cmd_context(round_num)

    elif cmd == "state":
        cmd_state()

    elif cmd == "init":
        init_session()

    elif cmd == "backup":
        if len(sys.argv) < 3:
            print("❌ 缺少参数。用法: python orchestrator.py backup <round>")
            sys.exit(1)
        try:
            round_num = int(sys.argv[2])
        except ValueError:
            print(f"❌ 无效轮次: '{sys.argv[2]}'，必须是整数")
            sys.exit(1)
        backup_round(round_num)

    elif cmd == "rollback":
        if len(sys.argv) < 3:
            print("❌ 缺少参数。用法: python orchestrator.py rollback <round>")
            sys.exit(1)
        try:
            round_num = int(sys.argv[2])
        except ValueError:
            print(f"❌ 无效轮次: '{sys.argv[2]}'，必须是整数")
            sys.exit(1)
        rollback_round(round_num)

    elif cmd == "save":
        if len(sys.argv) < 4:
            print("❌ 缺少参数。用法: python orchestrator.py save <agent> <round>")
            sys.exit(1)
        agent = sys.argv[2]
        try:
            round_num = int(sys.argv[3])
        except ValueError:
            print(f"❌ 无效轮次: '{sys.argv[3]}'，必须是整数")
            sys.exit(1)
        content = sys.stdin.read() if not sys.stdin.isatty() else ""
        if not content:
            print("❌ 未提供内容，请通过 stdin 传入")
            sys.exit(1)
        save_output(agent, round_num, content)

    elif cmd == "design":
        if len(sys.argv) < 3:
            print("❌ 缺少参数。用法: python orchestrator.py design <agent>")
            sys.exit(1)
        agent = sys.argv[2]
        content = sys.stdin.read() if not sys.stdin.isatty() else ""
        if not content:
            print("❌ 未提供内容，请通过 stdin 传入")
            sys.exit(1)
        save_design(agent, content)

    elif cmd == "status":
        get_status()

    elif cmd == "knowledge":
        list_knowledge()

    elif cmd == "final-report":
        content = sys.stdin.read() if not sys.stdin.isatty() else ""
        if not content:
            print("❌ 未提供内容，请通过 stdin 传入")
            sys.exit(1)
        save_final_report(content)

    elif cmd == "learn":
        if len(sys.argv) < 3:
            print("❌ 缺少参数。用法: python orchestrator.py learn <category>")
            sys.exit(1)
        category = sys.argv[2]
        content = sys.stdin.read() if not sys.stdin.isatty() else ""
        if not content:
            print("❌ 未提供内容，请通过 stdin 传入")
            sys.exit(1)
        update_knowledge(category, content)

    elif cmd == "progress":
        if len(sys.argv) < 10:
            print("❌ 缺少参数。用法: python orchestrator.py progress <collab#> <date> <task> <rounds> <tokens> <quality> <lessons> <mode>")
            sys.exit(1)
        update_progress(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], sys.argv[6], sys.argv[7], sys.argv[8], sys.argv[9])

    elif cmd == "estimate":
        task_desc = " ".join(sys.argv[2:]) if len(sys.argv) > 2 else ""
        estimate_cost(task_desc)

    elif cmd in ("-h", "--help", "help"):
        show_help()

    else:
        print(f"❌ 未知命令: {cmd}")
        show_help()
        sys.exit(1)
