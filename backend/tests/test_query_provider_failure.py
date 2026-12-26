from __future__ import annotations

from contextvars import Context
from pathlib import Path
from subprocess import CompletedProcess, TimeoutExpired

import pytest

from curator import db, llm, query


_MESSAGES = [llm.ChatMessage(role="user", content="answer")]


class _JsonResponse:
    status_code = 200
    text = ""

    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self._payload


class _HttpClient:
    def __init__(self, payload: dict) -> None:
        self._response = _JsonResponse(payload)

    def post(self, *args, **kwargs) -> _JsonResponse:
        return self._response

    def close(self) -> None:
        return None


def test_ollama_rejects_blank_non_streaming_output() -> None:
    client = llm.OllamaClient(model="test")
    client._client.close()
    client._client = _HttpClient({"message": {"content": "  "}})  # type: ignore[assignment]

    with pytest.raises(llm.LLMError, match="empty response"):
        client.chat(_MESSAGES)


def test_claude_rejects_blank_non_streaming_output(monkeypatch) -> None:
    class _Result:
        returncode = 0
        stdout = " \n"
        stderr = ""

    monkeypatch.setattr(llm.subprocess, "run", lambda *args, **kwargs: _Result())

    with pytest.raises(llm.ClaudeCodeError, match="no output"):
        llm.ClaudeCodeClient().chat(_MESSAGES)


def test_antigravity_rejects_blank_non_streaming_output(monkeypatch) -> None:
    class _Result:
        returncode = 0
        stdout = " \n"
        stderr = ""

    monkeypatch.setattr(llm.subprocess, "run", lambda *args, **kwargs: _Result())

    with pytest.raises(llm.AntigravityCliError, match="no output"):
        llm.AntigravityCliClient().chat(_MESSAGES)


def test_codex_rejects_blank_non_streaming_output(monkeypatch) -> None:
    class _Result:
        returncode = 0
        stdout = " \n"
        stderr = ""

    monkeypatch.setattr(llm.subprocess, "run", lambda *args, **kwargs: _Result())

    with pytest.raises(llm.CodexCliError, match="no output"):
        llm.CodexCliClient().chat(_MESSAGES)


def test_deepseek_rejects_blank_non_streaming_output() -> None:
    client = llm.DeepSeekApiClient(api_key="test")
    client._client.close()
    client._client = _HttpClient(  # type: ignore[assignment]
        {"choices": [{"message": {"content": " \n"}}]}
    )

    with pytest.raises(llm.DeepSeekApiError, match="empty response"):
        client.chat(_MESSAGES)


def test_codex_nonzero_exit_rejects_valid_looking_output(
    monkeypatch,
) -> None:
    def fake_run(cmd, **kwargs):
        output_path = Path(cmd[cmd.index("--output-last-message") + 1])
        output_path.write_text("partial but valid-looking answer", encoding="utf-8")

        class _Result:
            returncode = 7
            stdout = ""
            stderr = "provider failed"

        return _Result()

    monkeypatch.setattr(llm.subprocess, "run", fake_run)

    with pytest.raises(llm.CodexCliError, match="exited 7"):
        llm.CodexCliClient().chat(_MESSAGES)


@pytest.fixture
def query_db(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "state.sqlite"
    db.init_db(path)
    monkeypatch.setattr(llm, "_repo_cache_dir", lambda *parts: tmp_path)
    return path


def test_codex_query_launch_covers_failover_and_repair_only(query_db, monkeypatch) -> None:
    class _Offline:
        model = "offline"

        def chat(self, *args, **kwargs):
            raise llm.LLMError("unavailable")

    client = llm.CodexCliClient(model="selected", effort="medium")
    chain = llm.FailoverClient([_Offline(), client], probe_interval=0)
    queries, answers = [], []

    def run(cmd, *, input, **kwargs):
        if "User: answer" in input:
            answers.append(cmd)
            return CompletedProcess(cmd, 0, "answer", "")
        queries.append((cmd, input))
        # Simulate a second request sharing the client while this one is active.
        if len(queries) == 1:
            Context().run(client.chat, _MESSAGES)
            return CompletedProcess(cmd, 0, "invalid JSON", "")
        return CompletedProcess(cmd, 0, '{"search_query":"Plücker","intent":"discovery"}', "")

    monkeypatch.setattr(llm.subprocess, "run", run)
    result = query.derive_search_query(query_db, chain, "Plücker의 연결은?")
    assert (result.status, result.search_query, result.intent) == ("derived", "Plücker", "discovery")
    assert client.chat(_MESSAGES) == "answer"
    assert len(answers) == len(queries) == 2
    assert all("--ephemeral" not in cmd and "--disable" not in cmd for cmd in answers)
    for cmd, prompt in queries:
        assert cmd[1:5] == ["--profile", "incurator", "-c", "project_doc_max_bytes=0"]
        assert "model_reasoning_effort=medium" in cmd
        assert cmd[cmd.index("-m") + 1] == "selected"
        assert cmd[cmd.index("--sandbox") + 1] == "read-only"
        assert "--ephemeral" in cmd and cmd[-1] == "-"
        assert {cmd[i + 1] for i, flag in enumerate(cmd) if flag == "--disable"} == {
            "apps", "plugins", "shell_tool", "shell_snapshot",
        }
        assert "Plücker의 연결은?" in prompt
    assert "failed validation" in queries[1][1]
    with db.connect(query_db) as conn:
        row = conn.execute("SELECT prompt_version, model_provider, model_name, validator_status FROM prompt_runs").fetchone()
    assert tuple(row) == ("v2", "codex-cli", "selected", "repaired")


@pytest.mark.parametrize(("code", "error"), [
    (2, "error: unexpected argument '--ephemeral' found\n\nUsage: codex exec [OPTIONS] [PROMPT]"),
    (2, "error: unexpected argument '--disable' found"),
    (1, "Error: Unknown feature flag: shell_snapshot\n"),
])
def test_codex_query_retries_only_unsupported_launch_options(query_db, monkeypatch, code, error) -> None:
    calls = []

    def run(cmd, *, input, **kwargs):
        calls.append((cmd, input))
        if len(calls) == 1:
            return CompletedProcess(cmd, code, "", error)
        return CompletedProcess(cmd, 0, '{"is_knowledge_question":false}', "")

    monkeypatch.setattr(llm.subprocess, "run", run)
    result = query.derive_search_query(query_db, llm.CodexCliClient(), "rewrite this")
    assert result.status == "derived" and result.is_knowledge_question is False
    assert len(calls) == 2 and calls[0][1] == calls[1][1]
    assert "--ephemeral" in calls[0][0]
    assert "--ephemeral" not in calls[1][0] and "--disable" not in calls[1][0]


@pytest.mark.parametrize("failure", ["missing", "timeout", "quota", "other_flag", "mixed", "partial", "stdout"])
def test_codex_query_never_replays_provider_failures(query_db, monkeypatch, failure) -> None:
    commands = []

    def run(cmd, **kwargs):
        commands.append(cmd)
        if len(commands) > 1:
            return CompletedProcess(cmd, 0, "answer", "")
        if failure == "missing":
            raise FileNotFoundError()
        if failure == "timeout":
            raise TimeoutExpired(cmd, 900)
        if failure == "quota":
            return CompletedProcess(cmd, 1, "", "quota exceeded")
        if failure == "other_flag":
            return CompletedProcess(cmd, 1, "", "Error: Unknown feature flag: unrelated")
        if failure == "mixed":
            return CompletedProcess(cmd, 2, "", "error: unexpected argument '--disable' found\nprovider failed")
        if failure == "partial":
            Path(cmd[cmd.index("--output-last-message") + 1]).write_text("partial")
        return CompletedProcess(cmd, 1, "partial" if failure == "stdout" else "", "Error: Unknown feature flag: apps")

    monkeypatch.setattr(llm.subprocess, "run", run)
    client = llm.CodexCliClient()
    assert query.derive_search_query(query_db, client, "기하학").status == "fallback"
    assert client.chat(_MESSAGES) == "answer"
    assert len(commands) == 2 and "--ephemeral" in commands[0] and "--ephemeral" not in commands[1]


class _SuccessfulProvider:
    model = "fallback"

    def __init__(self) -> None:
        self.calls = 0

    def chat(self, *args, **kwargs) -> str:
        self.calls += 1
        return "fallback answer"

    def close(self) -> None:
        return None


@pytest.mark.parametrize(
    "error",
    [
        llm.LLMError("base"),
        llm.OllamaNotRunning("ollama down"),
        llm.ModelNotFound("model missing"),
        llm.ClaudeCodeError("claude down"),
        llm.AntigravityCliError("antigravity down"),
        llm.CodexCliError("codex down"),
        llm.DeepSeekApiError("deepseek down"),
    ],
    ids=[
        "llm",
        "ollama",
        "model",
        "claude",
        "antigravity",
        "codex",
        "deepseek",
    ],
)
def test_failover_handles_every_llm_error_subtype(error: llm.LLMError) -> None:
    class _FailingProvider:
        model = "primary"

        def chat(self, *args, **kwargs) -> str:
            raise error

        def close(self) -> None:
            return None

    fallback = _SuccessfulProvider()
    client = llm.FailoverClient(
        [_FailingProvider(), fallback],
        probe_interval=0,
    )

    assert client.chat(_MESSAGES) == "fallback answer"
    assert fallback.calls == 1
    assert client.active_idx == 1


def test_all_provider_failure_preserves_labelled_attempt_order() -> None:
    class _PrimaryProvider:
        model = "primary"

        def chat(self, *args, **kwargs) -> str:
            raise llm.CodexCliError("primary quota")

        def close(self) -> None:
            return None

    class _FallbackProvider:
        model = "fallback"

        def chat(self, *args, **kwargs) -> str:
            raise llm.AntigravityCliError("fallback capacity")

        def close(self) -> None:
            return None

    client = llm.FailoverClient(
        [_PrimaryProvider(), _FallbackProvider()],
        probe_interval=0,
    )

    with pytest.raises(llm.LLMError) as exc_info:
        client.chat(_MESSAGES)

    message = str(exc_info.value)
    assert message.index("_PrimaryProvider: primary quota") < message.index(
        "_FallbackProvider: fallback capacity"
    )
    assert isinstance(exc_info.value.__cause__, llm.AntigravityCliError)
