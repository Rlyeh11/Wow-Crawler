"""TBC 任务爬虫"""

import asyncio
from typing import Optional

from src.config.settings import (
    QUEST_CSV_FILENAME,
    QUEST_CSV_HEADER,
    DATA_DIR,
    PAGE_INTERVAL,
)
from src.crawlers.base import BaseCrawler
from src.parsers.quest_parser import QuestParser
from src.storage.csv_writer import CsvWriter


class QuestCrawler(BaseCrawler):
    """
    TBC 任务爬虫。
    爬取 https://tbc.60cj.com/quests 分页列表页的任务信息。
    """

    def __init__(self, output_dir: str = DATA_DIR):
        super().__init__()
        self.parser = QuestParser()
        self.output_dir = output_dir
        self.writer = CsvWriter(
            filepath=f"{output_dir}/{QUEST_CSV_FILENAME}",
            fieldnames=QUEST_CSV_HEADER,
        )

    async def crawl_single_page(self, page: int) -> list[dict]:
        """爬取单页并返回 CSV 行数据"""
        response = await self.get("/quests", params={"p": page})
        quests = self.parser.parse_page(response.text)
        return [q.to_csv_dict() for q in quests]

    async def crawl(
        self,
        start: int = 1,
        end: Optional[int] = None,
        max_pages: Optional[int] = None,
    ) -> int:
        """
        爬取多页任务数据，逐页追加写入 CSV。

        Args:
            start: 起始页码
            end: 结束页码（不含）或 None 自动检测总页数
            max_pages: 限制最大爬取页数（方便测试）

        Returns:
            总爬取数
        """
        # 先爬第一页（同时获取总页数）
        if end is None:
            first_page_html = (await self.get("/quests", params={"p": start})).text
            max_page = self.parser.extract_max_page(first_page_html) or start
            quests_page1 = self.parser.parse_page(first_page_html)
            end = max_page + 1
        else:
            quests_page1 = await self._fetch_and_parse(start)
            end = end + 1  # 转为开区间

        # 写入第一页
        rows = [q.to_csv_dict() for q in quests_page1]
        self.writer.write(rows, is_first=True)
        total = len(rows)
        print(f"Page {start}: {len(rows)} quests")

        # 计算实际要爬的页数范围
        actual_end = end
        if max_pages is not None:
            actual_end = min(start + max_pages, end)

        for p in range(start + 1, actual_end):
            rows = await self.crawl_single_page(p)
            self.writer.write(rows)
            total += len(rows)
            print(f"Page {p}: {len(rows)} quests (累计 {total})")
            await asyncio.sleep(PAGE_INTERVAL)

        print(f"\n✅ 完成！共 {total} 条任务")
        return total

    async def _fetch_and_parse(self, page: int) -> list:
        """请求并解析单页"""
        response = await self.get("/quests", params={"p": page})
        return self.parser.parse_page(response.text)

    async def close(self) -> None:
        self.writer.close()
        await super().close()
