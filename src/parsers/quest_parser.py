"""TBC 任务列表页 HTML 解析器"""

import re
from typing import Optional

from bs4 import BeautifulSoup, Tag

from src.models.quest import Quest, RewardItem


class QuestParser:
    """解析 https://tbc.60cj.com/quests 页面中的任务表格"""

    @staticmethod
    def parse_page(html_content: str) -> list[Quest]:
        """解析单个页面的 HTML，返回 Quest 列表"""
        soup = BeautifulSoup(html_content, "lxml")
        trs = soup.select("table.table tr")
        results: list[Quest] = []
        for tr in trs:
            tds = tr.find_all("td")
            if len(tds) == 7:
                quest = QuestParser._parse_row(tds)
                results.append(quest)
        return results

    @staticmethod
    def extract_max_page(html_content: str) -> Optional[int]:
        """从分页 HTML 中提取最大页码"""
        p_links = re.findall(r'href=[\'"][^\'"]*?p=(\d+)[\'"]', html_content)
        if p_links:
            return max(int(p) for p in p_links)
        return None

    @staticmethod
    def _parse_row(tds: list[Tag]) -> Quest:
        """解析一行 7 列的 <td> -> Quest 对象"""
        quest = Quest()

        # --- 名称 + ID ---
        name_cell = tds[0]
        links = name_cell.find_all("a")
        quest.name_cn = links[0].get_text(strip=True) if len(links) > 0 else ""
        quest.name_en = links[1].get_text(strip=True) if len(links) > 1 else ""
        for a in links:
            href = a.get("href", "")
            if "/quest/" in href:
                quest.quest_id = href.split("/quest/")[-1].split("?")[0]
                break

        # --- 任务等级 / 要求等级 / 类型 ---
        quest.quest_level = tds[1].get_text(strip=True)
        quest.required_level = tds[2].get_text(strip=True)
        quest.type = tds[3].get_text(strip=True)

        # --- 阵营（根据图片 src 推断） ---
        faction_img = tds[4].find("img")
        if faction_img:
            src = faction_img.get("src", "")
            if "ter0" in src:
                quest.faction = "联盟"
            elif "ter1" in src:
                quest.faction = "部落"
            elif "ter2" in src:
                quest.faction = "双方"

        # --- 奖励 ---
        reward_cell = tds[5]
        reward_text = reward_cell.get_text(" ", strip=True)

        # 物品奖励
        for item_a in reward_cell.find_all("a", href=re.compile(r"/item/\d+")):
            item_id = item_a["href"].split("/item/")[-1].split("?")[0]
            qty_span = item_a.find_next_sibling("span", class_="fs-8")
            qty = qty_span.get_text(strip=True) if qty_span else "1"
            quest.reward_items.append(RewardItem(item_id=item_id, quantity=qty))

        # 金钱奖励（格式：金钱： G S C）
        gold_match = re.search(r"金钱[：:]\s*([\d\s]+)", reward_text)
        if gold_match:
            parts = re.findall(r"\d+", gold_match.group(1))
            if len(parts) >= 1:
                g = int(parts[0]) * 10000
                s = int(parts[1]) * 100 if len(parts) > 1 else 0
                c = int(parts[2]) if len(parts) > 2 else 0
                quest.gold_copper = g + s + c

        # 是否选其一
        quest.reward_is_choice = "选其一" in reward_text

        # --- 归属地区 ---
        loc_link = tds[6].find("a")
        quest.location = loc_link.get_text(strip=True) if loc_link else tds[6].get_text(strip=True)

        return quest
