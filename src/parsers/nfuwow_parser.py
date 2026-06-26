"""db.nfuwow.com/80 任务列表页 + 详情页解析器

与 80.dvg.cn 同属 Aowow 系，数据结构类似但更完整。

列表页: 新增 name_en 字段
详情页: 新增 NPC信息 / 任务系列(前置/后续)
"""

import json
import re
from typing import Optional

from src.database.models import Quest


class NfuwowQuestParser:
    """解析 https://db.nfuwow.com/80 的任务数据"""

    SIDE_MAP = {1: "联盟", 2: "部落", 3: "双方"}

    # ── 列表页 ──

    @classmethod
    def parse_list_page(cls, html: str, zone_id: int) -> list[Quest]:
        """解析列表页 Listview 数据"""
        idx = html.find("new Listview")
        if idx < 0:
            return []
        end_idx = html.find(");", idx)
        raw = html[idx + len("new Listview"): end_idx].strip()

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
        """解析单个列表条目"""
        qid = item.get("id")
        name = item.get("name", "")
        if not qid or not name:
            return None

        money = item.get("money", 0) or 0

        return Quest(
            quest_id=int(qid),
            name=name,
            name_en=item.get("name_en", ""),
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
            zone_name=cls._zone_name(zone_id),
            category_name=cls._category_name(item.get("type", 0)),
            faction_name=cls.SIDE_MAP.get(item.get("side", 0), ""),
        )

    # ── 详情页 ──

    @classmethod
    def has_detail_page(cls, html: str) -> bool:
        """检查详情页是否存在"""
        return "页面未找到" not in html and "cannot be found" not in html

    @classmethod
    def parse_detail_page(cls, html: str, quest: Quest) -> Quest:
        """
        解析详情页，提取：
        - objectives: 任务目标
        - description: 任务描述
        - progress: 进行文本
        - completion: 完成文本
        - start_npc / end_npc: 接取/完成NPC ID
        - prev_quest_id / next_quest_id: 前置/后续任务
        """
        quest.has_detail = True

        # 目标（h1 和 Description 之间）
        obj = cls._extract_objectives(html)
        if obj:
            quest.objectives = obj

        # 描述（中英文标题均可）
        desc = cls._extract_section(html, "Description")
        if not desc:
            desc = cls._extract_section(html, "描述")
        if desc:
            quest.description = desc

        # 进行/完成
        progress = cls._extract_disclosure(html, "disclosure-progress")
        if progress:
            quest.progress = progress
        completion = cls._extract_disclosure(html, "disclosure-completion")
        if completion:
            quest.completion = completion

        # NPC 信息 (从 infobox Markup 中提取)
        start_npc, end_npc = cls._extract_npcs(html)
        quest.start_npc = start_npc
        quest.end_npc = end_npc

        # 系列任务 ID 列表 (从 Series 表提取)
        series_ids = cls._extract_quest_chain(html, quest.quest_id)
        if series_ids:
            quest.series_ids = json.dumps(series_ids)

        return quest

    # ── 提取方法 ──

    @classmethod
    def _extract_objectives(cls, html: str) -> str:
        """提取任务目标文本

        nfuwow 的 objectives 在 infobox 之后、第一个 <h3> 之前。
        它是裸露文本（不在特定标签内），通常位于最后一个 </div> 附近。
        """
        infobox_end = html.find("</table>", html.find('class="infobox"'))
        if infobox_end < 0:
            return ""

        after_box = html[infobox_end + 8:]

        # 找到第一个 h3 或 iconlist table 作为结束标记
        h3_pos = after_box.find("<h3>")
        icon_pos = after_box.find('<table class="iconlist"')
        markers = [p for p in [h3_pos, icon_pos] if p > 0]
        end_pos = min(markers) if markers else len(after_box)

        section = after_box[:end_pos]
        # 去掉 HTML 标签
        text = re.sub(r"<[^>]+>", " ", section)
        text = re.sub(r"\s+", " ", text).strip()

        # 去掉已知的垃圾文本
        for junk in ["Screenshots", "ss_appendSticky", "Wowhead", "Links",
                     "英文名", "复制成功", "中文代码", "英文代码", "复制", "！",
                     "Opens Quests", r"\d+ [A-Z]\w+ [A-Z]\w+"]:
            text = text.replace(junk, " ")

        text = re.sub(r"\s+", " ", text).strip()

        # 清理已知前缀：去掉 quest 名 + 复制按钮相关的垃圾
        # 策略：找到最后一个 "成功" 或 "！" 后的内容作为开始
        for sep in ["成功！", "复制成功", "！", "成功"]:
            idx = text.rfind(sep)
            if idx >= 0:
                text = text[idx + len(sep):]
                break

        # 去掉 "//" 后缀
        text = re.sub(r"\s*//.*$", "", text)
        # 去掉 "Opens Quests" 前缀（任务系列信息）
        text = re.sub(r"^Opens Quests\s+\d+\s+[A-Za-z].*?(?=[A-Z])", "", text)
        # 去掉开头残留的数字序列（如 "1 Investigate 2 Simple Letter..."）
        text = re.sub(r"^\d+\s+[A-Za-z].*?(?=[A-Z][a-z])", "", text)

        text = text.strip()
        text = text.replace("&lt;", "<").replace("&gt;", ">")
        text = text.replace("&amp;", "&").replace("&nbsp;", " ")
        return text

    @classmethod
    def _extract_section(cls, html: str, heading: str) -> str:
        """提取指定标题后的文本"""
        pattern = rf"<h3>\s*{re.escape(heading)}\s*</h3>"
        m = re.search(pattern, html)
        if not m:
            return ""
        start = m.end()
        next_markers = [
            html.find("<h3>", start),
            html.find('id="disclosure-', start),
            html.find('<div class="pad">', start),
        ]
        next_markers = [p for p in next_markers if p > 0]
        end = min(next_markers) if next_markers else start + 500

        content = html[start:end]
        content = re.sub(r"<[^>]+>", "", content)
        content = re.sub(r"\s+", " ", content).strip()
        content = content.replace("&lt;", "<").replace("&gt;", ">")
        content = content.replace("&amp;", "&").replace("&nbsp;", " ")
        return content

    @classmethod
    def _extract_disclosure(cls, html: str, disclosure_id: str) -> str:
        """提取 disclosure 隐藏块文本"""
        pattern = rf'id="{re.escape(disclosure_id)}"'
        m = re.search(pattern, html)
        if not m:
            return ""
        div_start = html.find(">", m.end()) + 1
        div_end = html.find("</div>", div_start)
        if div_end < 0:
            return ""
        content = html[div_start:div_end]
        content = re.sub(r"<[^>]+>", "", content)
        content = re.sub(r"\s+", " ", content).strip()
        content = content.replace("&lt;", "<").replace("&gt;", ">")
        content = content.replace("&amp;", "&").replace("&nbsp;", " ")
        return content

    @classmethod
    def _extract_npcs(cls, html: str) -> tuple[Optional[int], Optional[int]]:
        """从 infobox Markup 中提取接取/完成NPC ID"""
        # 找 Markup.printHtml 中的 npc 引用
        npc_ids = re.findall(r"\[npc=(\d+)\]", html)
        if len(npc_ids) >= 1:
            start = int(npc_ids[0])
        else:
            start = None
        if len(npc_ids) >= 2:
            end = int(npc_ids[1])
        else:
            end = start  # 同一个NPC
        return start, end

    @classmethod
    def _extract_quest_chain(cls, html: str, current_qid: int) -> list[int]:
        """
        从 Series 表中提取整条任务链的 ID 列表。

        Series 表格式:
          1. <a href="?quest=239">前置任务名</a>
          2. <b>当前任务名</b>  (当前任务)
          3. <a href="?quest=107">后续任务名</a>

        Returns:
            完整链路的 ID 数组，如 [239, current_qid, 107]
            不存在系列则返回空列表
        """
        series_start = html.find('id="infobox-series"')
        if series_start < 0:
            return []

        series_end = html.find("</table>", series_start)
        if series_end < 0:
            return []
        series_html = html[series_start:series_end]

        # 找所有链接任务
        linked = re.findall(r'<a href="\?quest=(\d+)"', series_html)
        chain = [int(q) for q in linked]

        # 找当前任务位置（<b> 标记）
        bold_match = re.search(r"<b>", series_html)
        if not bold_match:
            return chain  # 没有 bold 时返回全部链接

        # 计算 bold 前的链接数
        before_bold = series_html[:bold_match.start()]
        prev_count = len(re.findall(r'<a href="\?quest=\d+"', before_bold))

        # 构建完整链路: 前置 + 当前 + 后续
        result = []
        if prev_count > 0:
            result.extend(chain[:prev_count])
        result.append(current_qid)
        if prev_count < len(chain):
            result.extend(chain[prev_count:])

        return result

    # ── 物品提取 ──

    @classmethod
    def extract_items(cls, html: str) -> list[dict]:
        """从列表页 g_items 提取物品数据"""
        match = re.search(
            r'var _ = g_items;(.*?)(?=var _ = g_quests|\$\(function|</script>)',
            html, re.DOTALL,
        )
        if not match:
            return []

        items = []
        for item_id, data_str in re.findall(r"_\[(\d+)\]\s*=\s*(\{[^}]+\})", match.group(1)):
            try:
                data = json.loads(data_str)
                # nfuwow 的字段名与 80.dvg.cn 可能不同
                items.append({
                    "id": int(item_id),
                    "name": data.get("name_zhcn") or data.get("name", ""),
                    "quality": data.get("quality", 0),
                    "icon": data.get("icon", ""),
                })
            except json.JSONDecodeError:
                continue
        return items

    # ── 辅助 ──

    @classmethod
    def _zone_name(cls, zone_id: int) -> str:
        from src.database.models import ZONES
        return ZONES.get(zone_id, "")

    @classmethod
    def _category_name(cls, type_id: int) -> str:
        from src.database.models import CATEGORIES
        return CATEGORIES.get(type_id, "普通")
