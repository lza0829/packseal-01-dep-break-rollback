"""拆边对撞：真双线程同包并发拆边，必须恰好一成一败（失败闭）。

用法：python -I scripts/拆边对撞.py [包号] [依赖包]
退出码 0 = 一成一败且台账只落一票；1 = 出现双成/双败/台账串票。
"""
from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))

from app.db import connect, rows  # noqa: E402
from app.modules import dep_brk_gate  # noqa: E402


def _行(表: str) -> list[dict]:
    con = connect()
    try:
        return rows(con, f"SELECT * FROM {表} ORDER BY 1")
    finally:
        con.close()


def 对撞(包号: str = "包甲", 依赖包: str = "包乙") -> dict:
    if not dep_brk_gate.清拆边锁(包号):
        pass
    前条 = len(_行("断边条"))
    前楔 = len(_行("回滚楔"))
    出: list[dict] = []
    闸 = threading.Barrier(2)

    def 跑() -> None:
        闸.wait()
        出.append(dep_brk_gate.拆依赖边(包号, 依赖包))

    ts = [threading.Thread(target=跑, name=f"拆边-{i}", daemon=True) for i in (1, 2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(30)

    成 = [r for r in 出 if r.get("ok")]
    败 = [r for r in 出 if not r.get("ok")]
    后条 = len(_行("断边条"))
    后楔 = len(_行("回滚楔"))
    单票 = 后条 - 前条 == 1 and 后楔 - 前楔 == 1
    一成一败 = len(成) == 1 and len(败) == 1
    核 = dep_brk_gate.同票核(包号)
    只一票 = 核["同票"] and 核["断边条有无"] == "有"
    过 = 一成一败 and 单票 and 只一票
    return {
        "ok": 过,
        "一成一败": 一成一败,
        "成": 成,
        "败": 败,
        "断边条增量": 后条 - 前条,
        "回滚楔增量": 后楔 - 前楔,
        "同票核": 核,
    }


def 主(argv: list[str]) -> int:
    import argparse

    p = argparse.ArgumentParser(description="同包双线程拆边对撞（会写库）")
    p.add_argument("包号", nargs="?", default="包甲")
    p.add_argument("依赖包", nargs="?", default="包乙")
    p.add_argument("--许写", action="store_true", help="允许真实并发拆边改动库")
    a = p.parse_args(argv)
    if not a.许写:
        print(json.dumps({"ok": False, "错码": "拒写", "细": "对撞会写库；加 --许写 才跑"}, ensure_ascii=False))
        return 2
    出 = 对撞(a.包号, a.依赖包)
    print(json.dumps(出, ensure_ascii=False, indent=2))
    return 0 if 出["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(主(sys.argv[1:]))
