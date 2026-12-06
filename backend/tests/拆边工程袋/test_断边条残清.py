"""断边条残清：半写的断边条残行在时，禁再拆；清残后同票可再拆。

残行不动求解与装册；清残只删残行，断边条由「残」归「无」。
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

from app.modules import dep_brk_gate
import conftest as C

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))


@pytest.fixture(autouse=True)
def _重载闸():
    importlib.reload(dep_brk_gate)
    yield


def 装齐(client, 目标="包甲"):
    assert client.post("/api/求解一撮", json={"目标包": 目标}).json()["ok"]
    assert client.post("/api/落入暂存").json()["ok"]
    assert client.post("/api/推进解包").json()["ok"]
    assert client.post("/api/提交装册").json()["ok"]


def test_残行在禁再拆_清残后可拆(client):
    装齐(client)
    旧摘 = client.get("/api/导出闭包摘要?包号=包甲").json()["闭包摘要"]

    import 断边条半写

    r = 断边条半写.半写("包甲", "包乙", 态="残")
    assert r["ok"] and r["断边号"].startswith("断-")

    核 = client.get("/api/同票核?包号=包甲").json()
    assert 核["同票"] is False
    assert 核["原因"] == "断边条残"

    拆 = client.post("/api/拆依赖边", json={"包号": "包甲", "依赖包": "包乙"}).json()
    assert 拆["ok"] is False
    assert 拆["错码"] == "断边条残"

    # 求解簿与装册本未被残行带动
    assert client.get("/api/导出闭包摘要?包号=包甲").json()["闭包摘要"] == 旧摘
    assert all(r["闭包摘要"] == 旧摘 for r in C.行("装册本"))

    清 = client.post("/api/清断边残").json()
    assert 清["ok"] and 清["清残"] >= 1
    assert C.行("断边条") == []

    核2 = client.get("/api/同票核?包号=包甲").json()
    assert 核2["同票"] is True, 核2

    再拆 = client.post("/api/拆依赖边", json={"包号": "包甲", "依赖包": "包乙"}).json()
    assert 再拆["ok"], 再拆
    assert 再拆["闭包"] == ["包甲"]


def test_半写脚本清残再拆(client):
    装齐(client)
    import 断边条半写

    断边条半写.半写("包甲", "包乙", 态="残")
    清 = 断边条半写.清残()
    assert 清["清残"] >= 1
    assert C.行("断边条") == []
    再拆 = client.post("/api/拆依赖边", json={"包号": "包甲", "依赖包": "包乙"}).json()
    assert 再拆["ok"]


def test_清残不碰求解装册(client):
    装齐(client)
    前求解 = C.行("求解簿")
    前册 = C.行("装册本")
    前账 = C.行("文件账")
    import 断边条半写

    断边条半写.半写("包甲", "包乙", 态="残")
    client.post("/api/清断边残")
    assert C.行("求解簿") == 前求解
    assert C.行("装册本") == 前册
    assert C.行("文件账") == 前账
