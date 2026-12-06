"""Executa tarefas de escrita em Claude Code e Codex CLI, isolados de config do usuário.

Isolamento:
  - Claude: `claude -p --setting-sources project --strict-mcp-config`, sem CLAUDE.md do
    usuário, sem plugins, sem MCP. Modelo Sonnet (alias `sonnet`).
  - Codex: CODEX_HOME próprio (BENCH_DIR/codex_home) com link para o auth.json e config
    mínima, sem skills, sem plugins, sem AGENTS.md. Sandbox workspace-write.

Cada job roda num diretório próprio com draft.md e, no regime unslop, uma cópia do skill
em ./unslop. O agente grava o resultado em out.md.
"""

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = Path(os.environ.get("BENCH_DIR", "/data/ml/unslop-v3/bench"))
CODEX_HOME = BENCH / "codex_home"
SKILL_FILES = ["SKILL.md", "eval.md", "references", "scripts"]

PROMPTS = {
    "naive": (
        "Reescreva o texto do arquivo draft.md para que soe mais humano e natural, como um "
        "brasileiro escreveria. Mantenha os fatos e o tamanho aproximado. Grave só o texto final "
        "em out.md, sem comentários nem título extra."
    ),
    "unslop": (
        "Use o skill unslop que está em ./unslop: leia ./unslop/SKILL.md e siga as instruções dele "
        "no modo EDIT para revisar o texto do arquivo draft.md. Não há amostra de voz, siga sem "
        "perguntar. Mantenha os fatos e o tamanho aproximado. Grave só o texto final em out.md, "
        "sem comentários nem título extra."
    ),
}

CLAUDE_TOOLS = {
    "none": None,
    "naive": "Read,Write",
    "unslop": "Read,Write,Edit,Glob,Grep,Bash",
}


def install_skill(ws: Path) -> None:
    dst = ws / "unslop"
    dst.mkdir(parents=True, exist_ok=True)
    for name in SKILL_FILES:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, dst / name, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(src, dst / name)


def run_claude(ws: Path, prompt: str, tools: str | None, timeout: int = 600) -> dict:
    cmd = [
        "claude", "-p", "--model", "sonnet", "--setting-sources", "project", "--strict-mcp-config",
        "--no-session-persistence", "--output-format", "stream-json", "--verbose",
    ]
    if tools is None:
        cmd += ["--tools", ""]
    else:
        cmd += ["--tools", tools, "--permission-mode", "acceptEdits"]
        if "Bash" in tools:
            cmd += ["--allowedTools", "Bash"]
    cmd += ["--", prompt]
    t0 = time.time()
    p = subprocess.run(cmd, cwd=ws, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
    meta = {"agent": "claude", "exit": p.returncode, "seconds": round(time.time() - t0, 1)}
    cmds, final = [], None
    for line in p.stdout.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "assistant":
            for c in (ev.get("message") or {}).get("content") or []:
                if c.get("type") == "tool_use" and c.get("name") == "Bash":
                    cmds.append(str((c.get("input") or {}).get("command", "")))
        elif ev.get("type") == "result":
            final = ev
    meta["commands"] = cmds
    if final is not None:
        meta.update({"result": final.get("result", ""), "num_turns": final.get("num_turns"),
                     "is_error": final.get("is_error"), "usage": final.get("usage"),
                     "model": next(iter((final.get("modelUsage") or {}).keys()), None),
                     "permission_denials": final.get("permission_denials") or []})
    else:
        meta["result"] = p.stdout[-2000:]
        meta["stderr"] = p.stderr[-2000:]
    return meta


def run_codex(ws: Path, prompt: str, timeout: int = 600) -> dict:
    env = dict(os.environ, CODEX_HOME=str(CODEX_HOME))
    last = ws / ".codex_last.txt"
    cmd = ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "--json", "-C", str(ws), "-o", str(last), prompt]
    t0 = time.time()
    p = subprocess.run(cmd, cwd=ws, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, env=env)
    meta = {"agent": "codex", "exit": p.returncode, "seconds": round(time.time() - t0, 1), "model": "gpt-6.2-sol (low)"}
    meta["result"] = last.read_text(encoding="utf-8") if last.exists() else ""
    cmds = []
    for line in p.stdout.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        item = ev.get("item") or {}
        if item.get("type") == "command_execution" and ev.get("type") == "item.completed":
            cmds.append(str(item.get("command", "")))
    meta["commands"] = cmds
    if p.returncode != 0:
        meta["stderr"] = (p.stderr or p.stdout)[-2000:]
    return meta


def complete(agent: str, prompt: str, ws: Path) -> dict:
    """Pergunta sem ferramentas (gera texto direto na resposta)."""
    ws.mkdir(parents=True, exist_ok=True)
    if agent == "claude":
        return run_claude(ws, prompt, None)
    return run_codex(ws, prompt + "\n\nResponda só com o texto pedido, sem criar nem editar arquivos.")


def rewrite(agent: str, regime: str, text: str, ws: Path) -> dict:
    """Reescreve `text` no regime naive ou unslop e devolve meta com o conteúdo de out.md."""
    shutil.rmtree(ws, ignore_errors=True)
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "draft.md").write_text(text, encoding="utf-8")
    if regime == "unslop":
        install_skill(ws)
    prompt = PROMPTS[regime]
    meta = run_claude(ws, prompt, CLAUDE_TOOLS[regime]) if agent == "claude" else run_codex(ws, prompt)
    out = ws / "out.md"
    meta["output"] = out.read_text(encoding="utf-8").strip() if out.exists() else ""
    meta["regime"] = regime
    return meta
