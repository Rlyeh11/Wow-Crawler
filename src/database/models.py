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

# 声望势力 ID → 中文名
REP_FACTIONS: dict[int, str] = {
    21: "藏宝海湾",
    47: "铁炉堡",
    68: "幽暗城",
    69: "达纳苏斯",
    72: "暴风城",
    76: "奥格瑞玛",
    87: "血帆海盗",
    169: "热砂港",
    469: "联盟",
    529: "银色黎明",
    530: "暗矛巨魔",
    577: "永望镇",
    911: "银月城",
    930: "埃索达",
}


# ──────────────────────────────────────────────
# 任务数据模型
# ──────────────────────────────────────────────

@dataclass
class Quest:
    """任务完整数据模型"""
    quest_id: int
    name: str                           # 任务名称（中文优先，英文兜底）
    name_en: str = ""                   # 英文任务名
    level: int = 0                      # 任务等级
    req_level: int = 0                  # 要求等级
    zone_id: int = 0                    # 所属区域ID → zones 表
    type_id: int = 0                    # 任务类型ID → categories 表（0=普通,1=组队,41=PvP,81=地下城）
    side_id: int = 0                    # 阵营ID → factions 表（1=联盟,2=部落,3=双方）
    xp: int = 0                         # 经验奖励
    money: int = 0                      # 金钱奖励（铜板）
    item_rewards: str = ""              # 物品奖励 JSON: [[item_id, qty], ...]
    item_choices: str = ""              # 可选物品 JSON: [[item_id, qty], ...]（多选一）
    rep_rewards: str = ""               # 声望奖励 JSON: [[faction_id, rep_points], ...]
                                        #   例：[[72, 250]] 表示暴风城声望+250
    flags: int = 0                      # 任务标志位

    # 详情页数据（从任务详情页爬取，部分任务可能没有）
    objectives: str = ""                # 任务目标/引导（如何完成任务）
    description: str = ""               # 任务描述（剧情背景故事）
    progress: str = ""                  # 进行中文本（NPC 催促玩家时的对话）
    completion: str = ""                # 完成文本（提交任务时 NPC 的对话）
    start_npc: Optional[int] = None     # 接取任务 NPC ID → npcs 表
    end_npc: Optional[int] = None       # 完成任务 NPC ID → npcs 表
    series_ids: str = ""                # 系列任务链 JSON: [前置任务ID, 当前ID, 后续ID, ...]
                                        #   例：[239, 11] 表示该任务是系列第2步，前置为239
    has_detail: bool = False            # 是否有详情页数据（0=仅列表, 1=有详情）

    # 冗余分类名（方便查询，无需 JOIN）
    zone_name: str = ""                 # 区域名
    category_name: str = ""             # 类型名
    faction_name: str = ""              # 阵营名


# ──────────────────────────────────────────────
# NPC 数据模型
# ──────────────────────────────────────────────

@dataclass
class Npc:
    """NPC 数据模型"""
    npc_id: int
    name: str = ""                      # NPC 中文名
    name_en: str = ""                   # NPC 英文名
