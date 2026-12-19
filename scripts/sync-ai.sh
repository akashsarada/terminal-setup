#!/usr/bin/env bash

# AI steering, rules, skills, and agents sync helper

sync_kiro() {
  local script_dir="$1"
  mkdir -p "$HOME/.kiro/steering"
  cp "$script_dir/ai/global-conventions.md" "$HOME/.kiro/steering/"
  cp "$script_dir/ai/code-conventions.md" "$HOME/.kiro/steering/"
  cp "$script_dir/ai/delegation/core.md" "$HOME/.kiro/steering/delegation-core.md"
  cp "$script_dir/ai/delegation/adapters/kiro-binding.md" "$HOME/.kiro/steering/delegation-kiro-binding.md"
  cp "$script_dir/ai/digital-team/workflow.md" "$HOME/.kiro/steering/digital-team.md"
  cp "$script_dir/ai/debugging/workflow.md" "$HOME/.kiro/steering/debugging.md"
  cp "$script_dir/ai/security-audit/SKILL.md" "$HOME/.kiro/steering/security-audit.md"
  cp "$script_dir/ai/session-record-recall/rule.md" "$HOME/.kiro/steering/session-record-recall.md"
  mkdir -p "$HOME/.kiro/agents"
  for agent_spec in "$script_dir/ai/agents/kiro/agents/"*.json; do
    if [ -f "$agent_spec" ]; then
      cp "$agent_spec" "$HOME/.kiro/agents/"
    fi
  done
  echo "✅ Copied AI steering and agent files to ~/.kiro/"
}

sync_claude() {
  local script_dir="$1"
  mkdir -p "$HOME/.claude/rules"
  mkdir -p "$HOME/.claude/agents"
  mkdir -p "$HOME/.claude/skills/debugging"
  mkdir -p "$HOME/.claude/skills/humanizer"
  mkdir -p "$HOME/.claude/skills/security-audit"
  mkdir -p "$HOME/.claude/skills/session-record-recall"
  cp "$script_dir/ai/AGENTS.md" "$HOME/.claude/CLAUDE.md"
  cp "$script_dir/ai/global-conventions.md" "$HOME/.claude/rules/"
  cp "$script_dir/ai/code-conventions.md" "$HOME/.claude/rules/"
  cp "$script_dir/ai/delegation/core.md" "$HOME/.claude/rules/delegation-core.md"
  cp "$script_dir/ai/digital-team/workflow.md" "$HOME/.claude/rules/digital-team.md"
  cp "$script_dir/ai/debugging/workflow.md" "$HOME/.claude/rules/debugging.md"
  cp "$script_dir/ai/debugging/SKILL.md" "$HOME/.claude/skills/debugging/SKILL.md"
  cp "$script_dir/ai/humanizer/SKILL.md" "$HOME/.claude/skills/humanizer/SKILL.md"
  cp -r "$script_dir/ai/security-audit/"* "$HOME/.claude/skills/security-audit/"
  cp -r "$script_dir/ai/session-record-recall/"* "$HOME/.claude/skills/session-record-recall/"
  cp "$script_dir/ai/session-record-recall/rule.md" "$HOME/.claude/rules/session-record-recall.md"
  for agent_file in "$script_dir/ai/agents/claude-code/"*.md; do
    if [ -f "$agent_file" ]; then
      cp "$agent_file" "$HOME/.claude/agents/"
    fi
  done
  echo "✅ Copied AI steering, skill, and agent files to ~/.claude/"
}

sync_antigravity() {
  local script_dir="$1"
  mkdir -p "$HOME/.gemini/skills/delegation-core"
  mkdir -p "$HOME/.gemini/skills/digital-team"
  mkdir -p "$HOME/.gemini/skills/debugging"
  mkdir -p "$HOME/.gemini/skills/humanizer"
  mkdir -p "$HOME/.gemini/skills/security-audit"
  mkdir -p "$HOME/.gemini/skills/session-record-recall"
  mkdir -p "$HOME/.gemini/config/agents"
  mkdir -p "$HOME/.gemini/rules"
  cp "$script_dir/ai/AGENTS.md" "$HOME/.gemini/GEMINI.md"
  cp "$script_dir/ai/global-conventions.md" "$HOME/.gemini/"
  cp "$script_dir/ai/code-conventions.md" "$HOME/.gemini/"
  cp "$script_dir/ai/global-conventions.md" "$HOME/.gemini/rules/"
  cp "$script_dir/ai/code-conventions.md" "$HOME/.gemini/rules/"
  cp "$script_dir/ai/delegation/core.md" "$HOME/.gemini/delegation-core.md"
  cp "$script_dir/ai/digital-team/workflow.md" "$HOME/.gemini/digital-team.md"
  cp "$script_dir/ai/debugging/workflow.md" "$HOME/.gemini/debugging.md"
  cp "$script_dir/ai/delegation/SKILL.md" "$HOME/.gemini/skills/delegation-core/SKILL.md"
  cp -r "$script_dir/ai/digital-team/"* "$HOME/.gemini/skills/digital-team/"
  cp "$script_dir/ai/debugging/SKILL.md" "$HOME/.gemini/skills/debugging/SKILL.md"
  cp "$script_dir/ai/humanizer/SKILL.md" "$HOME/.gemini/skills/humanizer/SKILL.md"
  cp -r "$script_dir/ai/security-audit/"* "$HOME/.gemini/skills/security-audit/"
  cp -r "$script_dir/ai/session-record-recall/"* "$HOME/.gemini/skills/session-record-recall/"
  cp "$script_dir/ai/session-record-recall/rule.md" "$HOME/.gemini/rules/session-record-recall.md"
  for agent_file in "$script_dir/ai/agents/antigravity/"*.md; do
    if [ -f "$agent_file" ]; then
      local agent_name
      agent_name=$(basename "$agent_file" .md)
      mkdir -p "$HOME/.gemini/config/agents/$agent_name"
      cp "$agent_file" "$HOME/.gemini/config/agents/$agent_name/agent.md"
    fi
  done
  echo "✅ Copied AI steering, skill, and agent files to ~/.gemini/"
}

sync_ai_configs() {
  local script_dir="$1"
  local force_kiro="${2:-false}"
  local force_claude="${3:-false}"
  local force_antigravity="${4:-false}"

  if [[ "$force_kiro" == true ]] || command -v kiro &>/dev/null || [ -d "$HOME/.kiro" ]; then
    sync_kiro "$script_dir"
  else
    echo "⏩ Skipped ~/.kiro/steering/ (kiro not selected/installed)"
  fi

  if [[ "$force_claude" == true ]] || command -v claude &>/dev/null || [ -d "$HOME/.claude" ]; then
    sync_claude "$script_dir"
  else
    echo "⏩ Skipped ~/.claude/rules/ (claude not selected/installed)"
  fi

  if [[ "$force_antigravity" == true ]] || command -v agy &>/dev/null || [ -d "$HOME/.gemini" ]; then
    sync_antigravity "$script_dir"
  else
    echo "⏩ Skipped ~/.gemini/ (antigravity not selected/installed)"
  fi
}

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  sync_ai_configs "$SCRIPT_DIR" "$@"
fi
