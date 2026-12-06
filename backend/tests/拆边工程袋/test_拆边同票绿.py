"""拆边同票绿：求解闭包、装册占用、回滚楔断边同一票。

拆边成功后三面摘要同一、断边条落「断」、楔记「拆边成」，装核对通过；
邻包（包丙→包丁）不动，邻包断边票不得抬本包。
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


def test_拆边后三面同票(client):
    assert client.post("/api/求解一撮", json={"目标包": "包甲"}).json()["ok"]
    assert client.post("/api/落入暂存").json()["ok"]
    assert client.post("/api/推进解包").json()["ok"]
    assert client.post("/api/提交装册").json()["ok"]
    前 = client.get("/api/导出闭包摘要?包号=包甲").json()
    assert 前["同票"] is True
    旧摘 = 前["闭包摘要"]

    r = client.post("/api/拆依赖边", json={"包号": "包甲", "依赖包": "包乙"}).json()
    assert r["ok"], r
    assert r["断边号"].startswith("断-")
    assert r["闭包"] == ["包甲"]
    assert r["闭包摘要"] == r["装册摘要"] != 旧摘

    核 = client.get("/api/同票核?包号=包甲").json()
    assert 核["同票"] is True, 核
    assert 核["断边条有无"] == "有"
    assert 核["闭包摘要"] == 核["装册摘要"] == r["闭包摘要"]

    条 = C.行("断边条")
    assert len(条) == 1
    assert 条[0]["态"] == "断"
    assert 条[0]["闭包摘要"] == 条[0]["装册摘要"] == r["闭包摘要"]
    assert 条[0]["旧闭包摘要"] == 旧摘

    楔 = C.行("回滚楔")
    成 = [w for w in 楔 if w["结果"] == "拆边成"]
    assert 成 and 成[-1]["闭包摘要"] == 成[-1]["装册摘要"] == r["闭包摘要"]
    # 楔只旁听，不另立权威
    assert dep_brk_gate.权威 == "求解簿闭包"

    k = client.get("/api/装核对").json()
    assert k["核对位"] == "通过", k
    assert k["断边号"] == r["断边号"]


def test_同屏断边号与包号(client):
    client.post("/api/求解一撮", json={"目标包": "包甲"})
    client.post("/api/落入暂存")
    client.post("/api/推进解包")
    client.post("/api/提交装册")
    r = client.post("/api/拆依赖边", json={"包号": "包甲", "依赖包": "包乙"}).json()
    assert r["ok"]
    k = client.get("/api/装核对").json()
    assert k["包号"] == "包甲"
    assert k["断边号"] == r["断边号"]


def test_邻包断边票不抬本包(client):
    for 目标 in ("包甲", "包丙"):
        assert client.post("/api/求解一撮", json={"目标包": 目标}).json()["ok"]
        assert client.post("/api/落入暂存").json()["ok"]
        assert client.post("/api/推进解包").json()["ok"]
        assert client.post("/api/提交装册").json()["ok"]

    r = client.post("/api/拆依赖边", json={"包号": "包丙", "依赖包": "包丁"}).json()
    assert r["ok"], r

    # 包甲 本包：装册占用位与求解闭包仍同票，不被邻包断边票抬起
    核甲 = client.get("/api/同票核?包号=包甲").json()
    assert 核甲["断边条有无"] == "无"
    assert 核甲["断边号"] == ""
    assert 核甲["同票"] is True, 核甲

    # 包甲 装册本活行含 包甲、包乙；包丙那条旧闭包行不得把 包丙 算进包甲占位
    占 = 核甲["装册占位"]
    assert "包丙" not in 占 and "包丁" not in 占
    assert len(占) == 2


def test_同包真并发必须失败闭(client):
    装齐(client)
    import 拆边对撞

    出 = 拆边对撞.对撞("包甲", "包乙")
    assert 出["一成一败"], 出
    assert 出["断边条增量"] == 1, 出
    assert 出["回滚楔增量"] == 1, 出
    assert 出["ok"], 出
    败 = 出["败"][0]
    assert 败["错码"] in ("同包拆边忙", "已拆边"), 败
    核 = client.get("/api/同票核?包号=包甲").json()
    assert 核["同票"] is True
    assert 核["断边条有无"] == "有"


def 装齐(client):
    assert client.post("/api/求解一撮", json={"目标包": "包甲"}).json()["ok"]
    assert client.post("/api/落入暂存").json()["ok"]
    assert client.post("/api/推进解包").json()["ok"]
    assert client.post("/api/提交装册").json()["ok"]
