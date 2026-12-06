from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app import service

api = APIRouter(prefix="/api")


class 求解体(BaseModel):
    目标包: str = Field(default="包甲")


class 拆边体(BaseModel):
    包号: str = Field(default="包甲")
    依赖包: str = Field(default="包乙")


@api.get("/情概况")
def 情概况():
    return service.情概况()


@api.get("/列表/{name}")
def 列表(name: str):
    return service.列表(name)


@api.get("/装核对")
def 装核对():
    return service.装核对()


@api.post("/清场归零")
def 清场归零():
    return service.清场归零()


@api.post("/求解一撮")
def 求解一撮(body: 求解体):
    return service.求解一撮(body.目标包)


@api.post("/落入暂存")
def 落入暂存():
    return service.落入暂存()


@api.post("/推进解包")
def 推进解包():
    return service.推进解包()


@api.post("/提交装册")
def 提交装册():
    return service.提交装册()


@api.post("/半截提交")
def 半截提交():
    return service.半截提交()


@api.post("/拆依赖边")
def 拆依赖边(body: 拆边体):
    return service.拆依赖边(body.包号, body.依赖包)


@api.post("/回翻拆边")
def 回翻拆边(body: 拆边体):
    return service.回翻拆边(body.包号, body.依赖包)


@api.post("/半截拆边")
def 半截拆边(body: 拆边体):
    return service.半截拆边(body.包号, body.依赖包)


@api.post("/清断边残")
def 清断边残():
    return service.清断边残()


@api.get("/同票核")
def 同票核(包号: str = ""):
    return service.同票核(包号)


@api.get("/导出闭包摘要")
def 导出闭包摘要(包号: str = ""):
    return service.导出闭包摘要(包号)
