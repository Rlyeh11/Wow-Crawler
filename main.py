"""
TBC/WLK 数据爬虫 CLI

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

from src.database.models import ZONES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tbc-crawler",
        description="魔兽世界 WLK 数据爬虫工具 (数据源: 80.dvg.cn)",
    )
    sub = parser.add_subparsers(dest="command", required=True, help="子命令")

    # ── quests 子命令 ──
    q_parser = sub.add_parser("quests", help="爬取任务数据")
    q_parser.add_argument(
        "--zone", "-z", type=int, action="append", dest="zones",
        help="区域ID（可多次指定），不指定则爬取全部5个区域",
    )
    q_parser.add_argument(
        "--list-zones", action="store_true",
        help="列出所有可用区域",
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
        "-o", "--output", type=str, default="data/tbc_quests_export.csv",
        help="输出文件路径（默认 data/tbc_quests_export.csv）",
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
    "zone_name": "zone_name", "category_name": "category_name",
    "faction_name": "faction_name",
    "xp": "xp", "money": "money",
    "item_rewards": "item_rewards", "item_choices": "item_choices",
    "rep_rewards": "rep_rewards",
    "objectives": "objectives", "description": "description",
    "progress": "progress", "completion": "completion",
    "has_detail": "has_detail", "flags": "flags",
}


def cmd_export(args: argparse.Namespace) -> int:
    if args.list_fields:
        print("可用导出字段:")
        for key, col in FIELDS_MAP.items():
            print(f"  {key:<18} → {col}")
        return 0

    from src.database.db import get_connection, init_database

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

        rows = conn.execute(sql, params).fetchall()
        if not rows:
            print("没有数据可导出")
            return 0

        # 写 CSV
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(dict(r) for r in rows)

        print(f"导出完成: {args.output} ({len(rows)} 条)")
        return len(rows)
    finally:
        conn.close()


# ── Web ──

def cmd_web(args: argparse.Namespace) -> int:
    import uvicorn
    from src.web.server import app

    print(f"启动 Web 后台: http://{args.host}:{args.port}")
    print("  仪表盘: http://localhost:8000/")
    print("  导出页: http://localhost:8000/export")
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


# ── 入口 ──

def cli():
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "quests":
        total = asyncio.run(cmd_quests(args))
        sys.exit(0 if total is not None and total > 0 else 1)
    elif args.command == "query":
        sys.exit(cmd_query(args))
    elif args.command == "export":
        sys.exit(cmd_export(args))
    elif args.command == "web":
        sys.exit(cmd_web(args))
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    cli()
