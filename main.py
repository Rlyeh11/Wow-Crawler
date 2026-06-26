"""
WoW 数据爬虫 CLI

用法:
    uv run python main.py quests                # 爬取全部5个区域
    uv run python main.py quests --zone 12      # 只爬单个区域
    uv run python main.py query --stats         # 查看统计
    uv run python main.py export                # 导出全部数据为 CSV
    uv run python main.py web                   # 启动 Web 管理后台

区域ID:
    12 = 艾尔文森林   40 = 西部荒野
    10 = 暮色森林     33 = 荆棘谷
    46 = 燃烧平原
"""

import argparse
import asyncio
import csv
import os
import sys
import time

from src.database.models import ZONES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wow-crawler",
        description="魔兽世界数据爬虫工具 (数据源: 80.dvg.cn)",
    )
    sub = parser.add_subparsers(dest="command", required=True, help="子命令")

    # ── quests 子命令 ──
    q_parser = sub.add_parser("quests", help="爬取任务数据（80.dvg.cn，旧版）")
    q_parser.add_argument(
        "--zone", "-z", type=int, action="append", dest="zones",
        help="区域ID（可多次指定），不指定则爬取全部5个区域",
    )
    q_parser.add_argument(
        "--list-zones", action="store_true",
        help="列出所有可用区域",
    )

    # ── nfuwow 子命令（新版）──
    nf_parser = sub.add_parser("nfuwow", help="爬取任务数据（db.nfuwow.com/80，新版，含NPC/前置后续）")
    nf_parser.add_argument(
        "--zone", "-z", type=int, action="append", dest="nf_zones",
        help="区域ID（可多次指定），不指定则全部6区域（含北郡山谷）",
    )
    nf_parser.add_argument(
        "--list-zones", action="store_true",
        help="列出所有可用区域",
    )
    nf_parser.add_argument(
        "--items", action="store_true",
        help="同时提取物品数据",
    )
    nf_parser.add_argument(
        "--npcs", action="store_true",
        help="爬取完成后补充 NPC 名称数据",
    )

    # ── query 子命令 ──
    query_parser = sub.add_parser("query", help="查询已爬取的任务数据")
    query_parser.add_argument(
        "--zone", "-z", type=int, default=None,
        help="按区域ID筛选",
    )
    query_parser.add_argument(
        "--type", "-t", type=int, default=None, dest="qtype",
        help="按类型筛选 (0=普通, 1=组队, 41=PvP, 81=地下城)",
    )
    query_parser.add_argument(
        "--limit", "-n", type=int, default=20,
        help="返回条数（默认20）",
    )
    query_parser.add_argument(
        "--stats", action="store_true",
        help="显示统计信息",
    )

    # ── export 子命令 ──
    export_parser = sub.add_parser("export", help="导出数据为 CSV")
    export_parser.add_argument(
        "-o", "--output", type=str, default="",
        help="输出文件路径（默认自动生成带时间戳的文件名）",
    )
    export_parser.add_argument(
        "--zone", "-z", type=int, action="append", dest="export_zones",
        help="按区域筛选（可多次指定），不指定则全部",
    )
    export_parser.add_argument(
        "--fields", "-f", type=str, default="",
        help="导出字段，逗号分隔。不指定则全部字段",
    )
    export_parser.add_argument(
        "--list-fields", action="store_true",
        help="列出所有可用字段",
    )
    export_parser.add_argument(
        "--with-items", action="store_true",
        help="将物品ID解析为名称（从 items 表关联）",
    )

    # ── items 子命令 ──
    items_parser = sub.add_parser("items", help="从列表页提取物品/装备数据")
    items_parser.add_argument(
        "--stats", action="store_true",
        help="显示物品统计",
    )

    # ── web 子命令 ──
    web_parser = sub.add_parser("web", help="启动 Web 管理后台")
    web_parser.add_argument(
        "--host", type=str, default="0.0.0.0",
        help="监听地址（默认 0.0.0.0）",
    )
    web_parser.add_argument(
        "--port", "-p", type=int, default=8000,
        help="监听端口（默认 8000）",
    )
    web_parser.add_argument(
        "--dev", action="store_true",
        help="开发模式，启用热加载（修改文件后自动重启）",
    )

    return parser


# ── 爬虫 ──

async def cmd_quests(args: argparse.Namespace) -> int:
    if args.list_zones:
        print("可用区域:")
        for zid, zname in sorted(ZONES.items()):
            print(f"  {zid:>3} = {zname}")
        return 0

    from src.crawlers.dvg_quests import DvgQuestCrawler

    crawler = DvgQuestCrawler()
    try:
        total = await crawler.crawl_all_zones(zone_ids=args.zones)
        print(f"\n数据已保存到: data/tbc_quests.db")
        return total
    finally:
        await crawler.close()


# ── nfuwow ──

async def cmd_nfuwow(args: argparse.Namespace) -> int:
    if args.list_zones:
        print("可用区域:")
        for zid, zname in sorted(ZONES.items()):
            print(f"  {zid:>3} = {zname}")
        return 0

    from src.crawlers.nfuwow_quests import NfuwowQuestCrawler
    from src.database.db import get_db_path, NFUWOW_DB

    crawler = NfuwowQuestCrawler()
    try:
        total = await crawler.crawl_all_zones(zone_ids=args.nf_zones)
        if args.items:
            item_total = await crawler.crawl_items()
            print(f"  物品: {item_total} 条")
        if args.npcs:
            npc_total = await crawler.populate_npcs()
            print(f"  NPC: {npc_total} 条")
        print(f"\n数据已保存到: {get_db_path(NFUWOW_DB)}")
        return total
    finally:
        await crawler.close()


# ── 查询 ──

def cmd_query(args: argparse.Namespace) -> int:
    from src.database.db import get_connection, init_database

    conn = get_connection()
    init_database(conn)

    try:
        if args.stats:
            cur = conn.execute("""
                SELECT zone_name, COUNT(*) as total,
                       SUM(has_detail) as with_detail,
                       SUM(CASE WHEN has_detail=0 THEN 1 ELSE 0 END) as list_only
                FROM quests GROUP BY zone_name ORDER BY zone_id
            """)
            print(f"{'区域':<12} {'总数':>5} {'有详情':>7} {'仅列表':>7}")
            print("-" * 35)
            gt = gd = gl = 0
            for r in cur.fetchall():
                print(f"{r['zone_name']:<12} {r['total']:>5} {r['with_detail']:>7} {r['list_only']:>7}")
                gt += r['total']; gd += r['with_detail']; gl += r['list_only']
            print("-" * 35)
            print(f"{'合计':<12} {gt:>5} {gd:>7} {gl:>7}")

            print("\n按类型分布:")
            for r in conn.execute("SELECT category_name, COUNT(*) as cnt FROM quests GROUP BY category_name ORDER BY cnt DESC"):
                print(f"  {r['category_name']:<10} {r['cnt']}")

            print("\n按阵营分布:")
            for r in conn.execute("SELECT faction_name, COUNT(*) as cnt FROM quests GROUP BY faction_name ORDER BY cnt DESC"):
                name = r['faction_name'] or '未知'
                print(f"  {name:<10} {r['cnt']}")
        else:
            sql = "SELECT id, name, level, zone_name, category_name, faction_name, has_detail FROM quests WHERE 1=1"
            params = []
            if args.zone is not None:
                sql += " AND zone_id = ?"
                params.append(args.zone)
            if args.qtype is not None:
                sql += " AND type_id = ?"
                params.append(args.qtype)
            sql += " ORDER BY level, id LIMIT ?"
            params.append(args.limit)

            rows = conn.execute(sql, params).fetchall()
            if not rows:
                print("没有数据。请先运行: python main.py quests")
                return 1

            print(f"{'ID':>6} {'名称':<28} {'等级':>4} {'区域':<10} {'类型':<8} {'阵营':<6} {'详情':>4}")
            print("-" * 75)
            for r in rows:
                d = "Y" if r['has_detail'] else "N"
                print(f"{r['id']:>6} {r['name']:<28} {r['level']:>4} {r['zone_name']:<10} {r['category_name']:<8} {r['faction_name']:<6} {d:>4}")
            print(f"\n共 {len(rows)} 条")
    finally:
        conn.close()
    return 0


# ── 导出 ──

FIELDS_MAP = {
    "id": "id", "name": "name",
    "level": "level", "req_level": "req_level",
    "zone_id": "zone_id", "zone_name": "zone_name",
    "category_name": "category_name", "faction_name": "faction_name",
    "xp": "xp", "money": "money",
    "item_rewards": "item_rewards", "item_choices": "item_choices",
    "rep_rewards": "rep_rewards",
    "objectives": "objectives", "description": "description",
    "progress": "progress", "completion": "completion",
    "has_detail": "has_detail", "flags": "flags",
}

# 字段 key → CSV 中文表头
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


def _fetch_item_name(item_id: int) -> str:
    """从 nfuwow 网站获取物品名称"""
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


def cmd_export(args: argparse.Namespace) -> int:
    if args.list_fields:
        print("可用导出字段:")
        for key, col in FIELDS_MAP.items():
            print(f"  {key:<18} → {col}")
        return 0

    from src.database.db import get_connection, init_database

    # 未指定输出文件时自动生成带时间戳的文件名
    output_path = args.output
    if not output_path:
        ts = time.strftime("%Y%m%d_%H%M%S")
        output_path = f"data/wow_quests_export_{ts}.csv"

    import json as _json

    conn = get_connection()
    init_database(conn)

    try:
        # 选择字段
        if args.fields:
            keys = [f.strip() for f in args.fields.split(",") if f.strip()]
            cols = [FIELDS_MAP.get(k) for k in keys if k in FIELDS_MAP]
        else:
            keys = list(FIELDS_MAP.keys())
            cols = list(FIELDS_MAP.values())

        if not cols:
            print("错误: 没有有效的字段")
            return 1

        # 构建查询
        sql = f"SELECT {', '.join(cols)} FROM quests"
        params = []
        if args.export_zones:
            placeholders = ", ".join("?" for _ in args.export_zones)
            sql += f" WHERE zone_id IN ({placeholders})"
            params = args.export_zones
        sql += " ORDER BY zone_id, level, id"

        raw_rows = conn.execute(sql, params).fetchall()
        if not raw_rows:
            print("没有数据可导出")
            return 0

        # 转为 dict（sqlite3.Row 不支持修改）
        rows = [dict(r) for r in raw_rows]

        # zone_id 转换为区域名
        if "zone_id" in cols:
            for row in rows:
                zid = row.get("zone_id")
                if zid is not None:
                    row["zone_id"] = ZONES.get(zid, zid)

        # rep_rewards 声望ID → 中文名
        if "rep_rewards" in cols:
            from src.database.models import REP_FACTIONS as _rep
            for row in rows:
                raw = row.get("rep_rewards", "")
                if raw:
                    try:
                        items = _json.loads(raw)
                        resolved = [[_rep.get(int(i[0]), f"未知({i[0]})"), i[1]] for i in items if isinstance(i, list) and len(i) >= 2]
                        row["rep_rewards"] = _json.dumps(resolved, ensure_ascii=False)
                    except (_json.JSONDecodeError, ValueError):
                        pass

        # 构建物品名称映射（如果启用了 --with-items）
        item_names: dict[int, str] = {}
        if args.with_items:
            cur = conn.execute("SELECT id, name FROM items WHERE name != ''")
            item_names = {r["id"]: r["name"] for r in cur.fetchall()}

        out_rows = []
        for r in rows:
            row = dict(r)
            if args.with_items:
                for field in ["item_rewards", "item_choices"]:
                    raw = row.get(field, "")
                    if raw:
                        try:
                            items = _json.loads(raw)
                            resolved = []
                            for item in items:
                                if isinstance(item, list) and len(item) >= 2:
                                    iid = int(item[0])
                                    if iid in item_names:
                                        name = item_names[iid]
                                    else:
                                        name = _fetch_item_name(iid)
                                        item_names[iid] = name  # 缓存
                                    resolved.append([iid, item[1], name])
                            row[field] = _json.dumps(resolved, ensure_ascii=False)
                        except (_json.JSONDecodeError, ValueError):
                            pass
            out_rows.append(row)

        # 写 CSV
        # CSV 表头用中文
        if out_rows:
            db_cols = list(out_rows[0].keys())
            # 将数据库列名映射为中文表头
            cn_headers = {}
            for col in db_cols:
                cn_headers[col] = FIELD_LABELS.get(col, col)
            # 重命名第一行数据
            renamed = []
            for row in out_rows:
                renamed.append({cn_headers[k]: v for k, v in row.items()})

        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=list(cn_headers.values()))
            writer.writeheader()
            writer.writerows(renamed)

        print(f"导出完成: {output_path} ({len(rows)} 条)")
        return len(rows)
    finally:
        conn.close()


# ── 物品 ──

async def cmd_items(args: argparse.Namespace) -> int:
    """提取物品数据"""
    if args.stats:
        from src.database.db import get_connection, init_database
        conn = get_connection()
        init_database(conn)
        try:
            cur = conn.execute("SELECT COUNT(*) as cnt FROM items")
            total = cur.fetchone()["cnt"]

            cur2 = conn.execute("""
                SELECT quality, COUNT(*) as cnt FROM items
                WHERE quality > 0 GROUP BY quality ORDER BY quality
            """)
            quality_map = {1: "白色", 2: "绿色", 3: "蓝色", 4: "紫色"}
            print(f"物品总数: {total}")
            print("品质分布:")
            for r in cur2.fetchall():
                label = quality_map.get(r["quality"], f"未知({r['quality']})")
                print(f"  {label}: {r['cnt']}")

            # 用 Python 解析 JSON 统计引用次数
            import json as _json
            item_refs: dict[int, int] = {}
            cur3 = conn.execute("SELECT item_rewards, item_choices FROM quests")
            for r in cur3.fetchall():
                for field in ["item_rewards", "item_choices"]:
                    val = r[field]
                    if val:
                        try:
                            for item in _json.loads(val):
                                if isinstance(item, list) and len(item) >= 1:
                                    iid = int(item[0])
                                    item_refs[iid] = item_refs.get(iid, 0) + 1
                        except (_json.JSONDecodeError, ValueError):
                            pass
            top = sorted(item_refs.items(), key=lambda x: -x[1])[:10]
            print("\n最常作为奖励的物品:")
            for iid, refs in top:
                cur4 = conn.execute("SELECT name FROM items WHERE id = ?", (iid,))
                row = cur4.fetchone()
                name = row["name"] if row else f"未知({iid})"
                print(f"  {name} (ID={iid}): {refs} 次")

        finally:
            conn.close()
        return 0

    from src.crawlers.dvg_quests import DvgQuestCrawler
    crawler = DvgQuestCrawler()
    try:
        total = await crawler.crawl_items()
        print(f"\n物品数据已保存到: data/tbc_quests.db")
        return total
    finally:
        await crawler.close()


# ── Web ──

def cmd_web(args: argparse.Namespace) -> int:
    import uvicorn

    mode = "开发模式(热加载)" if args.dev else "生产模式"
    print(f"启动 Web 后台 [{mode}]")
    print(f"  地址: http://{args.host}:{args.port}")
    print(f"  仪表盘: http://localhost:{args.port}/")
    print(f"  导出页: http://localhost:{args.port}/export")

    if args.dev:
        # 热加载模式下需要用字符串引用
        uvicorn.run(
            "src.web.server:app",
            host=args.host,
            port=args.port,
            reload=True,
        )
    else:
        from src.web.server import app
        uvicorn.run(
            app,
            host=args.host,
            port=args.port,
        )
    return 0


# ── 入口 ──

def cli():
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "quests":
        total = asyncio.run(cmd_quests(args))
        sys.exit(0 if total is not None and total > 0 else 1)
    elif args.command == "nfuwow":
        total = asyncio.run(cmd_nfuwow(args))
        sys.exit(0 if total is not None and total > 0 else 1)
    elif args.command == "query":
        sys.exit(cmd_query(args))
    elif args.command == "export":
        sys.exit(cmd_export(args))
    elif args.command == "items":
        total = asyncio.run(cmd_items(args))
        sys.exit(0 if total is not None and total > 0 else 1)
    elif args.command == "web":
        sys.exit(cmd_web(args))
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    cli()
