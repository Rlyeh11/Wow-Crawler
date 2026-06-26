"""WoW 爬虫后台管理界面 (FastAPI)

启动:  uv run python main.py web
访问:  http://localhost:8000

支持双数据源：
  - old:  data/tbc_quests.db  (80.dvg.cn)
  - nfuwow: data/nfuwow_quests.db  (db.nfuwow.com/80)
"""

import asyncio
import csv
import io
import json
import os
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Form, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.background import BackgroundTask

from src.database.db import get_connection, init_database, get_db_path, OLD_DB, NFUWOW_DB
from src.database.models import ZONES, CATEGORIES, FACTIONS
from src.web.crawl_state import (
    CrawlProgress, progress,
    reset_progress, start_crawl, update_zone,
    update_progress, finish_crawl,
)

HERE = Path(__file__).parent

app = FastAPI(title="WoW 数据爬虫后台", version="0.1.0")
templates = Jinja2Templates(directory=str(HERE / "templates"))
app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")


# ── 数据源配置 ──

SOURCES = {
    "nfuwow": {
        "label": "新版 nfuwow (db.nfuwow.com/80)",
        "db": NFUWOW_DB,
        "zones": {k: v for k, v in sorted(ZONES.items())},
        "has_npcs": True,
    },
    "old": {
        "label": "旧版 80.dvg.cn",
        "db": OLD_DB,
        "zones": {k: v for k, v in sorted(ZONES.items()) if k != 9},
        "has_npcs": False,
    },
}


def _get_conn(source: str = "nfuwow"):
    """根据数据源获取数据库连接"""
    cfg = SOURCES.get(source, SOURCES["nfuwow"])
    db_path = get_db_path(cfg["db"])
    if not os.path.exists(db_path):
        return None
    conn = get_connection(db_path)
    init_database(conn, has_npcs=cfg["has_npcs"])
    return conn


# ── 爬虫回调 ──

def _progress_callback(zone_name: str, zone_total: int,
                       zone_done: int, detail_found: int,
                       current_name: str):
    if zone_name and zone_total > 0 and zone_done == 0:
        update_zone(zone_name, zone_total)
    if zone_done > 0 and current_name:
        update_progress(detail_found, current_name)
    if current_name == "全部完成":
        finish_crawl(zone_total)


# ── 页面路由 ──

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse(request, "dashboard.html")


@app.get("/export", response_class=HTMLResponse)
async def export_page(request: Request):
    return templates.TemplateResponse(request, "export.html", {
        "sources": SOURCES,
    })


# ── API ──

@app.get("/api/stats")
async def api_stats(source: str = Query("nfuwow")):
    """数据库统计"""
    conn = _get_conn(source)
    if not conn:
        return JSONResponse({"zones": [], "categories": [], "total": {"grand": 0, "detail": 0}})
    try:
        cur = conn.execute("""
            SELECT zone_name,
                   COUNT(*) as total,
                   SUM(has_detail) as with_detail,
                   SUM(CASE WHEN has_detail=0 THEN 1 ELSE 0 END) as list_only
            FROM quests GROUP BY zone_name ORDER BY zone_id
        """)
        zones = [dict(r) for r in cur.fetchall()]

        cur2 = conn.execute("""
            SELECT category_name, COUNT(*) as cnt
            FROM quests GROUP BY category_name ORDER BY cnt DESC
        """)
        categories = [dict(r) for r in cur2.fetchall()]

        cur3 = conn.execute("SELECT SUM(1) as grand, SUM(has_detail) as detail FROM quests")
        total = dict(cur3.fetchone())

        return JSONResponse({"zones": zones, "categories": categories, "total": total})
    finally:
        conn.close()


@app.get("/api/progress")
async def api_progress():
    p = progress
    elapsed = None
    if p.start_time:
        end = p.end_time or time.time()
        elapsed = round(end - p.start_time, 1)
    return JSONResponse({
        "status": p.status, "zone_name": p.zone_name,
        "zone_total": p.zone_total, "zone_done": p.zone_done,
        "detail_found": p.detail_found,
        "overall_total": p.overall_total, "overall_done": p.overall_done,
        "current_quest": p.current_quest, "message": p.message,
        "elapsed": elapsed,
        "percent": round(p.zone_done / p.zone_total * 100, 1) if p.zone_total > 0 else 0,
    })


@app.post("/api/crawl/start")
async def api_crawl_start(zones: str = Form("all")):
    if progress.status == "running":
        return JSONResponse({"error": "爬取正在进行中"}, status_code=400)
    zone_ids = None
    pre_total = 295
    if zones != "all":
        zone_ids = [int(z.strip()) for z in zones.split(",") if z.strip()]
        pre_total = 0
    reset_progress()
    start_crawl()
    from src.crawlers.dvg_quests import DvgQuestCrawler
    crawler = DvgQuestCrawler(progress_callback=_progress_callback)
    async def run_crawl():
        try:
            await crawler.crawl_all_zones(zone_ids=zone_ids, pre_total=pre_total)
        except Exception as e:
            progress.status = "error"
            progress.message = str(e)
        finally:
            await crawler.close()
    asyncio.ensure_future(run_crawl())
    return JSONResponse({"status": "started"})


@app.post("/api/crawl/stop")
async def api_crawl_stop():
    if progress.status == "running":
        finish_crawl(progress.overall_done, "已手动停止")
    return JSONResponse({"status": "stopped"})


@app.post("/api/export")
async def api_export(
    zones: str = Form("all"),
    fields: str = Form(""),
    format: str = Form("csv"),
    with_items: str = Form("0"),
    source: str = Form("nfuwow"),
):
    """导出数据为 CSV，支持选择数据源"""
    conn = _get_conn(source)
    if not conn:
        return JSONResponse({"error": f"数据源 '{source}' 无数据"}, status_code=404)
    try:
        field_map = _get_fields_for_source(source)
        selected = [f.strip() for f in fields.split(",") if f.strip()]
        if not selected:
            selected = list(field_map.keys())
        col_names = []
        for f in selected:
            col = field_map.get(f)
            if col:
                col_names.append(col)
        if not col_names:
            col_names = list(field_map.values())

        sql = f"SELECT {', '.join(col_names)} FROM quests"
        params = []
        if zones != "all":
            zids = [int(z.strip()) for z in zones.split(",") if z.strip()]
            placeholders = ", ".join("?" for _ in zids)
            sql += f" WHERE zone_id IN ({placeholders})"
            params = zids
        sql += " ORDER BY zone_id, level, id"

        cur = conn.execute(sql, params)
        rows = [dict(r) for r in cur.fetchall()]

        # zone_id 转换为区域名称（如果有导出 zone_id）
        if "zone_id" in (col_names if col_names else []):
            for row in rows:
                if "zone_id" in row and row["zone_id"] is not None:
                    zid = row["zone_id"]
                    from src.database.models import ZONES as _zones
                    row["zone_id"] = _zones.get(zid, zid)

        # rep_rewards 声望ID → 中文名
        if "rep_rewards" in (col_names if col_names else []):
            from src.database.models import REP_FACTIONS as _rep
            for row in rows:
                raw = row.get("rep_rewards", "")
                if raw:
                    try:
                        items = json.loads(raw)
                        resolved = [[_rep.get(int(i[0]), f"未知({i[0]})"), i[1]] for i in items if isinstance(i, list) and len(i) >= 2]
                        row["rep_rewards"] = json.dumps(resolved, ensure_ascii=False)
                    except (json.JSONDecodeError, ValueError):
                        pass

        # 物品名称解析
        resolve_items = with_items in ("1", "true", "yes")
        item_data: dict[int, dict] = {}
        if resolve_items:
            try:
                cur_i = conn.execute("SELECT id, name, icon FROM items WHERE name != ''")
                for r_i in cur_i.fetchall():
                    item_data[r_i["id"]] = {"name": r_i["name"], "icon": r_i["icon"]}
            except Exception:
                pass
            for row in rows:
                for field in ["item_rewards", "item_choices"]:
                    raw = row.get(field, "")
                    if raw:
                        try:
                            items = json.loads(raw)
                            resolved = []
                            for item in items:
                                if isinstance(item, list) and len(item) >= 2:
                                    iid = int(item[0])
                                    info = item_data.get(iid)
                                    if info is None:
                                        name = _fetch_item_name_sync(iid)
                                        info = {"name": name, "icon": ""}
                                        item_data[iid] = info
                                    icon_url = (
                                        f"https://wow.zamimg.com/images/wow/icons/medium/{info.get('icon', '')}.jpg"
                                        if info.get("icon") else ""
                                    )
                                    resolved.append({
                                        "id": iid, "qty": item[1],
                                        "name": info.get("name", f"未知({iid})"),
                                        "icon": info.get("icon", ""),
                                        "icon_url": icon_url,
                                    })
                            row[field] = json.dumps(resolved, ensure_ascii=False)
                        except (json.JSONDecodeError, ValueError):
                            pass

        # CSV 表头用中文
        output = io.StringIO()
        if rows:
            db_cols = list(rows[0].keys())
            cn_headers = {col: FIELD_LABELS.get(col, col) for col in db_cols}
            renamed = [{cn_headers[k]: v for k, v in row.items()} for row in rows]
            writer = csv.DictWriter(output, fieldnames=list(cn_headers.values()))
            writer.writeheader()
            writer.writerows(renamed)
        content = output.getvalue().encode("utf-8-sig")
        filename = f"wow_quests_export_{source}_{int(time.time())}.csv"
        return StreamingResponse(
            iter([content]),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    finally:
        conn.close()


@app.get("/api/fields")
async def api_fields(source: str = Query("nfuwow")):
    """根据数据源返回可用字段列表"""
    groups = _get_field_groups(source)
    return JSONResponse({"groups": groups})


@app.get("/api/sources")
async def api_sources():
    """返回可用数据源列表"""
    result = []
    for key, cfg in SOURCES.items():
        db_path = get_db_path(cfg["db"])
        exists = os.path.exists(db_path)
        count = 0
        if exists:
            try:
                conn = get_connection(db_path)
                cur = conn.execute("SELECT COUNT(*) as c FROM quests")
                count = cur.fetchone()["c"]
                conn.close()
            except Exception:
                pass
        result.append({
            "key": key,
            "label": cfg["label"],
            "exists": exists,
            "count": count,
            "zones": [{"id": k, "name": v} for k, v in cfg["zones"].items()],
        })
    return JSONResponse(result)


# ── 字段配置 ──

def _fetch_item_name_sync(item_id: int) -> str:
    """从网站获取物品名称（同步，用于导出时补查缺失物品）"""
    import httpx, re
    try:
        r = httpx.get(
            f"https://db.nfuwow.com/80/?item={item_id}",
            headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "zh-CN,zh;q=0.9"},
            timeout=10,
        )
        m = re.search(r"<h1>(.*?)</h1>", r.text)
        if m:
            return m.group(1).strip()
    except Exception:
        pass
    return f"未知({item_id})"


# CSV 中文表头
FIELD_LABELS: dict[str, str] = {
    "id": "ID", "name": "任务名称", "name_en": "英文名",
    "level": "等级", "req_level": "要求等级",
    "zone_id": "区域", "zone_name": "区域名称",
    "category_name": "类型", "faction_name": "阵营",
    "xp": "经验", "money": "金钱(铜板)",
    "item_rewards": "物品奖励", "item_choices": "可选物品",
    "rep_rewards": "声望奖励",
    "objectives": "任务引导", "description": "描述",
    "progress": "进行文本", "completion": "完成文本",
    "has_detail": "有详情", "flags": "标志",
    "start_npc": "接取NPC", "end_npc": "完成NPC",
    "series_ids": "系列任务ID",
}


def _get_fields_for_source(source: str) -> dict:
    """字段 key → 数据库列名"""
    base = {
        "id": "id", "name": "name",
        "level": "level", "req_level": "req_level",
        "zone_id": "zone_id", "zone_name": "zone_name",
        "category_name": "category_name",
        "faction_name": "faction_name",
        "xp": "xp", "money": "money",
        "item_rewards": "item_rewards", "item_choices": "item_choices",
        "rep_rewards": "rep_rewards",
        "objectives": "objectives", "description": "description",
        "progress": "progress", "completion": "completion",
        "has_detail": "has_detail",
    }
    if source == "nfuwow":
        base.update({
            "name_en": "name_en",
            "start_npc": "start_npc",
            "end_npc": "end_npc",
            "series_ids": "series_ids",
        })
    return base


def _get_field_groups(source: str) -> list[dict]:
    """字段分组（nfuwow 有额外字段）"""
    groups = [
        {
            "name": "基本信息",
            "fields": [
                {"key": "id", "label": "ID"},
                {"key": "name", "label": "任务名称"},
                {"key": "level", "label": "等级"},
                {"key": "req_level", "label": "要求等级"},
            ],
        },
        {
            "name": "分类",
            "fields": [
                {"key": "zone_id", "label": "区域ID"},
                {"key": "zone_name", "label": "区域名称"},
                {"key": "category_name", "label": "类型"},
                {"key": "faction_name", "label": "阵营"},
            ],
        },
        {
            "name": "奖励",
            "fields": [
                {"key": "xp", "label": "经验"},
                {"key": "money", "label": "金钱(铜板)"},
                {"key": "item_rewards", "label": "物品奖励"},
                {"key": "item_choices", "label": "可选物品"},
                {"key": "rep_rewards", "label": "声望奖励"},
            ],
        },
        {
            "name": "任务详情",
            "fields": [
                {"key": "objectives", "label": "任务引导"},
                {"key": "description", "label": "描述"},
                {"key": "progress", "label": "进行文本"},
                {"key": "completion", "label": "完成文本"},
            ],
        },
    ]
    if source == "nfuwow":
        groups.append({
            "name": "扩展信息 (nfuwow)",
            "fields": [
                {"key": "name_en", "label": "英文名"},
                {"key": "start_npc", "label": "接取NPC ID"},
                {"key": "end_npc", "label": "完成NPC ID"},
                {"key": "series_ids", "label": "系列任务ID"},
            ],
        })
    return groups
