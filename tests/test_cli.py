"""0.1.1: --vault/--graph 경로 풀이와 init 안내, 예제 위키로 도구 호출."""
import asyncio
import json
import os
from pathlib import Path

import pytest

from llm_wiki_mcp import __version__, server

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "wiki"


def test_version_matches_package():
    assert __version__ == "0.2.0"


def test_tilde_is_expanded(tmp_path, monkeypatch):
    (tmp_path / "wiki").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    wiki, graph = server.resolve_paths("~/wiki", None)
    assert wiki == (tmp_path / "wiki").resolve()
    assert graph == tmp_path.resolve() / "graph.json"


def test_vault_root_from_init_uses_wiki_subfolder(tmp_path, capsys):
    server.init_vault(str(tmp_path))
    out = capsys.readouterr().out
    assert "brainforge-mcp" in out and "llm-wiki-mcp" not in out
    # init 이 안내한 --vault 값을 그대로 써도, 볼트 루트를 써도 같은 위키를 가리킨다.
    hinted = json.loads(out.split('"--vault", ')[1].split("]")[0])
    assert server.resolve_paths(hinted, None)[0] == (tmp_path / "wiki").resolve()
    assert server.resolve_paths(str(tmp_path), None)[0] == (tmp_path / "wiki").resolve()
    # 그래프는 볼트 안(루트)에 생긴다.
    assert server.resolve_paths(str(tmp_path), None)[1] == tmp_path.resolve() / "graph.json"


def test_missing_vault_is_an_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as e:
        server.resolve_paths(None, None)
    assert "--vault" in str(e.value)
    with pytest.raises(SystemExit):
        server.resolve_paths(str(tmp_path / "없음"), None)


def test_graph_option_expanded(tmp_path):
    (tmp_path / "w").mkdir()
    _, graph = server.resolve_paths(str(tmp_path / "w"), str(tmp_path / "g" / "graph.json"))
    assert graph == (tmp_path / "g" / "graph.json").resolve()


def test_tools_on_example_wiki(tmp_path):
    from fastmcp import Client

    server._graph = None
    server._wiki_dir, server._graph_path = server.resolve_paths(str(EXAMPLE), str(tmp_path / "graph.json"))

    async def run():
        async with Client(server.mcp) as c:
            names = {t.name for t in await c.list_tools()}
            assert {"explain_node", "find_path", "causal_chain", "graph_summary", "rebuild_graph"} <= names
            r = await c.call_tool("graph_summary", {})
            # 0.2: 조회 도구는 읽기 전용 — graph.json 은 rebuild_graph 만 쓴다.
            assert not (tmp_path / "graph.json").exists()
            await c.call_tool("rebuild_graph", {})
            return r

    r = asyncio.run(run())
    assert r is not None
    assert (tmp_path / "graph.json").exists()
