"""80.dvg.cn 爬虫后台管理界面 (FastAPI)

启动:  uv run python main.py web
访问:  http://localhost:8000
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

from src.database.db import get_connection, init_database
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


# ── 爬虫回调 ──

def _progress_callback(zone_name: str, zone_total: int,
                       zone_done: int, detail_found: int,
                       current_name: str):
    """从爬虫接收进度更新"""
    if zone_name and zone_total > 0 and zone_done == 0:
        update_zone(zone_name, zone_total)
    if zone_done > 0 and current_name:
        update_progress(detail_found, current_name)
    # 如果是最后一条
    if current_name == "全部完成":
        finish_crawl(zone_total)


# ── 页面路由 ──

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse(request, "dashboard.html")


@app.get("/export", response_class=HTMLResponse)
async def export_page(request: Request):
    zones = await _get_zone_list()
    fields = _get_available_fields()
    return templates.TemplateResponse(request, "export.html", {
        "zones": zones,
        "fields": fields,
    })


# ── API ──

@app.get("/api/stats")
async def api_stats():
    """数据库统计"""
    conn = get_connection()
    try:
        init_database(conn)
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

        cur3 = conn.execute("""
            SELECT SUM(1) as grand, SUM(has_detail) as detail FROM quests
        """)
        total = dict(cur3.fetchone())

        return JSONResponse({
            "zones": zones,
            "categories": categories,
            "total": total,
        })
    finally:
        conn.close()


@app.get("/api/progress")
async def api_progress():
    """爬虫实时进度"""
    p = progress
    elapsed = None
    if p.start_time:
        end = p.end_time or time.time()
        elapsed = round(end - p.start_time, 1)
    return JSONResponse({
        "status": p.status,
        "zone_name": p.zone_name,
        "zone_total": p.zone_total,
        "zone_done": p.zone_done,
        "detail_found": p.detail_found,
        "overall_total": p.overall_total,
        "overall_done": p.overall_done,
        "current_quest": p.current_quest,
        "message": p.message,
        "elapsed": elapsed,
        "percent": round(p.zone_done / p.zone_total * 100, 1) if p.zone_total > 0 else 0,
    })


@app.post("/api/crawl/start")
async def api_crawl_start(zones: str = Form("all")):
    """启动爬取"""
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
    """停止爬取（标记完成）"""
    if progress.status == "running":
        finish_crawl(progress.overall_done, "已手动停止")
    return JSONResponse({"status": "stopped"})


@app.post("/api/export")
async def api_export(
    zones: str = Form("all"),
    fields: str = Form(""),
    format: str = Form("csv"),
    with_items: str = Form("0"),
):
    """导出数据为 CSV"""
    conn = get_connection()
    try:
        init_database(conn)

        # 字段列表
        field_map = _get_available_fields()
        selected = [f.strip() for f in fields.split(",") if f.strip()]
        if not selected:
            selected = list(field_map.keys())

        # 构建查询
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

        # 解析物品名称和图标（如果启用）
        resolve_items = with_items in ("1", "true", "yes")
        item_data: dict[int, dict] = {}
        if resolve_items:
            cur_i = conn.execute("SELECT id, name, icon FROM items WHERE name != ''")
            for r_i in cur_i.fetchall():
                item_data[r_i["id"]] = {"name": r_i["name"], "icon": r_i["icon"]}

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
                                    info = item_data.get(iid, {})
                                    icon_url = (
                                        f"https://wow.zamimg.com/images/wow/icons/medium/{info.get('icon', '')}.jpg"
                                        if info.get("icon") else ""
                                    )
                                    resolved.append({
                                        "id": iid,
                                        "qty": item[1],
                                        "name": info.get("name", f"未知({iid})"),
                                        "icon": info.get("icon", ""),
                                        "icon_url": icon_url,
                                    })
                            row[field] = json.dumps(resolved, ensure_ascii=False)
                        except (json.JSONDecodeError, ValueError):
                            pass

        # 写 CSV
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=list(rows[0].keys()) if rows else col_names)
        writer.writeheader()
        writer.writerows(rows)

        content = output.getvalue().encode("utf-8-sig")
        filename = f"wow_quests_export_{int(time.time())}.csv"

        return StreamingResponse(
            iter([content]),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    finally:
        conn.close()


@app.get("/api/fields")
async def api_fields():
    """可用字段列表"""
    fields = _get_available_fields()
    return JSONResponse({
        "groups": [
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
                    {"key": "zone_name", "label": "区域"},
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
    })


# ── 辅助 ──

def _get_available_fields() -> dict:
    """字段 key → 数据库列名"""
    return {
        "id": "id", "name": "name",
        "level": "level", "req_level": "req_level",
        "zone_name": "zone_name", "category_name": "category_name",
        "faction_name": "faction_name",
        "xp": "xp", "money": "money",
        "item_rewards": "item_rewards", "item_choices": "item_choices",
        "rep_rewards": "rep_rewards",
        "objectives": "objectives", "description": "description",
        "progress": "progress", "completion": "completion",
        "has_detail": "has_detail",
    }


async def _get_zone_list() -> list[dict]:
    """可用区域列表"""
    return [{"id": k, "name": v} for k, v in sorted(ZONES.items())]
