"""80.dvg.cn 任务列表页 + 详情页 HTML 解析器"""

import json
import re
from typing import Optional

from src.database.models import Quest


class DvgQuestParser:
    """解析 https://80.dvg.cn 的任务列表页和详情页"""

    # 阵营映射
    SIDE_MAP = {1: "联盟", 2: "部落", 3: "双方"}

    @classmethod
    def parse_list_page(cls, html: str, zone_id: int) -> list[Quest]:
        """
        解析列表页的 JavaScript Listview 数据，返回 Quest 列表

        数据格式: new Listview({"template":"quest",...,"data":[{...},...]})
        """
        idx = html.find('new Listview')
        if idx < 0:
            return []
        end_idx = html.find(');', idx)
        raw = html[idx + len('new Listview'): end_idx].strip()

        # 提取 data 数组（去掉前后的JS变量引用）
        data_match = re.search(r'"data":(\[.*?\])\s*,\s*"name"', raw, re.DOTALL)
        if not data_match:
            return []

        try:
            raw_data = json.loads(data_match.group(1))
        except json.JSONDecodeError:
            return []

        quests = []
        for item in raw_data:
            q = cls._parse_list_item(item, zone_id)
            if q:
                quests.append(q)
        return quests

    @classmethod
    def _parse_list_item(cls, item: dict, zone_id: int) -> Optional[Quest]:
        """解析列表页中的单个任务条目"""
        qid = item.get("id")
        name = item.get("name", "")
        if not qid or not name:
            return None

        # 金钱：铜板
        money = item.get("money", 0) or 0

        return Quest(
            quest_id=int(qid),
            name=name,
            level=item.get("level", 0) or 0,
            req_level=item.get("reqlevel", 0) or 0,
            zone_id=zone_id,
            type_id=item.get("type", 0) or 0,
            side_id=item.get("side", 0) or 0,
            xp=item.get("xp", 0) or 0,
            money=money,
            item_rewards=json.dumps(item.get("itemrewards", []), ensure_ascii=False),
            item_choices=json.dumps(item.get("itemchoices", []), ensure_ascii=False),
            rep_rewards=json.dumps(item.get("reprewards", []), ensure_ascii=False),
            flags=item.get("wflags", 0) or 0,
            # 冗余分类名
            zone_name=cls._zone_name(zone_id),
            category_name=cls._category_name(item.get("type", 0)),
            faction_name=cls.SIDE_MAP.get(item.get("side", 0), ""),
        )

    @classmethod
    def parse_detail_page(cls, html: str, quest: Quest) -> Quest:
        """
        解析详情页 HTML，提取 任务引导 / 描述 / 进行 / 完成 文本。
        返回更新后的 Quest 对象。
        """
        quest.has_detail = True

        # 提取「任务引导」（h1标题后，<h3>描述</h3>前的文本）
        objectives = cls._extract_objectives(html)
        if objectives:
            quest.objectives = objectives

        # 提取「描述」内容（中文标题）
        description = cls._extract_section(html, "描述")
        if description:
            quest.description = description

        # 提取「进行」内容
        progress = cls._extract_disclosure(html, "disclosure-progress")
        if progress:
            quest.progress = progress

        # 提取「完成」内容
        completion = cls._extract_disclosure(html, "disclosure-completion")
        if completion:
            quest.completion = completion

        return quest

    @classmethod
    def _extract_objectives(cls, html: str) -> str:
        """
        提取任务目标/引导文本。
        位置：<h1>任务名称</h1> 之后，<h3>描述</h3> 之前。
        """
        # 找到 g_pageInfo script 后的第一个 h1（即任务标题）
        script_end = html.find('</script>', html.find('g_pageInfo'))
        if script_end < 0:
            return ""
        after_script = html[script_end:]

        h1_match = re.search(r'<h1>(.*?)</h1>', after_script)
        desc_match = re.search(r'<h3>\s*描述\s*</h3>', after_script)
        if not h1_match or not desc_match:
            return ""

        between = after_script[h1_match.end():desc_match.start()]
        # 去掉HTML标签
        between_clean = re.sub(r'<[^>]+>', '', between)
        between_clean = re.sub(r'\s+', ' ', between_clean).strip()
        between_clean = between_clean.replace('&lt;', '<').replace('&gt;', '>')
        between_clean = between_clean.replace('&amp;', '&').replace('&nbsp;', ' ')
        # 合并多余空格
        between_clean = re.sub(r' {2,}', ' ', between_clean)
        between_clean = re.sub(r'//', '', between_clean)
        return between_clean.strip()

    @classmethod
    def has_detail_page(cls, html: str) -> bool:
        """检查详情页是否存在（非404）"""
        return "页面未找到" not in html and "cannot be found" not in html

    # ── 内部辅助方法 ──

    @classmethod
    def _extract_section(cls, html: str, h3_text: str) -> str:
        """提取指定 h3 标题后的文本内容"""
        pattern = rf'<h3>\s*{re.escape(h3_text)}\s*</h3>'
        m = re.search(pattern, html)
        if not m:
            return ""

        start = m.end()
        # 找到下一个 h3 或 pad 或 disclosure
        next_markers = [
            html.find('<h3>', start),
            html.find('id="disclosure-', start),
            html.find('<div class="pad">', start),
        ]
        next_markers = [p for p in next_markers if p > 0]
        end = min(next_markers) if next_markers else start + 500

        content = html[start:end]
        # 去掉HTML标签
        content = re.sub(r'<[^>]+>', '', content)
        content = re.sub(r'\s+', ' ', content).strip()
        # 替换HTML实体
        content = content.replace('&lt;', '<').replace('&gt;', '>')
        content = content.replace('&amp;', '&').replace('&nbsp;', ' ')
        content = re.sub(r' {2,}', ' ', content)
        return content.strip()

    @classmethod
    def _extract_disclosure(cls, html: str, disclosure_id: str) -> str:
        """提取 disclosure 隐藏区块的文本"""
        pattern = rf'id="{re.escape(disclosure_id)}"'
        m = re.search(pattern, html)
        if not m:
            return ""

        # 找到对应的 div 内容
        div_start = html.find('>', m.end()) + 1
        div_end = html.find('</div>', div_start)
        if div_end < 0:
            return ""

        content = html[div_start:div_end]
        content = re.sub(r'<[^>]+>', '', content)
        content = re.sub(r'\s+', ' ', content).strip()
        content = content.replace('&lt;', '<').replace('&gt;', '>')
        content = content.replace('&amp;', '&').replace('&nbsp;', ' ')
        content = re.sub(r' {2,}', ' ', content)
        return content.strip()

    @classmethod
    def extract_items(cls, html: str) -> list[dict]:
        """
        从列表页 HTML 中提取 g_items 数据。
        返回: [{"id": int, "name": str, "quality": int, "icon": str}, ...]
        """
        match = re.search(
            r'var _ = g_items;(.*?)(?=var _ = g_quests|\$\(function|</script>)',
            html, re.DOTALL,
        )
        if not match:
            return []

        items = []
        for item_id, data_str in re.findall(r'_\[(\d+)\]\s*=\s*(\{[^}]+\})', match.group(1)):
            try:
                data = json.loads(data_str)
                items.append({
                    "id": int(item_id),
                    "name": data.get("name_zhcn", ""),
                    "quality": data.get("quality", 0),
                    "icon": data.get("icon", ""),
                })
            except json.JSONDecodeError:
                continue
        return items

    @classmethod
    def _zone_name(cls, zone_id: int) -> str:
        from src.database.models import ZONES
        return ZONES.get(zone_id, "")

    @classmethod
    def _category_name(cls, type_id: int) -> str:
        from src.database.models import CATEGORIES
        return CATEGORIES.get(type_id, "普通")
