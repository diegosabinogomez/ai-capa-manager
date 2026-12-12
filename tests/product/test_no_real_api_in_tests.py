"""Key test (spec 2026-11-19-agent-entry-point): scripts/check makes no real API call.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import ast
import hashlib
import os
import socket
from dataclasses import replace
from pathlib import Path

import pytest

from capa.agent_config import AgentConfig
from capa.fake_agent import FakeBackend

PROMPT = "You are a test agent.\n"
CONFIG = AgentConfig(
    name="triage",
    model_id="claude-opus-5-5",
    prompt_version="1",
    prompt_sha256=hashlib.sha256(PROMPT.encode("utf-8")).hexdigest(),
    max_tokens=1024,
    prompt_text=PROMPT,
)
FORBIDDEN_MODULES = {
    "aiohttp", "anthropic", "ftplib", "http", "httpx", "multiprocessing", "requests",
    "smtplib", "socket", "ssl", "subprocess", "urllib", "urllib3",
}
FORBIDDEN_OS_CALLS = {"system", "popen", "fork", "forkpty"}
FORBIDDEN_OS_PREFIXES = ("exec", "spawn", "posix_spawn")


@pytest.mark.harness
def test_network_is_blocked_in_tests():
    with pytest.raises(RuntimeError, match="network disabled in tests"):
        socket.create_connection(("127.0.0.1", 9), timeout=1)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        with pytest.raises(RuntimeError, match="network disabled in tests"):
            sock.connect(("127.0.0.1", 9))
        with pytest.raises(RuntimeError, match="network disabled in tests"):
            sock.connect_ex(("127.0.0.1", 9))


@pytest.mark.harness
def test_no_api_credentials_in_tests():
    assert "ANTHROPIC_API_KEY" not in os.environ
    assert "ANTHROPIC_AUTH_TOKEN" not in os.environ


@pytest.mark.harness
def test_product_code_has_no_network_or_process_launch():
    paths = sorted(Path("capa").rglob("*.py"))
    assert Path("capa/agent_runner.py") in paths and Path("capa/fake_agent.py") in paths
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            if isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
                if node.module == "os":
                    names += [f"os.{alias.name}" for alias in node.names]
            for name in names:
                assert name.split(".")[0] not in FORBIDDEN_MODULES, f"{path}: imports {name}"
                if name.startswith("os."):
                    attr = name.split(".", 1)[1]
                    assert attr not in FORBIDDEN_OS_CALLS and not attr.startswith(FORBIDDEN_OS_PREFIXES), f"{path}: {name}"
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "os":
                assert node.attr not in FORBIDDEN_OS_CALLS and not node.attr.startswith(FORBIDDEN_OS_PREFIXES), f"{path}: os.{node.attr}"
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"__import__", "exec", "eval"}, f"{path}: {node.func.id}()"
            if isinstance(node, ast.Attribute) and node.attr == "import_module":
                raise AssertionError(f"{path}: dynamic import")


@pytest.mark.harness
def test_fake_backend_answers_only_what_it_was_given():
    backend = FakeBackend({"triage": '{"proposal": "capa"}'})
    assert backend.complete(CONFIG, "{}") == '{"proposal": "capa"}'
    assert backend.complete(CONFIG, '{"x": 1}') == '{"proposal": "capa"}'
    assert backend.calls == [(CONFIG, "{}"), (CONFIG, '{"x": 1}')]
    other = replace(CONFIG, name="review")
    with pytest.raises(LookupError):
        backend.complete(other, "{}")
    assert backend.calls[-1] == (other, "{}")
    failing = FakeBackend({"triage": TimeoutError("slow")})
    with pytest.raises(TimeoutError):
        failing.complete(CONFIG, "{}")
