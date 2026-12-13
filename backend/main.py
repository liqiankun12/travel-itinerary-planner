import json
import sqlite3
from datetime import date
from pathlib import Path
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

app = FastAPI()
DB = Path(__file__).with_name("travel.db")
class ClosingConnection(sqlite3.Connection):
    def __exit__(self, *args):
        try:
            return super().__exit__(*args)
        finally:
            self.close()

def connect():
    conn = sqlite3.connect(DB, factory=ClosingConnection)
    conn.execute("CREATE TABLE IF NOT EXISTS trips(id INTEGER PRIMARY KEY, revision INTEGER NOT NULL, data TEXT NOT NULL)")
    return conn

class CreateTrip(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    startDate: date
    dayCount: int = Field(ge=2, le=5, strict=True)
    budgetLimitCents: int = Field(ge=0, le=100000000, strict=True)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("名称不能为空")
        return value

class Item(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    attractionId: str = Field(min_length=1)
    placeId: str | None = Field(default=None, min_length=1)
    estimatedCostCents: int | None = Field(default=None, ge=0, le=100000000, strict=True)
    costCategory: str | None = None
    visited: bool = Field(default=False, strict=True)
    rating: int | None = Field(default=None, ge=1, le=5, strict=True)
    note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def check_visit(self):
        if not self.visited and (self.rating is not None or self.note):
            raise ValueError("未到访条目不能填写心得评分")
        return self

    @model_validator(mode="before")
    @classmethod
    def compatible_place(cls, value):
        if isinstance(value, dict):
            value = dict(value)
            if value.get("placeId") and not value.get("attractionId"):
                value["attractionId"] = value["placeId"]
            if value.get("placeId") and value.get("attractionId") != value["placeId"]:
                raise ValueError("地点标识不一致")
        return value
    order: int = Field(ge=0, strict=True)
    durationMinutes: int = Field(ge=1, le=720, strict=True)

class Expense(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=50)
    amountCents: int = Field(ge=0, le=100000000, strict=True)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value):
        if not value.strip():
            raise ValueError("费用名称不能为空")
        return value.strip()

class DayPlan(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    dayIndex: int = Field(ge=1, le=5, strict=True)
    startMinutes: int = Field(ge=0, lt=1440, strict=True)
    endMinutes: int = Field(gt=0, le=1440, strict=True)
    items: list[Item] = Field(default_factory=list, max_length=20)
    expenses: list[Expense] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_times(self):
        if self.startMinutes >= self.endMinutes:
            raise ValueError("每日开始时间须早于结束时间")
        return self

class SaveTrip(CreateTrip):
    baseRevision: int = Field(ge=1, strict=True)
    days: list[DayPlan] = Field(min_length=2, max_length=5)

@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    fields = {".".join(str(v) for v in error["loc"]): error["msg"] for error in exc.errors()}
    return JSONResponse(status_code=400, content={"code":"VALIDATION_ERROR",
        "message":"请检查输入字段", "fieldErrors":fields})

@app.exception_handler(HTTPException)
async def business_error(request, exc):
    code = {400:"VALIDATION_ERROR",404:"TRIP_NOT_FOUND",409:"REVISION_CONFLICT"}.get(exc.status_code,"REQUEST_FAILED")
    return JSONResponse(status_code=exc.status_code,content={"code":code,"message":str(exc.detail)})

def result(code, data):
    return {"code": code, "data": data}

ATTRACTIONS = [
    {"id":"spot-1","name":"湖畔公园","category":"自然风光","ticketCents":0,"defaultDurationMinutes":60,
     "openMinutes":360,"closeMinutes":1200,"image":"/images/lake.jpg",
     "description":"沿湖慢行，留出一段看风景与休息的时间。适合安排在行程开始或午后。"},
    {"id":"spot-2","name":"城市博物馆","category":"文化艺术","ticketCents":2000,"defaultDurationMinutes":90,
     "openMinutes":540,"closeMinutes":1020,"image":"/images/museum.jpg",
     "description":"从展览中认识一座城市。建议预留完整参观时间，并留意参考闭馆时间。"},
    {"id":"spot-3","name":"古街","category":"城市漫步","ticketCents":0,"defaultDurationMinutes":60,
     "openMinutes":480,"closeMinutes":1260,"image":"/images/street.jpg",
     "description":"走进街巷，看看小店与城市日常。可以与附近景点组合成轻松的步行安排。"},
    {"id":"spot-4","name":"植物园","category":"自然风光","ticketCents":3000,"defaultDurationMinutes":90,
     "openMinutes":480,"closeMinutes":1080,"image":"/images/garden.jpg",
     "description":"在林荫与植物之间散步，适合慢节奏游览。建议选择白天前往。"},
]

class Place(BaseModel):
    id: str
    name: str
    type: str
    subtype: str
    tags: list[str]
    description: str
    openMinutes: int
    closeMinutes: int
    defaultDurationMinutes: int
    estimatedCostCents: int
    costCategory: str
    sourceNote: str
    image: str

PLACES = [Place(id=a["id"],name=a["name"],type="attraction",subtype=a["category"],tags=[a["category"]],description=a["description"],openMinutes=a["openMinutes"],closeMinutes=a["closeMinutes"],defaultDurationMinutes=a["defaultDurationMinutes"],estimatedCostCents=a["ticketCents"],costCategory="ticket",sourceNote="课程预置演示资料，非实时商家数据",image=a["image"]).model_dump() for a in ATTRACTIONS]

PLACES.extend(Place(**p).model_dump() for p in json.loads((Path(__file__).resolve().parents[1]/"data/places-extension.json").read_text(encoding="utf-8")))

@app.get("/api/v1/places")
def places(keyword: str = "", type: str = "", tag: str = ""):
    if type and type not in {"attraction","food","leisure"}:
        raise HTTPException(400,"地点类型无效")
    return result("OK",[p for p in PLACES if keyword.strip().casefold() in p["name"].casefold() and (not type or p["type"]==type) and (not tag or tag in p["tags"])])

@app.get("/api/v1/attractions")
def attractions(keyword: str = "", category: str = ""):
    return result("OK", [spot for spot in ATTRACTIONS
        if keyword.strip().casefold() in spot["name"].casefold()
        and (not category or spot["category"] == category)])

@app.get("/api/v1/trips")
def trips():
    with connect() as conn:
        return result("OK", [dict(json.loads(data), id=str(id), revision=rev)
            for id, rev, data in conn.execute("SELECT id,revision,data FROM trips ORDER BY id DESC")])

@app.post("/api/v1/trips", status_code=201)
def create(body: CreateTrip):
    data = body.model_dump(mode="json")
    data["name"] = body.name.strip()
    if not data["name"]:
        raise HTTPException(400, "名称不能为空")
    data["days"] = [{"id": f"day-{i}", "dayIndex": i, "startMinutes":540,
        "endMinutes":1260, "items":[], "expenses":[]} for i in range(1,body.dayCount+1)]
    with connect() as conn:
        cur = conn.execute("INSERT INTO trips(revision,data) VALUES(1,?)",(json.dumps(data),))
        id = cur.lastrowid
    return result("TRIP_CREATED", dict(data,id=str(id),revision=1))

@app.get("/api/v1/trips/{id}")
def load(id: int):
    with connect() as conn:
        row = conn.execute("SELECT revision,data FROM trips WHERE id=?",(id,)).fetchone()
    if not row:
        raise HTTPException(404,"旅行不存在")
    return result("TRIP_LOADED",dict(json.loads(row[1]),id=str(id),revision=row[0]))

@app.put("/api/v1/trips/{id}")
def save(id: int, body: SaveTrip):
    if len(body.days) != body.dayCount:
        raise HTTPException(400, "天数不一致")
    day_ids, item_ids, expense_ids = set(), set(), set()
    for index, day in enumerate(body.days, 1):
        if day.dayIndex != index or day.id in day_ids:
            raise HTTPException(400, "日期序号或编号重复")
        day_ids.add(day.id)
        spots = set()
        for order, item in enumerate(day.items):
            if item.id in item_ids or item.attractionId in spots or item.order != order:
                raise HTTPException(400, "重复条目或顺序错误")
            if item.attractionId not in {p["id"] for p in PLACES}:
                raise HTTPException(400, "景点不存在")
            item_ids.add(item.id)
            spots.add(item.attractionId)
        for expense in day.expenses:
            if expense.id in expense_ids:
                raise HTTPException(400, "费用编号重复")
            expense_ids.add(expense.id)
    data = body.model_dump(mode="json", exclude={"baseRevision"})
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        current = conn.execute("SELECT revision FROM trips WHERE id=?", (id,)).fetchone()
        if current is None:
            raise HTTPException(404, "旅行不存在")
        if current[0] != body.baseRevision:
            raise HTTPException(409, "版本冲突，请重新打开旅行")
        stored = json.loads(conn.execute("SELECT data FROM trips WHERE id=?",(id,)).fetchone()[0])
        previous = {i["id"]: i for d in stored["days"] for i in d["items"]}
        for day in data["days"]:
            for item in day["items"]:
                place = next(p for p in PLACES if p["id"] == item["attractionId"])
                old = previous.get(item["id"], {})
                same = old.get("attractionId") == item["attractionId"]
                item["placeId"] = item["attractionId"]
                item["estimatedCostCents"] = old.get("estimatedCostCents",place["estimatedCostCents"]) if same else place["estimatedCostCents"]
                item["costCategory"] = old.get("costCategory",place["costCategory"]) if same else place["costCategory"]
        revision = current[0] + 1
        conn.execute("UPDATE trips SET data=?,revision=? WHERE id=?", (json.dumps(data),revision,id))
    return result("TRIP_SAVED", dict(data,id=str(id),revision=revision))

@app.delete("/api/v1/trips/{id}")
def delete_trip(id: int, baseRevision: int):
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row=conn.execute("SELECT revision FROM trips WHERE id=?",(id,)).fetchone()
        if not row: raise HTTPException(404,"旅行不存在")
        if row[0]!=baseRevision: raise HTTPException(409,"版本冲突，请重新打开旅行")
        conn.execute("DELETE FROM trips WHERE id=?",(id,))
    return result("TRIP_DELETED",{"id":str(id)})

@app.get("/api/v1/recommendations")
def recommendations(type: str = "", tags: str = "", startMinutes: int = 540, availableMinutes: int = 180, maxCostCents: int = 100000000):
    if type not in {"","attraction","food","leisure"} or not 0<=startMinutes<1440 or not 1<=availableMinutes<=1440 or not 0<=maxCostCents<=100000000 or len(tags)>200:
        raise HTTPException(400,"推荐条件无效")
    wanted={tag.strip() for tag in tags.split(",") if tag.strip()}
    output=[]
    for place in PLACES:
        begin=max(startMinutes,place["openMinutes"])
        if (type and place["type"]!=type) or place["estimatedCostCents"]>maxCostCents or begin+place["defaultDurationMinutes"]>min(place["closeMinutes"],startMinutes+availableMinutes):
            continue
        matched=sorted(wanted.intersection(place["tags"]))
        output.append(dict(place,matchedTags=matched,matchCount=len(matched),reason="标签匹配："+("、".join(matched) if matched else "无偏好标签命中")+"；参考费用和开放时段满足条件"))
    output.sort(key=lambda p:(-p["matchCount"],p["estimatedCostCents"],p["id"]))
    return result("OK",output)
