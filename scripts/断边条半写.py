"""断边条半写：模拟拆边落库中途崩，只落半截断边条（态=残），求解与装册不改。

只读代理：python -I scripts/断边条半写.py 核 包甲 / 导出 包甲
会写动作（半写/清残/再拆）需显式 --许写，避免误碰真库。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from app.db import connect  # noqa: E402
from app.modules import dep_brk_gate  # noqa: E402


def _时() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def 半写(包号: str, 依赖包: str, 态: str = "残") -> dict:
    """只落半截断边条，不改求解簿、不改装册本、不落楔。"""
    con = connect()
    断边号 = ""
    try:
        q = con.execute(
            "SELECT 求解号, 闭包摘要 FROM 求解簿 WHERE 目标包=? AND 态='齐' "
            "ORDER BY 求解号 DESC LIMIT 1",
            (包号,),
        ).fetchone()
        if not q:
            return {"ok": False, "错码": "无齐求解", "包号": 包号}
        当前 = dep_brk_gate.当前闭包(con, 包号)
        新 = [p for p in 当前 if p != 依赖包]
        if 依赖包 not in 当前 or len(新) == len(当前):
            return {"ok": False, "错码": "无此依赖边", "包号": 包号}
        n = int(con.execute("SELECT 值 FROM 元 WHERE 键='序号'").fetchone()["值"]) + 1
        断边号 = dep_brk_gate.断边号前缀(n)
        con.execute("UPDATE 元 SET 值=? WHERE 键='序号'", (str(n),))
        con.execute(
            "INSERT INTO 断边条(断边号,包号,依赖包,旧闭包摘要,闭包摘要,装册摘要,态,时) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (
                断边号,
                包号,
                依赖包,
                q["闭包摘要"],
                dep_brk_gate.闭包摘要(新),
                q["闭包摘要"],
                态,
                _时(),
            ),
        )
        con.commit()
    finally:
        con.close()
    return {"ok": True, "包号": 包号, "断边号": 断边号, "态": 态}


def 清残() -> dict:
    return dep_brk_gate.清断边残()


def 导出(包号: str = "") -> dict:
    return dep_brk_gate.导出闭包摘要(包号 or None)


def 主(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description="断边条半写/清残（只读代理默认开）")
    p.add_argument("动作", choices=["半写", "清残", "再拆", "导出", "核"])
    p.add_argument("包号", nargs="?", default="包甲")
    p.add_argument("依赖包", nargs="?", default="包乙")
    p.add_argument("--态", default="残")
    p.add_argument("--许写", action="store_true", help="允许半写/清残/再拆改动库")
    a = p.parse_args(argv)
    写动作 = {"半写", "清残", "再拆"}
    if a.动作 in 写动作 and not a.许写:
        print(json.dumps({"ok": False, "错码": "拒写", "细": "只读代理；加 --许写 才动库"}, ensure_ascii=False))
        return 2
    if a.动作 == "半写":
        出 = 半写(a.包号, a.依赖包, a.态)
    elif a.动作 == "清残":
        出 = 清残()
    elif a.动作 == "再拆":
        出 = dep_brk_gate.拆依赖边(a.包号, a.依赖包)
    elif a.动作 == "导出":
        出 = 导出(a.包号)
    else:
        出 = dep_brk_gate.同票核(a.包号)
    print(json.dumps(出, ensure_ascii=False, indent=2))
    return 0 if 出.get("ok", 出.get("同票", True)) else 1


if __name__ == "__main__":
    raise SystemExit(主(sys.argv[1:]))
