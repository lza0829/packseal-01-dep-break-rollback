from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[2]
FIX = BACKEND.parent / "fixtures"
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND.parent / "scripts"))

from app.main import app  # noqa: E402
from app.db import connect  # noqa: E402


@pytest.fixture()
def client():
    with TestClient(app) as c:
        c.post("/api/清场归零")
        yield c


@pytest.fixture()
def 满装(client):
    """清场后把 包甲→包乙 整链装齐，返回 client。"""
    assert client.post("/api/求解一撮", json={"目标包": "包甲"}).json()["ok"]
    assert client.post("/api/落入暂存").json()["ok"]
    assert client.post("/api/推进解包").json()["ok"]
    r = client.post("/api/提交装册").json()
    assert r["ok"]
    return client


def 元写(键: str, 值: str) -> None:
    con = connect()
    con.execute(
        "INSERT INTO 元(键,值) VALUES(?,?) ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (键, 值),
    )
    con.commit()
    con.close()


def 断边条插(断边号: str, 包号: str, 依赖包: str, 旧摘: str, 新摘: str, 态: str) -> None:
    con = connect()
    con.execute(
        "INSERT INTO 断边条(断边号,包号,依赖包,旧闭包摘要,闭包摘要,装册摘要,态,时) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (断边号, 包号, 依赖包, 旧摘, 新摘, 新摘, 态, "2026-12-06T00:00:00"),
    )
    con.commit()
    con.close()


def 行(表: str) -> list[dict]:
    con = connect()
    出 = [dict(r) for r in con.execute(f"SELECT * FROM {表} ORDER BY 1").fetchall()]
    con.close()
    return 出


def 摘要(包们) -> str:
    import importlib

    from app.modules import dep_brk_gate

    importlib.reload(dep_brk_gate)
    return dep_brk_gate.闭包摘要(包们)


def 读夹具(名: str) -> dict:
    return json.loads((FIX / 名).read_text(encoding="utf-8"))
