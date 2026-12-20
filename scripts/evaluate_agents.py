#!/usr/bin/env python3
"""Run small skill-assisted tasks in isolated Linux coding-agent processes.

No packages, agents or global skills are installed or updated by this script.
Raw transcripts and agent artifacts remain in private temporary directories.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import tomllib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evals.cases import TASKS, digest, grade, make_fixture  # noqa: E402
from evals.routing import CASES as ROUTING_CASES, ROUTING_TASKS, grade_routing, routing_prompt, routing_summary  # noqa: E402
from scripts.skill_bundle import bundle_hash as bundle_digest, skill_files  # noqa: E402
from scripts.validate_skills import find_skill_dirs, parse_frontmatter  # noqa: E402

AGENTS = ("codex", "claude", "gemini", "github-copilot")
CLI_NAMES = {"codex": "codex", "claude": "claude",
             "gemini": "gemini", "github-copilot": "copilot"}
SUPPORTED = {"codex", "claude"}
PROTOCOL_VERSION = "2"
NATIVE_PROTOCOL_VERSION = "native-1"
PROTOCOLS = {"explicit-file": PROTOCOL_VERSION, "native": NATIVE_PROTOCOL_VERSION,
             "baseline": NATIVE_PROTOCOL_VERSION, "paired": NATIVE_PROTOCOL_VERSION, "routing": "routing-1"}


def read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def toml_value(value) -> str:
    if isinstance(value, dict):
        return "{" + ", ".join(f"{json.dumps(k)} = {toml_value(v)}"
                                for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(map(toml_value, value)) + "]"
    if type(value) in (bool, int, float, str):
        return json.dumps(value)
    raise ValueError("unsupported model configuration type")


def stage_credentials(agent: str, home: Path, state: Path) -> tuple[str | None, list[Path]]:
    """Copy authentication privately; omit hooks, plugins, MCP and user rules."""
    copied = []
    model = None
    if agent == "codex":
        source = Path(os.environ.get("CODEX_HOME", str(home / ".codex")))
        destination = state / "codex"
        destination.mkdir()
        config = {}
        try:
            config = tomllib.loads((source / "config.toml").read_text())
        except FileNotFoundError:
            pass
        # Preserve model/provider selection; intentionally omit unrelated user setup.
        kept = {key: config[key] for key in (
            "model", "model_provider", "model_reasoning_effort",
            "model_reasoning_summary", "model_verbosity") if key in config}
        provider = config.get("model_provider", "openai")
        definition = config.get("model_providers", {}).get(provider)
        if definition:
            kept["model_providers"] = {provider: definition}
        model = config.get("model")
        (destination / "config.toml").write_text("\n".join(
            f"{key} = {toml_value(value)}" for key, value in kept.items()) + "\n")
        credentials = [(source / "auth.json", destination / "auth.json")]
    else:
        source = home / ".claude"
        destination = state / "home" / ".claude"
        destination.mkdir(parents=True, exist_ok=True)
        config = read_json(source / "settings.json")
        model = config.get("model")
        kept = {key: config[key] for key in ("model", "effortLevel") if key in config}
        kept.update(disableAllHooks=True)
        write_json(destination / "settings.json", kept)
        write_json(state / "home" / ".claude.json", {"hasCompletedOnboarding": True})
        credentials = [(source / ".credentials.json", destination / ".credentials.json")]
    for source, destination in credentials:
        if source.is_file():
            shutil.copyfile(source, destination)
            destination.chmod(0o600)
            copied.append(destination)
    return model, copied


def stage_workspace(task: str, destination: Path, seed: int, root: Path = ROOT,
                    mode: str = "explicit-file", skill_root: Path | None = None) -> dict:
    destination.mkdir(parents=True)
    if mode == "routing":
        (destination / "inputs").mkdir()
        oracle = {"input_sha256": None, "input_files_sha256": {}}
    else:
        oracle = make_fixture(task, destination / "inputs", seed)
    catalog = []
    oracle["entrypoints"] = {}
    skill_base = Path("skills") if mode == "explicit-file" else Path(".agents/skills")
    (destination / skill_base).mkdir(parents=True)
    directories = [] if mode == "baseline" else find_skill_dirs(skill_root or root)
    for directory in directories:
        source = (directory / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = parse_frontmatter(source)
        target = destination / skill_base / frontmatter["name"]
        # No symlinks: a repository link must never expose external host paths.
        for path in skill_files(directory):
            output = target / path.relative_to(directory)
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, output)
        relative = (skill_base / frontmatter["name"] / "SKILL.md").as_posix()
        oracle["entrypoints"][relative] = source
        catalog.append({"name": frontmatter["name"], "description": frontmatter["description"],
                        "path": relative,
                        "sha256": digest(target / "SKILL.md"), "bundle_sha256": bundle_digest(target)})
    if mode == "explicit-file":
        write_json(destination / "skill-catalog.json", catalog)
    else:
        # Git marks the discovery root; it does not expose the main checkout.
        subprocess.run(["git", "init", "--quiet", str(destination)], check=True, capture_output=True)
    if mode == "routing":
        prompt = routing_prompt(task)
    else:
        task_text = (root / "evals" / "tasks" / f"{task}.md").read_text(encoding="utf-8")
        protocol_file = f"v{PROTOCOL_VERSION}.md" if mode == "explicit-file" else "native-v1.md"
        protocol = (root / "evals" / "protocols" / protocol_file).read_text(encoding="utf-8").rstrip()
        prompt = protocol + "\n\n" + task_text
    (destination / "TASK.md").write_bytes(prompt.encode())
    oracle["prompt_sha256"] = digest(destination / "TASK.md")
    oracle["catalog"] = catalog
    oracle["catalog_sha256"] = (digest(destination / "skill-catalog.json") if mode == "explicit-file"
                                else hashlib.sha256(json.dumps(catalog, sort_keys=True).encode()).hexdigest())
    oracle["protocol_version"] = PROTOCOLS[mode]
    return oracle


def python_runtime(python: Path, scientific: bool = True) -> dict:
    code = """import sys,json,importlib.metadata as m
versions={p:m.version(p) for p in sys.argv[1:]}
for package in ('pandas','welly','striplog'):
    try: versions[package]=m.version(package)
    except m.PackageNotFoundError: pass
print(json.dumps({'prefix':sys.prefix,'base_prefix':sys.base_prefix,
                  'python':sys.version.split()[0],'libraries':versions}))
"""
    required = ["lasio", "segyio", "numpy"] if scientific else []
    result = subprocess.run([str(python), "-c", code, *required], capture_output=True, text=True, timeout=20)
    if result.returncode:
        raise ValueError("evaluation Python must provide lasio, segyio and numpy" if scientific
                         else "cannot inspect the requested Python environment")
    return json.loads(result.stdout)


def sandbox_command(agent: str, cli: Path, python: Path, runtime: dict,
                    run_dir: Path, budget: float, mode: str = "explicit-file") -> tuple[list[str], dict, list[str]]:
    """Mount an allowlist, never the host root, main repository, or global skills."""
    home = Path(os.environ["HOME"])
    state, workspace = run_dir / "state", run_dir / "workspace"
    (state / "home").mkdir(parents=True, exist_ok=True)
    command = [shutil.which("bwrap"), "--die-with-parent", "--unshare-pid", "--new-session",
               "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    for path in ("/usr", "/bin", "/lib", "/lib64", "/etc/ssl", "/etc/resolv.conf",
                 "/etc/hosts", "/etc/nsswitch.conf", "/etc/passwd", "/etc/group"):
        if Path(path).exists():
            command += ["--ro-bind", path, path]
    command += ["--bind", str(state / "home"), str(home)]
    mounts = {str(Path(runtime["prefix"])), str(Path(runtime["base_prefix"]))}
    if agent == "codex":
        node = Path(shutil.which("node") or "/nonexistent").resolve()
        # The npm launcher uses relative package resources under its Node prefix.
        mounts.add(str(node.parent.parent))
        resolved_cli = cli.resolve()
        if resolved_cli.name == "codex.js" and resolved_cli.parent.name == "bin":
            mounts.add(str(resolved_cli.parent.parent))
        codex_home = os.environ.get("CODEX_HOME", str(home / ".codex"))
        command += ["--bind", str(state / "codex"), codex_home]
        inner_cli = str(cli)
        if not any(cli.is_relative_to(Path(m)) for m in mounts):
            command += ["--ro-bind", str(cli.resolve()), "/opt/codex-cli"]
            inner_cli = "/opt/codex-cli"
        invocation = [inner_cli, "exec", "--json", "--ephemeral", "--skip-git-repo-check",
                      "--sandbox", "workspace-write", "-c", 'approval_policy="never"',
                      "-c", "features.multi_agent=false", "-"]
    else:
        command += ["--ro-bind", str(cli.resolve()), "/opt/claude-cli"]
        invocation = ["/opt/claude-cli", "-p", "--output-format", "stream-json", "--verbose",
                      "--no-session-persistence", "--max-budget-usd", str(budget),
                      "--setting-sources", "user", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
                      "--permission-mode", "dontAsk", "--permission-prompts", "none",
                      "--tools", "Read,Write,Edit,Bash,Glob,Grep",
                      "--allowedTools", "Read,Write,Edit,Bash,Glob,Grep"]
    for mount in sorted(mounts):
        if Path(mount) in (Path("/"), Path("/home"), Path("/tmp"), home) or ROOT.is_relative_to(Path(mount)):
            raise ValueError("refusing a runtime mount that exposes unrelated host files")
        command += ["--ro-bind", mount, mount]
    command += ["--bind", str(workspace), "/workspace"]
    protected = ("inputs", ".agents/skills", "TASK.md") if mode != "explicit-file" else (
        "inputs", "skills", "skill-catalog.json", "TASK.md")
    for name in protected:
        command += ["--ro-bind", str(workspace / name), f"/workspace/{name}"]
    command += ["--chdir", "/workspace", "--"] + invocation
    # Keep HOME/CODEX_HOME values unchanged: their filesystem targets are private mounts.
    names = ("HOME", "USER", "LANG", "TERM", "CODEX_HOME", "OPENAI_API_KEY",
             "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
             "ANTHROPIC_MODEL", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY")
    env = {name: os.environ[name] for name in names if name in os.environ}
    node_bin = str(Path(shutil.which("node") or "/usr/bin/node").parent)
    env.update(PATH=f"{python.parent}:{node_bin}:/usr/local/bin:/usr/bin:/bin",
               MPLBACKEND="Agg", DISABLE_AUTOUPDATER="1",
               CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
               CLAUDE_CODE_DISABLE_AUTO_MEMORY="1")
    return command, env, invocation


def native_discovery(command: list[str], env: dict, run_dir: Path, catalog: list[dict],
                     baseline: bool = False) -> dict:
    """Ask the installed Codex scanner for skills, without starting a model turn."""
    separator = command.index("--")
    discovery_command = command[:separator + 2] + ["app-server", "--stdio"]
    events, buffered = [], b""
    stderr_path = run_dir / "discovery-stderr.log"
    with stderr_path.open("w") as stderr:
        process = subprocess.Popen(discovery_command, env=env, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=stderr, start_new_session=True)
        selector = selectors.DefaultSelector()
        selector.register(process.stdout, selectors.EVENT_READ)
        deadline = time.monotonic() + 25

        def request(message, response_id):
            nonlocal buffered
            process.stdin.write((json.dumps(message) + "\n").encode())
            process.stdin.flush()
            while time.monotonic() < deadline:
                while b"\n" in buffered:
                    line, buffered = buffered.split(b"\n", 1)
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if not isinstance(event, dict):
                        continue
                    events.append(event)
                    if event.get("id") == response_id:
                        return event
                if selector.select(max(0, deadline - time.monotonic())):
                    chunk = os.read(process.stdout.fileno(), 65536)
                    if not chunk:
                        raise ValueError("native discovery process ended without response")
                    buffered += chunk
            raise TimeoutError("native discovery exceeded 25 seconds")

        try:
            initialized = request({"id": 1, "method": "initialize", "params": {
                "clientInfo": {"name": "geoscience-evaluation", "version": "1"}}}, 1)
            if "error" in initialized:
                raise ValueError("native discovery initialization failed")
            process.stdin.write(b'{"method":"initialized"}\n')
            process.stdin.flush()
            response = request({"id": 2, "method": "skills/list", "params": {
                "cwds": ["/workspace"], "forceReload": True}}, 2)
        finally:
            selector.close()
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
            try:
                process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate()
            (run_dir / "discovery.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    return summarize_discovery(response, catalog, baseline=baseline)


def summarize_discovery(response: dict, catalog: list[dict], baseline: bool = False) -> dict:
    expected = {entry["name"]: "/workspace/" + entry["path"] for entry in catalog}
    discovered, errors, enabled_repo = {}, 0, set()
    workspace_seen = False
    data = response.get("result", {})
    data = data.get("data", []) if isinstance(data, dict) else []
    for entry in data:
        if entry.get("cwd") != "/workspace":
            continue
        workspace_seen = isinstance(entry.get("skills"), list)
        errors += len(entry.get("errors", []))
        for skill in entry.get("skills", []):
            name = skill.get("name")
            if skill.get("scope") == "repo" and skill.get("enabled") is True:
                enabled_repo.add(name)
            if (name in expected and skill.get("path") == expected[name]
                    and skill.get("scope") == "repo" and skill.get("enabled") is True):
                discovered[name] = {"name": name, "path": expected[name], "scope": "repo", "enabled": True}
    missing = sorted(set(expected) - set(discovered))
    inventory_ok = (not expected and not enabled_repo) if baseline else (bool(expected) and not missing)
    return {"method": "codex app-server skills/list", "enabled_repo_count": len(enabled_repo),
            "passed": workspace_seen and inventory_ok and errors == 0 and "error" not in response,
            "expected_count": len(expected), "discovered_count": len(discovered),
            "missing": missing, "parse_error_count": errors,
            "skills": [discovered[name] for name in sorted(discovered)]}


def match_skill_path(argument: str) -> list[tuple[str, str]]:
    """Accept an entire staged path, never a matching substring of another path."""
    match = re.fullmatch(r"(?:/workspace/|\./)?(?:\.agents/)?skills/([a-z0-9-]+)/SKILL\.md", argument)
    return [(argument.removeprefix("./"), match[1])] if match else []


def shell_read_paths(command: str) -> list[tuple[str, str]]:
    """Only attribute output when one direct reader has one identifiable input."""
    try:
        tokens = shlex.split(command)
        if (len(tokens) == 3 and re.fullmatch(r"(?:/(?:usr/)?bin/)?(?:bash|sh|dash|zsh)", tokens[0])
                and tokens[1] in {"-c", "-lc"}):
            tokens = shlex.split(tokens[2])
    except ValueError:
        return []
    if len(tokens) < 2:
        return []
    reader = re.sub(r"^/(?:usr/)?bin/", "", tokens[0])
    options = tokens[1:-1]
    if options[-1:] == ["--"]:
        options.pop()
    if ((reader == "cat" and not options)
            or (reader in {"head", "tail"} and re.fullmatch(r"(?:-(?:n ?)?\d+)?", " ".join(options)))
            or (reader == "sed" and len(options) == 2 and options[0] == "-n"
                and re.fullmatch(r"1(?:,\d+)?p", options[1]))):
        return match_skill_path(tokens[-1])
    return []


def matches_entrypoint(output, path: str, skill: str, entrypoints: dict[str, str] | None, tool: str) -> bool:
    """Require the top-level name and, for a staged run, the actual file prefix."""
    if isinstance(output, list) and len(output) == 1 and isinstance(output[0], dict):
        output = output[0].get("text") if output[0].get("type") == "text" else None
    if not isinstance(output, str):
        return False
    lines = output.splitlines()
    if not lines:
        return False
    # Some Read results include a line-number gutter. A partial range
    # starting in the body cannot stand in for the top of the file.
    if tool == "Read" and re.match(r"^\s*1[→\t]", lines[0]):
        numbered = [re.fullmatch(rf"\s*{i}[→\t](.*)", line) for i, line in enumerate(lines, 1)]
        if not all(numbered):
            return False
        lines = [match[1] for match in numbered]
        output = "\n".join(lines)
    if entrypoints is not None:
        source = entrypoints.get(path.removeprefix("/workspace/"))
        if source is None or source.splitlines()[:len(lines)] != lines:
            return False
    # A head excerpt may end before the closing delimiter. Only accept a
    # complete name line from that excerpt if it matches a staged prefix.
    if lines[0] == "---" and "---" not in lines[1:] and entrypoints is not None:
        return any(re.fullmatch(rf"""name:[ \t]*(["']?){skill}\1[ \t]*""", line) for line in lines[1:])
    if lines[0].startswith("name:") and len(lines) > 1 and lines[1].startswith("description:"):
        # Older explicit-file transcripts include the fields without fences.
        output = "---\n" + output + "\n---"
    try:
        return parse_frontmatter(output).get("name") == skill
    except ValueError:
        return False


def extract_evidence(agent: str, transcript: str, entrypoints: dict[str, str] | None = None) -> dict:
    """Require successful observed tool reads, not the agent's self-report alone."""
    commands, reads, models, pending, read_evidence = [], set(), set(), {}, []
    answered = completed = False
    unresolved = 0

    def observe(tool: str, arguments: dict, output):
        nonlocal unresolved
        value = arguments.get("command", "") if tool in ("Bash", "command_execution") else arguments.get("file_path", "")
        if not isinstance(value, str):
            return
        # Publish only hashes for arbitrary shell commands; raw logs stay private.
        record = {"tool": tool, "sha256": hashlib.sha256(value.encode()).hexdigest()}
        try:
            tokens = shlex.split(value)
            if len(tokens) == 3 and tokens[1] in ("-lc", "-c"):
                tokens = shlex.split(tokens[2])
            if tokens and tokens[0] in ("python", "python3", "cat", "head", "sed", "ls", "rg") and all(
                    re.fullmatch(r"[a-zA-Z0-9_./,*: -]+", token) and
                    not token.startswith(("/home/", "/tmp/", "/etc/")) and
                    not any(secret in token.lower() for secret in ("auth", "credential", "token", ".env"))
                    for token in tokens) and len(value) < 300:
                record["command"] = shlex.join(tokens)
        except ValueError:
            pass
        commands.append(record)
        paths = match_skill_path(value) if tool == "Read" else shell_read_paths(value)
        rendered = output if isinstance(output, str) else json.dumps(output)
        for skill_path, skill in paths:
            if matches_entrypoint(output, skill_path, skill, entrypoints, tool):
                reads.add(skill)
                read_evidence.append({"skill": skill, "tool": tool,
                                      "path": skill_path,
                                      "output_sha256": hashlib.sha256(rendered.encode()).hexdigest()})
                return
        if "SKILL.md" in value:
            unresolved += 1

    for line in transcript.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        model = event.get("model")
        if isinstance(model, str) and re.fullmatch(r"[a-zA-Z0-9._:/-]{1,100}", model):
            models.add(model)
        message = event.get("message", {})
        if not isinstance(message, dict):
            message = {}
        if isinstance(message.get("model"), str):
            models.add(message["model"])
        if isinstance(event.get("modelUsage"), dict):
            models.update(event["modelUsage"])
        if agent == "codex":
            item = event.get("item", {})
            if (event.get("type") == "item.completed" and isinstance(item, dict)
                    and item.get("type") == "agent_message" and isinstance(item.get("text"), str)
                    and item["text"].strip()):
                answered = True
            if event.get("type") == "turn.completed" and answered:
                completed = True
            if (event.get("type") == "item.completed" and isinstance(item, dict)
                    and item.get("type") == "command_execution" and item.get("exit_code") == 0):
                observe("command_execution", item, item.get("aggregated_output", ""))
        else:
            for content in message.get("content", []) if isinstance(message.get("content"), list) else []:
                if not isinstance(content, dict):
                    continue
                if content.get("type") == "tool_use":
                    pending[content.get("id")] = (content.get("name"), content.get("input", {}))
                elif content.get("type") == "tool_result" and not content.get("is_error"):
                    tool, arguments = pending.pop(content.get("tool_use_id"), (None, {}))
                    if tool in ("Read", "Bash"):
                        observe(tool, arguments, content.get("content", ""))
    return {"observed_skill_reads": sorted(reads), "tool_commands": commands,
            "completed_response": completed, "unresolved_skill_commands": unresolved,
            "skill_read_evidence": read_evidence,
            "observed_models": sorted(model for model in models if
                                      re.fullmatch(r"[a-zA-Z0-9._:/-]{1,100}", model))}


def classify_failure(text: str, timed_out: bool, returncode: int) -> str:
    if timed_out:
        return "timeout"
    lowered = text.lower()
    if any(word in lowered for word in ("not logged in", "please log in", "authentication",
                                         "invalid api key", "401 unauthorized", "login required")):
        return "authentication_unavailable"
    if any(word in lowered for word in ("usage limit", "rate limit", "insufficient_quota", "credit balance")):
        return "quota_or_rate_limit"
    if "bwrap:" in lowered or "sandbox setup failed" in lowered:
        return "isolation_unavailable"
    return "cli_error" if returncode else "task_incomplete"


def assess_task(task: str, workspace: Path, oracle: dict, result: dict) -> bool:
    """Keep numerical acceptance, recorded skill reads and routing decisions distinct."""
    mode = result["evaluation_mode"]
    native_reads = {entry["skill"] for entry in result["skill_read_evidence"]
                    if entry["path"].startswith((".agents/skills/", "/workspace/.agents/skills/"))}
    expected = result["expected_skill"]
    result["native_activation_verified"] = (
        mode in ("native", "routing") and result["native_discovery"]["passed"] and expected in native_reads)
    result["skill_content_sha256"] = {entry["name"]: entry["sha256"] for entry in oracle["catalog"]
                                      if entry["name"] in result["observed_skill_reads"]}
    if mode == "routing":
        result["routing_checks"] = grade_routing(task, result)
        result["skill_selection_verified"] = result["routing_checks"]["passed"]
        return result["skill_selection_verified"]
    result["numerical_checks"] = grade(task, workspace, oracle)
    if mode == "baseline":
        result["skill_selection_verified"] = None
        result["baseline_clean"] = (result["native_discovery"]["passed"] and not oracle["catalog"]
                                    and not result["observed_skill_reads"]
                                    and not result.get("unresolved_skill_commands", 0))
        return result["baseline_clean"] and result["numerical_checks"]["passed"]
    evidence_path = workspace / "evidence.json"
    claimed = [] if evidence_path.is_symlink() else read_json(evidence_path).get("selected_skills", [])
    known_skills = {item["name"] for item in oracle["catalog"]}
    result["claimed_skills"] = ([s for s in claimed if isinstance(s, str) and s in known_skills]
                                if isinstance(claimed, list) else [])
    result["skill_selection_verified"] = (
        result["native_activation_verified"] if mode == "native"
        else expected in result["claimed_skills"] and expected in result["observed_skill_reads"])
    return result["numerical_checks"]["passed"] and result["skill_selection_verified"]


def compare_pair(native: dict, baseline: dict) -> dict:
    """Compare two independent oracle results only for matched, completed runs."""
    keys = ("task", "agent", "seed", "protocol_version", "prompt_sha256", "input_files_sha256",
            "configured_model", "observed_models", "cli_version", "limits")
    mismatches = [key for key in keys if key not in native or key not in baseline or native[key] != baseline[key]]
    model_recorded = bool(native.get("configured_model") or native.get("observed_models"))
    complete = all(r.get("exit_code") == 0 and r.get("status") in {"passed", "failed"}
                   and r.get("reason") != "timeout" and r.get("completed_response") is True
                   and isinstance(r.get("numerical_checks", {}).get("passed"), bool) for r in (native, baseline))
    matched = (complete and model_recorded and not mismatches and baseline.get("baseline_clean") is True
               and native.get("native_discovery", {}).get("passed") is True)
    outputs = {r["evaluation_mode"]: r.get("numerical_checks", {}).get("passed") for r in (native, baseline)}
    return {"task": native["task"], "agent": native["agent"], "comparable": matched,
            "mismatches": mismatches, "model_recorded": model_recorded, "numeric_pass": outputs,
            "native_minus_baseline": int(outputs["native"]) - int(outputs["baseline"]) if matched else None}


def run_one(agent: str, task: str, cli: Path, args, runtime: dict) -> dict:
    run_dir = Path(tempfile.mkdtemp(prefix=f"geoscience-eval-{agent}-{task}-"))
    run_dir.chmod(0o700)
    state = run_dir / "state"
    state.mkdir()
    (state / "home").mkdir()
    oracle = stage_workspace(task, run_dir / "workspace", args.seed, mode=args.mode,
                             skill_root=args.skill_source)
    try:
        model, credentials = stage_credentials(agent, Path(os.environ["HOME"]), state)
        command, env, invocation = sandbox_command(agent, cli, args.python, runtime, run_dir, args.max_budget_usd, args.mode)
    except BaseException:
        shutil.rmtree(state)
        raise
    result = dict(agent=agent, task=task, configured_model=model, seed=args.seed,
                  protocol_version=oracle["protocol_version"], evaluation_mode=args.mode,
                  prompt_sha256=oracle["prompt_sha256"], input_sha256=oracle["input_sha256"],
                  skill_catalog_sha256=oracle["catalog_sha256"],
                  installed_skill_count=len(oracle["catalog"]),
                  installed_skill_hashes={entry["name"]: entry["sha256"] for entry in oracle["catalog"]},
                  installed_bundle_hashes={entry["name"]: entry["bundle_sha256"] for entry in oracle["catalog"]},
                  input_files_sha256=oracle["input_files_sha256"],
                  command=[agent, *invocation[1:]], isolation="bubblewrap-allowlist",
                  limits={"timeout_seconds": args.timeout,
                          "budget_usd": args.max_budget_usd if agent == "claude" else None},
                  expected_skill=(ROUTING_TASKS[task][0].primary if args.mode == "routing"
                                  else None if args.mode == "baseline" else TASKS[task]),
                  status="blocked", reason=None)
    start = time.monotonic()
    timed_out = False
    stdout_path, stderr_path = run_dir / "stdout.jsonl", run_dir / "stderr.log"
    try:
        if args.mode != "explicit-file":
            try:
                result["native_discovery"] = native_discovery(command, env, run_dir, oracle["catalog"],
                                                               baseline=args.mode == "baseline")
            except (OSError, ValueError, TimeoutError) as exc:
                result["native_discovery"] = {"passed": False, "error_type": type(exc).__name__}
            if not result["native_discovery"]["passed"]:
                result.update(status="blocked", reason="native_discovery_failed",
                              duration_seconds=round(time.monotonic() - start, 3))
                return result
        with stdout_path.open("w") as stdout, stderr_path.open("w") as stderr:
            process = subprocess.Popen(command, env=env, stdin=subprocess.PIPE,
                                       stdout=stdout, stderr=stderr, encoding="utf-8", start_new_session=True)
            try:
                process.communicate((run_dir / "workspace" / "TASK.md").read_text(encoding="utf-8"), timeout=args.timeout)
            except subprocess.TimeoutExpired:
                timed_out = True
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate()
        text = stdout_path.read_text(encoding="utf-8", errors="replace")
        errors = stderr_path.read_text(encoding="utf-8", errors="replace")
        result.update(extract_evidence(agent, text, oracle["entrypoints"]))
        result["exit_code"] = process.returncode
        accepted = assess_task(task, run_dir / "workspace", oracle, result)
        if not timed_out and process.returncode == 0 and accepted:
            result.update(status="passed", reason=None)
        else:
            reason = classify_failure(text + "\n" + errors, timed_out, process.returncode)
            blocked = reason in {"authentication_unavailable", "quota_or_rate_limit", "isolation_unavailable"}
            result.update(status="blocked" if blocked else "failed", reason=reason)
            if "OAuth session expired and could not be refreshed" in text:
                result["blocker_detail"] = "OAuth session expired and could not be refreshed; no model task completed."
        result["transcript_sha256"] = digest(stdout_path)
        result["artifacts"] = {p.name: digest(p) for p in (run_dir / "workspace").iterdir()
                               if p.is_file() and not p.is_symlink() and p.name not in {"TASK.md", "skill-catalog.json"}}
        result["source_retained"] = "solution.py" in result["artifacts"]
        result["source_replay_verified"] = False
    finally:
        # CLI refreshes can rewrite copied credentials; remove entire private state.
        shutil.rmtree(state)
    result["duration_seconds"] = round(time.monotonic() - start, 3)
    print(f"{agent}/{args.mode}/{task}: {result['status']} ({result['reason'] or 'accepted'}); private artifacts: {run_dir}", file=sys.stderr)
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agents", nargs="+", choices=AGENTS, default=["codex"])
    parser.add_argument("--mode", choices=("explicit-file", "native", "routing", "paired"), default="explicit-file",
                        help="routing checks observed reads, paired runs each numerical task with and without project skills")
    parser.add_argument("--skill-source", type=Path, default=ROOT,
                        help="Public skill checkout/snapshot; task protocols still come from this evaluator")
    parser.add_argument("--tasks", nargs="+", metavar="CASE",
                        help="Defaults to all cases in the selected mode. Numerical cases include "
                        + ", ".join(TASKS) + ". Routing accepts -en or -zh after "
                        + ", ".join(ROUTING_CASES))
    parser.add_argument("--python", type=Path, required=True, help="Isolated Python, scientific packages for numeric tasks")
    parser.add_argument("--cli", action="append", default=[], metavar="AGENT=PATH")
    parser.add_argument("--timeout", type=float, default=180)
    parser.add_argument("--max-budget-usd", type=float, default=1.5, help="Per Claude task; Codex uses timeout only")
    parser.add_argument("--seed", type=int, default=20260914)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    tasks = ROUTING_TASKS if args.mode == "routing" else TASKS
    args.tasks = args.tasks or list(tasks)
    if set(args.tasks) - tasks.keys():
        parser.error(f"choose tasks for {args.mode} from {', '.join(tasks)}")
    if args.timeout <= 0 or args.max_budget_usd <= 0:
        parser.error("timeout and budget must be positive")
    args.python = args.python.absolute()
    try:
        runtime = python_runtime(args.python, scientific=args.mode != "routing")
        overrides = dict(value.split("=", 1) for value in args.cli)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    scopes = {"explicit-file": "explicit skill-library selection; not native discovery",
              "native": "native Codex discovery and implicit selection from task-only prompts",
              "routing": "bilingual Codex routing based on observed native reads",
              "paired": "same-input numerical acceptance with and without repository skills"}
    report = {"schema_version": 2,
              "protocol_version": PROTOCOLS[args.mode],
              "recorded_at": datetime.now(timezone.utc).isoformat(),
              "evaluation_mode": args.mode, "selection_tested": False,
              "native_activation_tested": False,
              "scope": scopes[args.mode],
              "runtime": {key: runtime[key] for key in ("python", "libraries")},
              "results": []}
    for agent in args.agents:
        cli = overrides.get(agent) or shutil.which(CLI_NAMES[agent])
        reason = ("cli_missing" if not cli or not Path(cli).is_file() else
                  "adapter_not_implemented" if agent not in SUPPORTED else
                  "native_adapter_not_implemented" if args.mode != "explicit-file" and agent != "codex" else
                  "isolation_unavailable" if not shutil.which("bwrap") else None)
        version = None
        if not reason:
            version_result = subprocess.run([cli, "--version"], capture_output=True, text=True, timeout=15)
            match = re.search(r"\b\d+\.\d+\.\d+(?:[-.][\w.-]+)?", version_result.stdout)
            version = match.group(0) if match else "unknown"
        preceding_blocker = None
        modes = ("native", "baseline") if args.mode == "paired" else (args.mode,)
        for task in args.tasks:
            for mode in modes:
                if reason or preceding_blocker:
                    result = {"agent": agent, "task": task, "status": "not-run",
                              "reason": reason or preceding_blocker["reason"]}
                    if preceding_blocker:
                        result["blocked_by_task"] = preceding_blocker["task"]
                else:
                    run_args = argparse.Namespace(**{**vars(args), "mode": mode})
                    result = run_one(agent, task, Path(cli).absolute(), run_args, runtime)
                    if result["status"] == "blocked":
                        preceding_blocker = result
                result.update(cli_version=version, evaluation_mode=mode)
                report["results"].append(result)
                if mode != "baseline" and result.get("exit_code") == 0 and result.get("reason") != "timeout":
                    report["selection_tested"] = True
                    report["native_activation_tested"] = mode != "explicit-file"
                if mode == "baseline":
                    report.setdefault("comparisons", []).append(compare_pair(*report["results"][-2:]))
                if mode == "routing":
                    report["routing_summary"] = routing_summary(report["results"])
                write_json(args.output, report)
    passed = (all(r["status"] == "passed" for r in report["results"])
              and all(c["comparable"] for c in report.get("comparisons", [])))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
