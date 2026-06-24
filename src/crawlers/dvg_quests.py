"""80.dvg.cn 任务爬虫"""

import asyncio
from typing import Callable, Optional

import httpx

from src.config.settings import PAGE_INTERVAL, REQUEST_TIMEOUT
from src.database.db import get_connection, init_database
from src.database.models import ZONES
from src.parsers.dvg_parser import DvgQuestParser


class DvgQuestCrawler:
    """
    爬取 https://80.dvg.cn 的任务数据。

    流程：
    1. 列表页 → 提取全部任务基本信息
    2. 逐个任务 → 请求详情页 → 提取描述/进行/完成文本
    3. 写入 SQLite（INSERT OR IGNORE 防重复）
    """

    HOST = "https://80.dvg.cn"

    def __init__(
        self,
        db_path: Optional[str] = None,
        progress_callback: Optional[Callable] = None,
    ):
        """
        Args:
            db_path: 数据库路径
            progress_callback: 进度回调，签名 (zone_name, zone_total, zone_done, detail_found, current_name)
        """
        self.client = httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        self.parser = DvgQuestParser()
        self.db_path = db_path
        self.progress_callback = progress_callback

    def _emit_progress(self, zone_name: str = "", zone_total: int = 0,
                       zone_done: int = 0, detail_found: int = 0,
                       current_name: str = ""):
        """发出进度回调"""
        if self.progress_callback:
            self.progress_callback(zone_name, zone_total, zone_done, detail_found, current_name)

    async def crawl_zone(self, zone_id: int) -> int:
        """
        爬取单个区域的全部任务。

        Args:
            zone_id: 区域 ID（12=艾尔文森林, 40=西部荒野, etc.）

        Returns:
            爬取的任务数
        """
        zone_name = ZONES.get(zone_id, f"未知区域({zone_id})")
        print(f"\n{'='*50}")
        print(f"开始爬取: {zone_name} (zone_id={zone_id})")
        print(f"{'='*50}")

        self._emit_progress(zone_name=zone_name, zone_done=0)

        # ── Step 1: 列表页 ──
        list_url = f"{self.HOST}/?quests=0.{zone_id}"
        print(f"  列表页: {list_url}")
        r = await self.client.get(list_url)
        quests = self.parser.parse_list_page(r.text, zone_id)
        zone_total = len(quests)
        print(f"  列表页获取: {zone_total} 个任务")

        self._emit_progress(zone_name=zone_name, zone_total=zone_total, zone_done=0)

        if not quests:
            return 0

        # ── Step 2: 逐个取详情页 ──
        success_count = 0
        for i, quest in enumerate(quests, 1):
            detail_url = f"{self.HOST}/?quest={quest.quest_id}"
            quest_name = quest.name
            try:
                r2 = await self.client.get(detail_url)
                if self.parser.has_detail_page(r2.text):
                    quest = self.parser.parse_detail_page(r2.text, quest)
                    success_count += 1
                # 进度
                if i % 10 == 0 or i == len(quests):
                    print(f"  详情进度: {i}/{zone_total} (已获取 {success_count} 个详情)")
            except Exception as e:
                print(f"  详情失败 ID={quest.quest_id}: {e}")

            self._emit_progress(zone_name, zone_total, i, success_count, quest_name)
            await asyncio.sleep(PAGE_INTERVAL)

        # ── Step 3: 写入数据库 ──
        await self._save_to_db(quests)

        print(f"\n  {zone_name} 完成: {zone_total} 条写入数据库")
        return zone_total

    async def crawl_all_zones(self, zone_ids: Optional[list[int]] = None,
                              pre_total: int = 0) -> int:
        """爬取指定区域列表（默认全部5个区域）"""
        if zone_ids is None:
            zone_ids = sorted(ZONES.keys())

        self._emit_progress(zone_name="准备中...", zone_total=pre_total, zone_done=0)

        total = 0
        for zid in zone_ids:
            count = await self.crawl_zone(zid)
            total += count

        self._emit_progress(zone_name="", zone_total=total, zone_done=total, current_name="全部完成")
        print(f"\n全部完成！共 {total} 条任务")
        return total

    async def crawl_items(self) -> int:
        """
        从所有区域列表页提取物品数据，写入 items 表。
        """
        all_items: dict[int, dict] = {}

        for zone_id in sorted(ZONES.keys()):
            list_url = f"{self.HOST}/?quests=0.{zone_id}"
            try:
                r = await self.client.get(list_url)
                items = self.parser.extract_items(r.text)
                for item in items:
                    iid = item["id"]
                    if iid not in all_items and item["name"]:
                        all_items[iid] = item
                print(f"  {ZONES[zone_id]}: 提取 {len(items)} 个物品")
            except Exception as e:
                print(f"  {ZONES[zone_id]}: 失败 {e}")

        # 保存到数据库
        conn = get_connection(self.db_path)
        try:
            init_database(conn)
            cursor = conn.cursor()
            for item in all_items.values():
                cursor.execute("""
                    INSERT OR REPLACE INTO items (id, name, quality, icon, source)
                    VALUES (?, ?, ?, ?, 'list')
                """, (item["id"], item["name"], item["quality"], item["icon"]))
            conn.commit()
            print(f"\n物品表写入完成: {len(all_items)} 条")
        finally:
            conn.close()

        return len(all_items)

    async def _save_to_db(self, quests: list) -> None:
        """将 Quest 列表写入 SQLite"""
        conn = get_connection(self.db_path)
        try:
            init_database(conn)
            cursor = conn.cursor()

            for q in quests:
                cursor.execute("""
                    INSERT OR REPLACE INTO quests (
                        id, name, level, req_level,
                        zone_id, type_id, side_id,
                        xp, money,
                        item_rewards, item_choices, rep_rewards,
                        flags,
                        objectives, description, progress, completion,
                        has_detail,
                        zone_name, category_name, faction_name
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    q.quest_id, q.name, q.level, q.req_level,
                    q.zone_id, q.type_id, q.side_id,
                    q.xp, q.money,
                    q.item_rewards, q.item_choices, q.rep_rewards,
                    q.flags,
                    q.objectives, q.description, q.progress, q.completion,
                    1 if q.has_detail else 0,
                    q.zone_name, q.category_name, q.faction_name,
                ))
            conn.commit()
        finally:
            conn.close()

    async def close(self) -> None:
        try:
            await self.client.aclose()
        except Exception:
            pass
