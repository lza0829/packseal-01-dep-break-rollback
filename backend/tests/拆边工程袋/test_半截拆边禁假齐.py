"""半截拆边禁假齐：求解簿已少边、装册本仍挂旧闭包活行、断边条栏空。

只亮一侧（求解簿）即错；装核对不得给通过。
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


def test_半截拆边不得假齐(满装, client):
    torn = C.读夹具("dep_brk_torn.json")
    旧摘 = torn["拆边"]["前提闭包摘要"]
    新摘 = torn["拆边"]["之后闭包摘要"]
    # 装册本仍旧闭包活行
    for r in C.行("装册本"):
        con = C.connect()
        con.execute("UPDATE 装册本 SET 闭包摘要=? WHERE 册行号=?", (旧摘, r["册行号"]))
        con.commit()
        con.close()
    # 求解簿已被单侧改写为拆后闭包，断边条栏空
    con = C.connect()
    con.execute("UPDATE 求解簿 SET 闭包摘要=?", (新摘,))
    con.commit()
    con.close()

    k = client.get("/api/装核对").json()
    assert k["核对位"] == "未齐", k
    assert k["同票"] is False
    assert k["同票原因"] == "半截拆边"
    assert k["断边条有无"] == "无"
    assert k["闭包摘要"] != k["装册摘要"]


def test_半截拆边取核单包也红(满装, client):
    torn = C.读夹具("dep_brk_torn.json")
    con = C.connect()
    con.execute("UPDATE 求解簿 SET 闭包摘要=?", (torn["拆边"]["之后闭包摘要"],))
    con.commit()
    con.close()
    k = client.get("/api/同票核?包号=包甲").json()
    assert k["同票"] is False
    assert "旧闭包活行" in k["原因"] or k["原因"] == "半截拆边"


def test_夹具半截态灌库即不齐(满装, client):
    torn = C.读夹具("dep_brk_torn.json")
    con = C.connect()
    con.execute("UPDATE 求解簿 SET 闭包摘要=?", (torn["求解簿"][0]["闭包摘要"],))
    for r in torn["装册本"]:
        con.execute("UPDATE 装册本 SET 闭包摘要=? WHERE 册行号=?", (r["闭包摘要"], r["册行号"]))
    con.commit()
    con.close()
    assert client.get("/api/装核对").json()["核对位"] == "未齐"


def test_拆边写中断整票退回拆前(满装, client):
    """seed 拆边写中断：路由半写后崩，求解簿与装册本都不得留半截。"""
    C.元写("拆边写中断", "1")
    前求解 = C.行("求解簿")
    前册 = C.行("装册本")
    前账 = C.行("文件账")
    前条 = C.行("断边条")
    前楔 = C.行("回滚楔")

    r = client.post("/api/拆依赖边", json={"包号": "包甲", "依赖包": "包乙"}).json()
    assert r["ok"] is False
    assert r["错码"] == "拆边写中断"
    assert C.行("求解簿") == 前求解
    assert C.行("装册本") == 前册
    assert C.行("文件账") == 前账
    assert C.行("断边条") == 前条
    assert C.行("回滚楔") == 前楔
    assert client.get("/api/装核对").json()["核对位"] == "通过"

    C.元写("拆边写中断", "0")
    r2 = client.post("/api/拆依赖边", json={"包号": "包甲", "依赖包": "包乙"}).json()
    assert r2["ok"], r2
    assert client.get("/api/装核对").json()["核对位"] == "通过"


def test_拉起后禁假齐(满装):
    """拉起（服务重启动跑 seed）不得把半截拆边台面洗成齐，也不得清断边条。"""
    torn = C.读夹具("dep_brk_torn.json")
    旧摘 = torn["拆边"]["前提闭包摘要"]
    新摘 = torn["拆边"]["之后闭包摘要"]
    con = C.connect()
    con.execute("UPDATE 求解簿 SET 闭包摘要=?", (新摘,))
    con.execute("UPDATE 装册本 SET 态='活'")
    con.execute("UPDATE 装册本 SET 闭包摘要=?", (旧摘,))
    con.commit()
    con.close()
    C.断边条插("断-9000", "包甲", "包乙", 旧摘, 新摘, "残")
    con = C.connect()
    con.execute("UPDATE 元 SET 值='1' WHERE 键='半截拆边'")
    con.commit()
    con.close()

    # 新 TestClient 触发 startup → seed.初始化库，相当于拉起
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as 新client:
        k = 新client.get("/api/装核对").json()
        assert k["核对位"] == "未齐", k
        assert k["同票"] is False
        assert 新client.get("/api/情概况").json()["半截拆边"] is True
        assert len(C.行("断边条")) == 1

        清 = 新client.post("/api/清断边残").json()
        assert 清["ok"] and 清["清残"] == 1

