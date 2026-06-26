"""SQLite 数据库模型定义"""

from dataclasses import dataclass, field
from typing import Optional

# ──────────────────────────────────────────────
# 区域 / 类型 / 阵营 字典
# ──────────────────────────────────────────────

ZONES: dict[int, str] = {
    9: "北郡山谷",
    10: "暮色森林",
    12: "艾尔文森林",
    33: "荆棘谷",
    40: "西部荒野",
    46: "燃烧平原",
}

CATEGORIES: dict[int, str] = {
    0: "普通",
    1: "组队",
    21: "职业",
    41: "PvP",
    62: "团队",
    81: "地下城",
    82: "世界事件",
    83: "传说",
    84: "护送",
    85: "英雄",
    88: "团队（10人）",
    89: "团队（25人）",
}

FACTIONS: dict[int, str] = {
    1: "联盟",
    2: "部落",
    3: "双方",
}


# ──────────────────────────────────────────────
# 任务数据模型
# ──────────────────────────────────────────────

@dataclass
class Quest:
    """任务完整数据模型"""
    quest_id: int
    name: str                     # 中文名（优先），英文名兜底
    name_en: str = ""             # 英文名
    level: int = 0
    req_level: int = 0
    zone_id: int = 0
    type_id: int = 0
    side_id: int = 0
    xp: int = 0
    money: int = 0
    item_rewards: str = ""        # JSON: [[item_id, qty], ...]
    item_choices: str = ""        # JSON: [[item_id, qty], ...]
    rep_rewards: str = ""         # JSON: [[faction_id, rep], ...]
    flags: int = 0

    # 详情页数据
    objectives: str = ""          # 任务目标/引导
    description: str = ""         # 任务描述
    progress: str = ""            # 进行文本
    completion: str = ""          # 完成文本
    start_npc: Optional[int] = None   # 接取NPC ID
    end_npc: Optional[int] = None     # 完成NPC ID
    series_ids: str = ""          # JSON: [prev_id, current_id, next_id, ...]
    has_detail: bool = False

    # 冗余分类名
    zone_name: str = ""
    category_name: str = ""
    faction_name: str = ""


# ──────────────────────────────────────────────
# NPC 数据模型
# ──────────────────────────────────────────────

@dataclass
class Npc:
    """NPC 数据模型"""
    npc_id: int
    name: str = ""
    name_en: str = ""
