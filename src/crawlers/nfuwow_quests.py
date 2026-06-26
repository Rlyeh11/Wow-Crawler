"""db.nfuwow.com/80 任务爬虫

独立数据库: data/nfuwow_quests.db
"""

import asyncio
import json
from typing import Callable, Optional

import httpx

from src.config.settings import PAGE_INTERVAL, REQUEST_TIMEOUT
from src.database.db import get_connection, init_database, get_db_path, NFUWOW_DB, OLD_DB
from src.database.models import ZONES
from src.parsers.nfuwow_parser import NfuwowQuestParser


class NfuwowQuestCrawler:
    """爬取 https://db.nfuwow.com/80 的任务数据"""

    HOST = "https://db.nfuwow.com/80"

    def __init__(
        self,
        db_path: Optional[str] = None,
        progress_callback: Optional[Callable] = None,
    ):
        self.client = httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            },
        )
        self.parser = NfuwowQuestParser()
        self.db_path = db_path or get_db_path(NFUWOW_DB)
        self.progress_callback = progress_callback
        self._npc_cache: dict[int, str] = {}  # NPC ID → 中文名
        self._old_names: dict[int, str] = {}  # quest ID → 中文名（从旧库合并）

    def _emit(self, zone_name="", zone_total=0, zone_done=0, detail_found=0, current_name=""):
        if self.progress_callback:
            self.progress_callback(zone_name, zone_total, zone_done, detail_found, current_name)

    def _load_old_chinese_names(self):
        """从旧 80.dvg.cn 数据库加载中文任务名"""
        try:
            old_path = get_db_path(OLD_DB)
            import sqlite3
            conn = sqlite3.connect(old_path)
            cur = conn.execute("SELECT id, name FROM quests")
            self._old_names = {r[0]: r[1] for r in cur.fetchall()}
            conn.close()
            print(f"  从旧库加载 {len(self._old_names)} 个中文任务名")
        except Exception:
            pass

    async def crawl_zone(self, zone_id: int) -> int:
        """爬取单个区域"""
        zone_name = ZONES.get(zone_id, f"未知({zone_id})")
        print(f"\n{'='*50}")
        print(f"开始爬取: {zone_name} (zone_id={zone_id})")
        print(f"{'='*50}")

        self._emit(zone_name=zone_name)

        # 列表页
        list_url = f"{self.HOST}/?quests=0.{zone_id}&domain=cn&power"
        r = await self.client.get(list_url)
        quests = self.parser.parse_list_page(r.text, zone_id)

        # 合并中文名（旧库有则覆盖，仅当 nfuwow 返回的是英文时）
        # 注意：添加 Accept-Language 头后 nfuwow 直接返回中文，旧库合并已不再需要
        # 保留此逻辑作为降级方案，当 name==name_en（全是英文）时尝试从旧库合并
        for q in quests:
            if q.name == q.name_en and q.quest_id in self._old_names:
                q.name = self._old_names[q.quest_id]

        zone_total = len(quests)
        print(f"  列表页: {zone_total} 个任务")
        self._emit(zone_name=zone_name, zone_total=zone_total)
        if not quests:
            return 0

        # 详情页
        success = 0
        for i, quest in enumerate(quests, 1):
            url = f"{self.HOST}/?quest={quest.quest_id}&domain=cn&power"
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

        # 写库
        await self._save_to_db(quests)
        print(f"\n  ✅ {zone_name} 完成: {zone_total} 条")
        return zone_total

    async def crawl_all_zones(self, zone_ids: Optional[list[int]] = None, pre_total=0) -> int:
        """爬取多个区域"""
        if zone_ids is None:
            zone_ids = sorted(ZONES.keys())
        self._load_old_chinese_names()

        self._emit(zone_name="准备中...", zone_total=pre_total)
        total = 0
        for zid in zone_ids:
            total += await self.crawl_zone(zid)

        self._emit(current_name="全部完成")
        print(f"\n  全部完成！共 {total} 条")
        return total

    async def crawl_items(self) -> int:
        """提取物品数据"""
        all_items: dict[int, dict] = {}
        for zone_id in sorted(ZONES.keys()):
            url = f"{self.HOST}/?quests=0.{zone_id}&domain=cn&power"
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
            print(f"\n  物品表: {len(all_items)} 条")
        finally:
            conn.close()
        return len(all_items)

    async def populate_npcs(self) -> int:
        """从所有任务中提取 NPC ID 并补充名称"""
        # 收集所有不重复的 NPC ID
        all_npc_ids: set[int] = set()
        conn = get_connection(self.db_path)
        try:
            init_database(conn, has_npcs=True)
            cur = conn.execute(
                "SELECT DISTINCT start_npc FROM quests WHERE start_npc IS NOT NULL "
                "UNION SELECT DISTINCT end_npc FROM quests WHERE end_npc IS NOT NULL"
            )
            all_npc_ids = {r[0] for r in cur.fetchall()}
        finally:
            conn.close()

        print(f"\n发现 {len(all_npc_ids)} 个唯一 NPC ID")

        # 逐个爬取 NPC 详情页获取名称
        count = 0
        for nid in sorted(all_npc_ids):
            name_en = await self._fetch_npc_name(nid)
            if name_en:
                self._npc_cache[nid] = name_en
                count += 1
            if count % 20 == 0:
                print(f"  NPC 进度: {count}/{len(all_npc_ids)}")

        # 写入 npcs 表
        conn = get_connection(self.db_path)
        try:
            init_database(conn, has_npcs=True)
            cursor = conn.cursor()
            for nid, name_en in self._npc_cache.items():
                cursor.execute(
                    "INSERT OR REPLACE INTO npcs (id, name, name_en) VALUES (?, ?, ?)",
                    (nid, "", name_en),
                )
            conn.commit()
            print(f"  NPC 表: {count} 条")
        finally:
            conn.close()
        return count

    async def _fetch_npc_name(self, npc_id: int) -> Optional[str]:
        """从 NPC 详情页获取名称"""
        try:
            r = await self.client.get(f"{self.HOST}/?npc={npc_id}&domain=cn&power",
                                        headers={"Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"})
            if "页面未找到" in r.text:
                return None
            # 从 g_pageInfo 或 h1 取名称
            import re
            m = re.search(r'<h1>(.*?)</h1>', r.text)
            if m:
                return m.group(1).strip()
            m = re.search(r'"name":"([^"]+)"', r.text)
            if m:
                return m.group(1)
            return None
        except Exception:
            return None

    async def _save_to_db(self, quests: list) -> None:
        """写入 SQLite"""
        conn = get_connection(self.db_path)
        try:
            init_database(conn, has_npcs=True)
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
                        series_ids,
                        has_detail,
                        zone_name, category_name, faction_name
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    q.quest_id, q.name, q.name_en, q.level, q.req_level,
                    q.zone_id, q.type_id, q.side_id,
                    q.xp, q.money,
                    q.item_rewards, q.item_choices, q.rep_rewards,
                    q.flags,
                    q.objectives, q.description, q.progress, q.completion,
                    q.start_npc, q.end_npc,
                    q.series_ids,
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
