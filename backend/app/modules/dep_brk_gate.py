"""依赖边断裂回滚闸。

同票权威钉在「求解簿闭包」：求解簿最新齐求解行的闭包摘要为家。
装册本占用位、回滚楔断边只作听票，不得另立权威，也不得双写。
三面（求解闭包、装册占用、回滚楔断边）同票才可核；只亮一侧即错。

断边号前缀「断-」，与包号同屏；断边条先落，拆边回滚挂在其后。
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from contextlib import contextmanager

from app.db import DATA, connect, rows

权威 = "求解簿闭包"
断边前缀 = "断-"
拆边锁目录名 = "拆边锁"

_包锁: dict[str, threading.RLock] = {}
_锁总 = threading.Lock()
_持锁 = threading.local()


class 拆边错(Exception):
    def __init__(self, 错码: str, 细: str = ""):
        super().__init__(错码)
        self.错码 = 错码
        self.细 = 细


def _时() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _序号(con, prefix: str) -> str:
    n = int(con.execute("SELECT 值 FROM 元 WHERE 键='序号'").fetchone()["值"]) + 1
    con.execute("UPDATE 元 SET 值=? WHERE 键='序号'", (str(n),))
    return f"{prefix}{n:04d}"


def _摘要(包们) -> str:
    """闭包摘要与装册摘要同一算法，两侧可直接对账。"""
    有序 = sorted({str(x) for x in 包们})
    return hashlib.sha256("|".join(有序).encode("utf-8")).hexdigest()[:16]


def 闭包摘要(包们) -> str:
    return _摘要(包们)


def 装册摘要(包号们) -> str:
    return _摘要(包号们)


def 断边号前缀(序号: int) -> str:
    return f"{断边前缀}{序号:04d}"


def _读元(con, 键: str, 缺省: str = "") -> str:
    r = con.execute("SELECT 值 FROM 元 WHERE 键=?", (键,)).fetchone()
    return r["值"] if r else 缺省


def _预置(con) -> dict:
    return {p["包号"]: p for p in json.loads(_读元(con, "预置包", "[]"))}


def _求解行(con, 包号: str):
    return con.execute(
        "SELECT * FROM 求解簿 WHERE 目标包=? AND 态='齐' ORDER BY 求解号 DESC LIMIT 1",
        (包号,),
    ).fetchone()


def _断票(con, 包号: str) -> list[dict]:
    return rows(
        con,
        "SELECT * FROM 断边条 WHERE 包号=? ORDER BY 断边号 DESC",
        (包号,),
    )


def _有效断票(con, 包号: str) -> list[dict]:
    return [t for t in _断票(con, 包号) if t["态"] == "断"]


def _边已断(con, 包号: str, 依赖包: str, 忽略断边号: str = "") -> bool:
    for t in _有效断票(con, 包号):
        if t["依赖包"] == 依赖包 and t["断边号"] != 忽略断边号:
            return True
    return False


def 当前闭包(con, 目标包: str, 忽略断边号: str = "") -> list[str]:
    """按预置图求闭包，态=断 的断边条切断对应依赖边；态=翻 视为已复原。"""
    预 = _预置(con)
    if 目标包 not in 预:
        return []
    见, 栈 = [], [目标包]
    while 栈:
        cur = 栈.pop()
        if cur in 见:
            continue
        见.append(cur)
        for d in 预[cur].get("依赖", []):
            if _边已断(con, cur, d, 忽略断边号):
                continue
            栈.append(d)
    return 见


def _装册活包(con) -> list[str]:
    return [r["包号"] for r in rows(con, "SELECT 包号 FROM 装册本 WHERE 态='活'")]


def _活摘们(con) -> set[str]:
    """所有「当前齐求解」的闭包摘要：活行打戳只有落在这里才算有主。"""
    出 = set()
    for q in rows(con, "SELECT 求解号, 目标包, 闭包摘要 FROM 求解簿 WHERE 态='齐'"):
        if q["闭包摘要"] and q["闭包摘要"] == _摘要(当前闭包(con, q["目标包"])):
            出.add(q["闭包摘要"])
    return 出


def _孤儿活行(con, 当前闭包: list[str]) -> list[str]:
    """本包闭包内的活行，打戳对不上任何当前求解闭包 → 断边后没卸干净的旧闭包活行。

    只看本包闭包内的包号；邻包自己的活行与断边票一律不进本包的账。
    """
    在 = set(当前闭包)
    有主 = _活摘们(con)
    return sorted(
        {
            r["包号"]
            for r in rows(con, "SELECT 包号, 闭包摘要 FROM 装册本 WHERE 态='活'")
            if r["包号"] in 在 and r["闭包摘要"] not in 有主
        }
    )


def _装册占位(con, 求解摘: str, 当前闭包: list[str]) -> tuple[str, list[str], list[str]]:
    """装册占用位按闭包摘要归属：只认摘要与求解闭包同主的活行。

    只看本包当前闭包内的行；邻包行（别的目标包占的册）不是本包的旧闭包。
    返回 (装册摘要, 本包占位包号, 本包旧摘要活行包号)。旧摘要活行意味着
    装册本仍挂旧闭包，只有一侧改了，即半截拆边。
    """
    在 = set(当前闭包)
    活 = rows(con, "SELECT 册行号, 包号, 闭包摘要 FROM 装册本 WHERE 态='活'")
    占 = sorted({r["包号"] for r in 活 if r["包号"] in 在 and 求解摘 and r["闭包摘要"] == 求解摘})
    旧 = sorted({r["包号"] for r in 活 if r["包号"] in 在 and 求解摘 and r["闭包摘要"] != 求解摘})
    return _摘要(占), 占, 旧


def _开写(con):
    con.isolation_level = None
    con.execute("BEGIN IMMEDIATE")


@contextmanager
def 包闸(包号: str):
    """同包真并发必须失败闭：进程内 RLock + 跨进程独占锁文件，均不等待。"""
    深度 = getattr(_持锁, "深度", 0)
    if 深度:
        _持锁.深度 = 深度 + 1
        try:
            yield
        finally:
            _持锁.深度 = 深度
        return
    with _锁总:
        锁 = _包锁.setdefault(包号, threading.RLock())
    if not 锁.acquire(blocking=False):
        raise 拆边错("同包拆边忙", f"包 {包号} 正有拆边在途")
    锁文件 = None
    try:
        目录 = DATA / 拆边锁目录名
        目录.mkdir(parents=True, exist_ok=True)
        路径 = 目录 / f"{包号}.lock"
        try:
            句柄 = os.open(str(路径), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise 拆边错("同包拆边忙", f"包 {包号} 正有拆边在途")
        else:
            os.write(句柄, f"{os.getpid()}:{time.time():.0f}".encode("utf-8"))
            os.close(句柄)
            锁文件 = 路径
        _持锁.深度 = 1
        try:
            yield
        finally:
            _持锁.深度 = 0
    finally:
        if 锁文件 is not None:
            try:
                os.unlink(锁文件)
            except FileNotFoundError:
                pass
        锁.release()


def 清拆边锁(包号: str | None = None) -> int:
    """清掉宕机遗留的拆边锁；不碰求解与装册。"""
    目录 = DATA / 拆边锁目录名
    if not 目录.exists():
        return 0
    n = 0
    for p in 目录.glob("*.lock"):
        if 包号 and p.stem != 包号:
            continue
        try:
            p.unlink()
            n += 1
        except FileNotFoundError:
            pass
    return n


def _改写装册(con, 旧闭包: list[str], 新闭包: list[str], 新摘要: str) -> None:
    """只动本包闭包内的行；邻包行一概不碰，邻包断边票不得抬本包。"""
    旧 = set(旧闭包)
    新 = set(新闭包)
    范围 = 旧 | 新
    for 表, 键, 卸态, 挂态 in (
        ("装册本", "册行号", "卸", "活"),
        ("文件账", "账行号", "撤", "挂"),
        ("暂存匣", "件号", "退", "在"),
        ("解包阶", "阶号", "退", "齐"),
    ):
        for r in rows(con, f"SELECT {键}, 包号 FROM {表}"):
            if r["包号"] not in 范围:
                continue
            if r["包号"] in 新:
                if 表 == "装册本":
                    con.execute(
                        f"UPDATE {表} SET 态=?, 闭包摘要=? WHERE {键}=?",
                        (挂态, 新摘要, r[键]),
                    )
                else:
                    con.execute(f"UPDATE {表} SET 态=? WHERE {键}=?", (挂态, r[键]))
            else:
                con.execute(f"UPDATE {表} SET 态=? WHERE {键}=?", (卸态, r[键]))


def _核一包(con, 包号: str) -> dict:
    q = _求解行(con, 包号)
    当前 = 当前闭包(con, 包号)
    derived = _摘要(当前)
    求解摘 = q["闭包摘要"] if q else ""
    装摘, 占位包, 旧闭包包 = _装册占位(con, 求解摘, 当前)
    孤儿 = _孤儿活行(con, 当前)
    票们 = _断票(con, 包号)
    票 = 票们[0] if 票们 else None
    残余 = [t for t in 票们 if t["态"] == "残"]

    原因 = ""
    if not q:
        原因 = "无齐求解"
    elif 求解摘 != derived:
        原因 = "半截拆边"
    elif 旧闭包包:
        原因 = "半截拆边"
    elif 孤儿:
        原因 = "半截拆边"
    elif 装摘 != 求解摘:
        原因 = "半截拆边"
    elif 残余:
        原因 = "断边条残"
    elif 票 and 票["态"] in ("断", "翻"):
        if 票["闭包摘要"] != 求解摘 or 票["装册摘要"] != 装摘:
            原因 = "断边条残"
    return {
        "包号": 包号,
        "断边条有无": "有" if 票们 else "无",
        "断边号": 票["断边号"] if 票 else "",
        "断边条态": 票["态"] if 票 else "",
        "闭包": 当前,
        "闭包摘要": 求解摘,
        "装册摘要": 装摘,
        "装册占位": 占位包,
        "旧闭包活行": 旧闭包包,
        "同票": 原因 == "",
        "原因": 原因,
    }


def 同票核(包号: str | None = None) -> dict:
    con = connect()
    try:
        if 包号:
            return _核一包(con, 包号)
        包们 = [
            r["目标包"]
            for r in rows(
                con,
                "SELECT 目标包 FROM 求解簿 WHERE 态='齐' ORDER BY 求解号 DESC",
            )
        ]
        # 同一目标包多行齐求解只核一次（最新行说了算）
        包们 = list(dict.fromkeys(包们))
        if not 包们:
            return {
                "包号": "",
                "断边条有无": "无",
                "断边号": "",
                "断边条态": "",
                "闭包": [],
                "闭包摘要": "",
                "装册摘要": _摘要(_装册活包(con)),
                "同票": False,
                "原因": "无齐求解",
                "包们": [],
            }
        各 = [_核一包(con, p) for p in 包们]
        坏 = [r for r in 各 if not r["同票"]]
        主 = 坏[0] if 坏 else 各[0]
        主 = dict(主)
        主["同票"] = not 坏
        主["原因"] = 坏[0]["原因"] if 坏 else ""
        主["包们"] = [
            {"包号": r["包号"], "同票": r["同票"], "原因": r["原因"], "断边号": r["断边号"]}
            for r in 各
        ]
        return 主
    finally:
        con.close()


def 拆依赖边(包号: str, 依赖包: str) -> dict:
    """拆边路由与求解落库、装册改写同成败；失败整票退回拆前。"""
    try:
        with 包闸(包号):
            con = connect()
            断边号 = ""
            楔号 = ""
            try:
                _开写(con)
                预 = _预置(con)
                if 包号 not in 预:
                    raise 拆边错("无此包")
                q = _求解行(con, 包号)
                if not q:
                    raise 拆边错("无齐求解")
                当前 = 当前闭包(con, 包号)
                求解摘 = q["闭包摘要"]
                当前摘 = _摘要(当前)
                装摘, _占位, 旧闭包包 = _装册占位(con, 求解摘, 当前)

                for t in _断票(con, 包号):
                    if t["态"] == "残":
                        raise 拆边错("断边条残", "断边条半写残行未清，禁再拆")
                if 旧闭包包:
                    raise 拆边错("半截拆边", "装册本仍挂旧闭包活行")
                if 求解摘 != 当前摘:
                    raise 拆边错("半截拆边", "求解闭包与断边条对不上")
                if 装摘 != 求解摘:
                    raise 拆边错("半截拆边", "装册摘要与求解闭包对不上")
                if _孤儿活行(con, 当前):
                    raise 拆边错("半截拆边", "装册本仍有断边前旧主子活行")
                if any(t["依赖包"] == 依赖包 for t in _有效断票(con, 包号)):
                    raise 拆边错("已拆边", "依赖边已不在闭包，无断边条可再拆")
                if 依赖包 not in 预[包号].get("依赖", []) or 依赖包 not in 当前:
                    raise 拆边错("无此依赖边", "无断边条可再拆")

                新闭包 = [p for p in 当前 if p != 依赖包]
                新摘 = _摘要(新闭包)
                if 新摘 == 求解摘:
                    raise 拆边错("无此依赖边", "拆后闭包未变")
                断边号 = _序号(con, 断边前缀)
                楔号 = _序号(con, "楔-")

                # 求解簿与装册本同改，同一事务
                con.execute(
                    "UPDATE 求解簿 SET 闭包摘要=? WHERE 求解号=?",
                    (新摘, q["求解号"]),
                )
                _改写装册(con, 当前, 新闭包, 新摘)
                if _读元(con, "拆边写中断") == "1":
                    raise 拆边错("拆边写中断", "半写已撤销，整票退回拆前")

                # 断边条先露，再挂拆边回滚；楔只旁听
                con.execute(
                    "INSERT INTO 断边条(断边号,包号,依赖包,旧闭包摘要,闭包摘要,装册摘要,态,时) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    (断边号, 包号, 依赖包, 求解摘, 新摘, 新摘, "断", _时()),
                )
                con.execute(
                    "INSERT INTO 回滚楔(楔号,求解号,闭包摘要,装册摘要,结果,时) "
                    "VALUES(?,?,?,?,?,?)",
                    (楔号, q["求解号"], 新摘, 新摘, "拆边成", _时()),
                )
                con.execute("UPDATE 元 SET 值='0' WHERE 键='半截拆边'")
                con.execute("COMMIT")
            except 拆边错 as e:
                con.execute("ROLLBACK")
                return {"ok": False, "错码": e.错码, "包号": 包号, "依赖包": 依赖包, "细": e.细}
            except Exception as e:  # noqa: BLE001
                con.execute("ROLLBACK")
                return {
                    "ok": False,
                    "错码": "拆边失败",
                    "包号": 包号,
                    "依赖包": 依赖包,
                    "细": str(e),
                }
            finally:
                con.close()
            return {
                "ok": True,
                "包号": 包号,
                "依赖包": 依赖包,
                "断边号": 断边号,
                "楔号": 楔号,
                "闭包": 新闭包,
                "闭包摘要": 新摘,
                "装册摘要": 新摘,
            }
    except 拆边错 as e:
        return {"ok": False, "错码": e.错码, "包号": 包号, "依赖包": 依赖包, "细": e.细}


def 回翻拆边(包号: str, 依赖包: str) -> dict:
    """把一次成功的拆边整票回翻到拆前水位；断边条态=翻，楔记拆边回翻。"""
    try:
        with 包闸(包号):
            con = connect()
            try:
                _开写(con)
                q = _求解行(con, 包号)
                if not q:
                    raise 拆边错("无齐求解")
                票 = None
                for t in _断票(con, 包号):
                    if t["依赖包"] == 依赖包 and t["态"] in ("断", "残"):
                        票 = t
                        break
                if not 票:
                    raise 拆边错("无断边条", "没有可回翻的拆边票")
                当前 = 当前闭包(con, 包号)
                if 票["态"] == "断":
                    旧闭包 = 当前闭包(con, 包号, 忽略断边号=票["断边号"])
                else:
                    旧闭包 = 当前闭包(con, 包号)
                if not 旧闭包:
                    raise 拆边错("无此依赖边", "回翻闭包为空")
                旧摘 = _摘要(旧闭包)
                楔号 = _序号(con, "楔-")
                con.execute(
                    "UPDATE 求解簿 SET 闭包摘要=? WHERE 求解号=?",
                    (旧摘, q["求解号"]),
                )
                _改写装册(con, 当前, 旧闭包, 旧摘)
                con.execute(
                    "UPDATE 断边条 SET 态='翻', 闭包摘要=?, 装册摘要=? WHERE 断边号=?",
                    (旧摘, 旧摘, 票["断边号"]),
                )
                con.execute(
                    "INSERT INTO 回滚楔(楔号,求解号,闭包摘要,装册摘要,结果,时) "
                    "VALUES(?,?,?,?,?,?)",
                    (楔号, q["求解号"], 旧摘, 旧摘, "拆边回翻", _时()),
                )
                con.execute("UPDATE 元 SET 值='0' WHERE 键='半截拆边'")
                con.execute("COMMIT")
            except 拆边错 as e:
                con.execute("ROLLBACK")
                return {"ok": False, "错码": e.错码, "包号": 包号, "细": e.细}
            except Exception as e:  # noqa: BLE001
                con.execute("ROLLBACK")
                return {"ok": False, "错码": "回翻失败", "包号": 包号, "细": str(e)}
            finally:
                con.close()
            return {
                "ok": True,
                "包号": 包号,
                "断边号": 票["断边号"],
                "楔号": 楔号,
                "闭包": 旧闭包,
                "闭包摘要": 旧摘,
                "装册摘要": 旧摘,
            }
    except 拆边错 as e:
        return {"ok": False, "错码": e.错码, "包号": 包号, "细": e.细}


def 半截拆边(包号: str, 依赖包: str) -> dict:
    """测试/点验用：只落求解闭包，不碰装册、不留断边条，制造半截拆边。"""
    try:
        with 包闸(包号):
            con = connect()
            try:
                _开写(con)
                预 = _预置(con)
                if 包号 not in 预:
                    raise 拆边错("无此包")
                q = _求解行(con, 包号)
                if not q:
                    raise 拆边错("无齐求解")
                当前 = 当前闭包(con, 包号)
                新闭包 = [p for p in 当前 if p != 依赖包]
                if 依赖包 not in 当前 or len(新闭包) == len(当前):
                    raise 拆边错("无此依赖边")
                新摘 = _摘要(新闭包)
                con.execute(
                    "UPDATE 求解簿 SET 闭包摘要=? WHERE 求解号=?",
                    (新摘, q["求解号"]),
                )
                con.execute("UPDATE 元 SET 值='1' WHERE 键='半截拆边'")
                con.execute("COMMIT")
            except 拆边错 as e:
                con.execute("ROLLBACK")
                return {"ok": False, "错码": e.错码, "包号": 包号}
            except Exception as e:  # noqa: BLE001
                con.execute("ROLLBACK")
                return {"ok": False, "错码": "半截拆边失败", "包号": 包号, "细": str(e)}
            finally:
                con.close()
            return {
                "ok": True,
                "包号": 包号,
                "依赖包": 依赖包,
                "闭包": 新闭包,
                "闭包摘要": 新摘,
                "态": "半截拆边",
            }
    except 拆边错 as e:
        return {"ok": False, "错码": e.错码, "包号": 包号}


def 清断边残() -> dict:
    """清半写的断边条残行，不动求解与装册；清完才许再拆。"""
    con = connect()
    try:
        _开写(con)
        残 = rows(con, "SELECT 断边号, 包号 FROM 断边条 WHERE 态='残'")
        for t in 残:
            con.execute("DELETE FROM 断边条 WHERE 断边号=?", (t["断边号"],))
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    finally:
        con.close()
    for t in 残:
        清拆边锁(t["包号"])
    return {"ok": True, "清残": len(残), "断边号": [t["断边号"] for t in 残], "包号": [t["包号"] for t in 残]}


def 导出闭包摘要(包号: str | None = None) -> dict:
    核 = 同票核(包号)
    return {
        "包号": 核["包号"],
        "闭包": 核["闭包"],
        "闭包摘要": 核["闭包摘要"],
        "装册摘要": 核["装册摘要"],
        "断边条有无": 核["断边条有无"],
        "断边号": 核["断边号"],
        "同票": 核["同票"],
        "地": ["求解簿", "装册本", "回滚楔", "断边条"],
    }
