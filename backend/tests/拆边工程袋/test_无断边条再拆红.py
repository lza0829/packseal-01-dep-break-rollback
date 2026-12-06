"""无断边条再拆红：已拆边（断边条「断」在）再拆同一依赖边必须红。

再拆不得把旧断边条顶掉、不得改写闭包；失败整票退回拆前。
"""
from __future__ import annotations

import importlib

import pytest

from app.modules import dep_brk_gate
import conftest as C


@pytest.fixture(autouse=True)
def _重载闸():
    importlib.reload(dep_brk_gate)
    yield


def 装齐并拆(client):
    assert client.post("/api/求解一撮", json={"目标包": "包甲"}).json()["ok"]
    assert client.post("/api/落入暂存").json()["ok"]
    assert client.post("/api/推进解包").json()["ok"]
    assert client.post("/api/提交装册").json()["ok"]
    r = client.post("/api/拆依赖边", json={"包号": "包甲", "依赖包": "包乙"}).json()
    assert r["ok"], r
    return r


def test_已拆再拆红且不动台账(client):
    r = 装齐并拆(client)
    前求解 = C.行("求解簿")
    前册 = C.行("装册本")
    前条 = C.行("断边条")
    前楔 = C.行("回滚楔")

    再 = client.post("/api/拆依赖边", json={"包号": "包甲", "依赖包": "包乙"}).json()
    assert 再["ok"] is False
    assert 再["错码"] == "已拆边"

    # 整票退回拆前：一行不多一行不少
    assert C.行("求解簿") == 前求解
    assert C.行("装册本") == 前册
    assert C.行("断边条") == 前条
    assert C.行("回滚楔") == 前楔
    assert client.get("/api/导出闭包摘要?包号=包甲").json()["闭包摘要"] == r["闭包摘要"]


def test_回翻后可再拆(client):
    r = 装齐并拆(client)
    翻 = client.post("/api/回翻拆边", json={"包号": "包甲", "依赖包": "包乙"}).json()
    assert 翻["ok"], 翻
    assert 翻["闭包"] == ["包甲", "包乙"]
    再 = client.post("/api/拆依赖边", json={"包号": "包甲", "依赖包": "包乙"}).json()
    assert 再["ok"], 再
    assert 再["断边号"] != r["断边号"]
    assert client.get("/api/同票核?包号=包甲").json()["同票"] is True


def test_无断边条纹硬拆也红(client):
    装齐并拆(client)
    # 人为删掉断边条，模拟无条可核
    条 = C.行("断边条")
    con = C.connect()
    for t in 条:
        con.execute("DELETE FROM 断边条 WHERE 断边号=?", (t["断边号"],))
    con.commit()
    con.close()

    核 = client.get("/api/同票核?包号=包甲").json()
    assert 核["同票"] is False

    再 = client.post("/api/拆依赖边", json={"包号": "包甲", "依赖包": "包乙"}).json()
    assert 再["ok"] is False
