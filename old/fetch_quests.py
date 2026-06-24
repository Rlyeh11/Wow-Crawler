"""

TBC 60CJ

Questions URL
https://tbc.60cj.com/quests?p=1

"""
import asyncio
import csv
import json
import os
import re
import httpx
from urllib.parse import urljoin
from bs4 import BeautifulSoup

CSV_FILE = "tbc_quests.csv"
CSV_HEADER = [
    "quest_id", "name_cn", "name_en",
    "quest_level", "required_level", "type", "faction",
    "reward_items", "reward_is_choice", "gold_copper",
    "location",
]


class TBCQuestsCrawler:

    host = "https://tbc.60cj.com"

    def __init__(self):
        self.client = httpx.AsyncClient()

    async def get_api(self, api, **kwargs):
        url = urljoin(self.host, api)
        return await self.client.get(url, **kwargs)

    @staticmethod
    def _parse_quest_row(tds: list) -> dict:
        """解析一行 7 列的 <td> -> quest dict"""
        # --- 名称 + ID ---
        name_cell = tds[0]
        links = name_cell.find_all("a")
        cn_name = links[0].get_text(strip=True) if len(links) > 0 else ""
        en_name = links[1].get_text(strip=True) if len(links) > 1 else ""
        quest_id = ""
        for a in links:
            href = a.get("href", "")
            if "/quest/" in href:
                quest_id = href.split("/quest/")[-1].split("?")[0]
                break

        # --- 任务等级 / 要求等级 / 类型 ---
        quest_lvl = tds[1].get_text(strip=True)
        req_lvl = tds[2].get_text(strip=True)
        quest_type = tds[3].get_text(strip=True)

        # --- 阵营 (根据图片 src 推断) ---
        faction_img = tds[4].find("img")
        faction = ""
        if faction_img:
            src = faction_img.get("src", "")
            if "ter0" in src:
                faction = "联盟"
            elif "ter1" in src:
                faction = "部落"
            elif "ter2" in src:
                faction = "双方"

        # --- 奖励 ---
        reward_cell = tds[5]
        reward_text = reward_cell.get_text(" ", strip=True)

        # 物品奖励
        reward_items = []
        for item_a in reward_cell.find_all("a", href=re.compile(r"/item/\d+")):
            item_id = item_a["href"].split("/item/")[-1].split("?")[0]
            # 数量在 <a> 后面紧跟的 <span class="fs-8"> 中
            qty_span = item_a.find_next_sibling("span", class_="fs-8")
            qty = qty_span.get_text(strip=True) if qty_span else "1"
            reward_items.append({"item_id": item_id, "quantity": qty})

        # 金钱奖励（格式：金钱： G S C）
        gold_match = re.search(r"金钱[：:]\s*([\d\s]+)", reward_text)
        gold_copper = None
        if gold_match:
            parts = re.findall(r"\d+", gold_match.group(1))
            if len(parts) >= 1:
                g = int(parts[0]) * 10000
                s = int(parts[1]) * 100 if len(parts) > 1 else 0
                c = int(parts[2]) if len(parts) > 2 else 0
                gold_copper = g + s + c

        # 是否选其一
        is_choice = "选其一" in reward_text

        # --- 归属地区 ---
        loc_link = tds[6].find("a")
        location = loc_link.get_text(strip=True) if loc_link else tds[6].get_text(strip=True)

        return {
            "quest_id": quest_id,
            "name_cn": cn_name,
            "name_en": en_name,
            "quest_level": quest_lvl,
            "required_level": req_lvl,
            "type": quest_type,
            "faction": faction,
            "reward_items": json.dumps(reward_items, ensure_ascii=False),
            "reward_is_choice": "是" if is_choice else "",
            "gold_copper": gold_copper,
            "location": location,
        }

    def parse_single_page(self, html_content):
        soup = BeautifulSoup(html_content, "lxml")
        trs = soup.select("table.table tr")
        results = []
        for tr in trs:
            tds = tr.find_all("td")
            if len(tds) == 7:
                results.append(self._parse_quest_row(tds))
        return results

    async def crawling_single_page(self, page):
        response = await self.get_api("/quests", params={"p": page})
        data = self.parse_single_page(response.text)
        return data

    async def crawling_all(self, start=1, end=None, csv_path=CSV_FILE):
        """
        爬取多页，每页解析完立即追加写入 CSV（mode='a'），
        即使中途报错也不会丢失已爬数据。
        """
        # 第一页：同时用来获取总页数
        page_data = await self.crawling_single_page(start)
        self._append_csv(page_data, csv_path, is_first=(start == 1))
        total = len(page_data)
        print(f"Page {start}: {len(page_data)} quests → {csv_path}")

        # 从第一页 HTML 中提取最大页码
        if end is None:
            html = (await self.get_api("/quests", params={"p": start})).text
            p_links = re.findall(r'href=[\'"][^\'"]*?p=(\d+)[\'"]', html)
            end = max(int(p) for p in p_links) if p_links else 1

        for p in range(start + 1, end + 1):
            page_data = await self.crawling_single_page(p)
            self._append_csv(page_data, csv_path)
            total += len(page_data)
            print(f"Page {p}: {len(page_data)} quests (累计 {total})")
            await asyncio.sleep(0.8)

        print(f"\n✅ 完成！共 {total} 条任务，已写入 {csv_path}")
        return total

    @staticmethod
    def _append_csv(rows: list[dict], path: str, is_first: bool = False):
        """将 rows 追加写入 CSV。is_first=True 时写入表头。"""
        file_exists = os.path.isfile(path)
        need_header = is_first or not file_exists or os.path.getsize(path) == 0
        with open(path, "a", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_HEADER)
            if need_header:
                writer.writeheader()
            for row in rows:
                writer.writerow(row)

    async def aclose(self):
        try:
            await self.client.aclose()
        except Exception:
            pass


if __name__ == '__main__':
    async def main():
        t = TBCQuestsCrawler()
        await t.crawling_all(1, 2)
        await t.aclose()

    asyncio.run(main())
