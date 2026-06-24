"""
TBC/WLK 数据爬虫 CLI

用法:
    uv run python main.py quests                      # 爬取全部5个区域
    uv run python main.py quests --zone 12            # 只爬单个区域
    uv run python main.py quests --zone 12 --zone 33  # 爬指定多个区域
    uv run python main.py quests --list-zones         # 列出可用区域

区域ID:
    12 = 艾尔文森林   40 = 西部荒野
    10 = 暮色森林     33 = 荆棘谷
    46 = 燃烧平原
"""

import argparse
import asyncio
import sys

from src.database.models import ZONES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tbc-crawler",
        description="魔兽世界 WLK 数据爬虫工具 (数据源: 80.dvg.cn)",
    )
    sub = parser.add_subparsers(dest="command", required=True, help="子命令")

    # ── quests 子命令 ──
    q_parser = sub.add_parser("quests", help="爬取任务数据（80.dvg.cn）")
    q_parser.add_argument(
        "--zone", "-z", type=int, action="append", dest="zones",
        help="区域ID（可多次指定），不指定则爬取全部5个区域",
    )
    q_parser.add_argument(
        "--list-zones", action="store_true",
        help="列出所有可用区域",
    )

    # ── query 子命令（查询已爬数据） ──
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

    return parser


async def cmd_quests(args: argparse.Namespace) -> int:
    """执行任务爬取入口"""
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


def cmd_query(args: argparse.Namespace) -> int:
    """查询已爬取的任务数据"""
    from src.database.db import get_connection, init_database

    conn = get_connection()
    init_database(conn)

    try:
        if args.stats:
            # 显示统计信息
            cur = conn.execute("""
                SELECT 
                    zone_name,
                    COUNT(*) as total,
                    SUM(has_detail) as with_detail,
                    SUM(CASE WHEN has_detail=0 THEN 1 ELSE 0 END) as list_only
                FROM quests
                GROUP BY zone_name
                ORDER BY zone_id
            """)
            print(f"{'区域':<12} {'总数':>5} {'有详情':>7} {'仅列表':>7}")
            print("-" * 35)
            grand_total = grand_detail = grand_list = 0
            for row in cur.fetchall():
                print(f"{row['zone_name']:<12} {row['total']:>5} {row['with_detail']:>7} {row['list_only']:>7}")
                grand_total += row['total']
                grand_detail += row['with_detail']
                grand_list += row['list_only']
            print("-" * 35)
            print(f"{'合计':<12} {grand_total:>5} {grand_detail:>7} {grand_list:>7}")

            # 类型分布
            print("\n按类型分布:")
            cur2 = conn.execute("""
                SELECT category_name, COUNT(*) as cnt
                FROM quests GROUP BY category_name ORDER BY cnt DESC
            """)
            for row in cur2.fetchall():
                print(f"  {row['category_name']:<10} {row['cnt']}")

            # 阵营分布
            print("\n按阵营分布:")
            cur3 = conn.execute("""
                SELECT faction_name, COUNT(*) as cnt
                FROM quests GROUP BY faction_name ORDER BY cnt DESC
            """)
            for row in cur3.fetchall():
                name = row['faction_name'] if row['faction_name'] else '未知'
                print(f"  {name:<10} {row['cnt']}")

        else:
            # 查询具体任务
            sql = "SELECT id, name, level, zone_name, category_name, faction_name, has_detail FROM quests WHERE 1=1"
            params = []
            if args.zone is not None:
                sql += " AND zone_id = ?"
                params.append(args.zone)
            if args.qtype is not None:
                sql += " AND type_id = ?"
                params.append(args.qtype)
            sql += " ORDER BY level, id"
            sql += f" LIMIT {args.limit}"

            cur = conn.execute(sql, params)
            rows = cur.fetchall()
            if not rows:
                print("没有符合条件的数据。请先运行: python main.py quests")
                return 1

            print(f"{'ID':>6} {'名称':<28} {'等级':>4} {'区域':<10} {'类型':<8} {'阵营':<6} {'详情':>4}")
            print("-" * 75)
            for r in rows:
                detail = "✅" if r['has_detail'] else "❌"
                print(f"{r['id']:>6} {r['name']:<28} {r['level']:>4} "
                      f"{r['zone_name']:<10} {r['category_name']:<8} "
                      f"{r['faction_name']:<6} {detail:>4}")
            print(f"\n共 {len(rows)} 条记录")

    finally:
        conn.close()
    return 0


def cli():
    """CLI 入口"""
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "quests":
        total = asyncio.run(cmd_quests(args))
        sys.exit(0 if total is not None and total > 0 else 1)
    elif args.command == "query":
        ret = cmd_query(args)
        sys.exit(ret)
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    cli()
