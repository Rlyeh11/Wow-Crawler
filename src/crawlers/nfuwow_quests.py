"""db.nfuwow.com/80 任务爬虫（独立于旧版 80.dvg.cn 爬虫）"""

import asyncio
from typing import Callable, Optional

import httpx

from src.config.settings import PAGE_INTERVAL, REQUEST_TIMEOUT
from src.database.db import get_connection, init_database
from src.database.models import ZONES
from src.parsers.nfuwow_parser import NfuwowQuestParser


class NfuwowQuestCrawler:
    """
    爬取 https://db.nfuwow.com/80 的任务数据。

    覆盖 6 个区域：北郡山谷(9)、暮色森林(10)、艾尔文森林(12)、
    荆棘谷(33)、西部荒野(40)、燃烧平原(46)
    """

    HOST = "https://db.nfuwow.com/80"

    def __init__(
        self,
        db_path: Optional[str] = None,
        progress_callback: Optional[Callable] = None,
    ):
        self.client = httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        self.parser = NfuwowQuestParser()
        self.db_path = db_path
        self.progress_callback = progress_callback

    def _emit(self, zone_name="", zone_total=0, zone_done=0, detail_found=0, current_name=""):
        if self.progress_callback:
            self.progress_callback(zone_name, zone_total, zone_done, detail_found, current_name)

    async def crawl_zone(self, zone_id: int) -> int:
        """爬取单个区域"""
        zone_name = ZONES.get(zone_id, f"未知({zone_id})")
        print(f"\n{'='*50}")
        print(f"开始爬取: {zone_name} (zone_id={zone_id})")
        print(f"{'='*50}")

        self._emit(zone_name=zone_name)

        # Step 1: 列表页
        list_url = f"{self.HOST}/?quests=0.{zone_id}"
        r = await self.client.get(list_url)
        quests = self.parser.parse_list_page(r.text, zone_id)
        zone_total = len(quests)
        print(f"  列表页: {zone_total} 个任务")

        self._emit(zone_name=zone_name, zone_total=zone_total)
        if not quests:
            return 0

        # Step 2: 逐个详情页
        success = 0
        for i, quest in enumerate(quests, 1):
            url = f"{self.HOST}/?quest={quest.quest_id}"
            try:
                r2 = await self.client.get(url)
                if self.parser.has_detail_page(r2.text):
                    quest = self.parser.parse_detail_page(r2.text, quest)
                    success += 1
                if i % 10 == 0 or i == len(quests):
                    print(f"  详情: {i}/{zone_total} (已获取 {success} 个)")
            except Exception as e:
                print(f"  ⚠️  ID={quest.quest_id}: {e}")

            self._emit(zone_name, zone_total, i, success, quest.name)
            await asyncio.sleep(PAGE_INTERVAL)

        # Step 3: 写库
        await self._save_to_db(quests)
        print(f"\n  ✅ {zone_name} 完成: {zone_total} 条")
        return zone_total

    async def crawl_all_zones(self, zone_ids: Optional[list[int]] = None, pre_total=0) -> int:
        """爬取多个区域"""
        if zone_ids is None:
            zone_ids = sorted(ZONES.keys())

        self._emit(zone_name="准备中...", zone_total=pre_total)
        total = 0
        for zid in zone_ids:
            total += await self.crawl_zone(zid)

        self._emit(current_name="全部完成")
        print(f"\n🎉 全部完成！共 {total} 条")
        return total

    async def crawl_items(self) -> int:
        """提取物品数据"""
        all_items: dict[int, dict] = {}
        for zone_id in sorted(ZONES.keys()):
            url = f"{self.HOST}/?quests=0.{zone_id}"
            try:
                r = await self.client.get(url)
                items = self.parser.extract_items(r.text)
                for item in items:
                    if item["id"] not in all_items and item["name"]:
                        all_items[item["id"]] = item
                print(f"  {ZONES[zone_id]}: {len(items)} 个物品")
            except Exception as e:
                print(f"  {ZONES[zone_id]}: 失败 {e}")

        conn = get_connection(self.db_path)
        try:
            init_database(conn)
            cursor = conn.cursor()
            for item in all_items.values():
                cursor.execute(
                    "INSERT OR REPLACE INTO items (id, name, quality, icon, source) VALUES (?, ?, ?, ?, 'list')",
                    (item["id"], item["name"], item["quality"], item["icon"]),
                )
            conn.commit()
            print(f"\n物品表: {len(all_items)} 条")
        finally:
            conn.close()
        return len(all_items)

    async def _save_to_db(self, quests: list) -> None:
        """写入 SQLite"""
        conn = get_connection(self.db_path)
        try:
            init_database(conn)
            cursor = conn.cursor()
            for q in quests:
                cursor.execute("""
                    INSERT OR REPLACE INTO quests (
                        id, name, name_en, level, req_level,
                        zone_id, type_id, side_id,
                        xp, money,
                        item_rewards, item_choices, rep_rewards,
                        flags,
                        objectives, description, progress, completion,
                        start_npc, end_npc,
                        prev_quest_id, next_quest_id,
                        has_detail,
                        zone_name, category_name, faction_name
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    q.quest_id, q.name, q.name_en, q.level, q.req_level,
                    q.zone_id, q.type_id, q.side_id,
                    q.xp, q.money,
                    q.item_rewards, q.item_choices, q.rep_rewards,
                    q.flags,
                    q.objectives, q.description, q.progress, q.completion,
                    q.start_npc, q.end_npc,
                    q.prev_quest_id, q.next_quest_id,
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
