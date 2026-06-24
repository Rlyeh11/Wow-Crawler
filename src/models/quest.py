"""任务数据模型"""

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class RewardItem:
    """奖励物品"""
    item_id: str
    quantity: str = "1"


@dataclass
class Quest:
    """TBC 任务数据模型，与 CSV 列一一对应"""
    quest_id: str = ""
    name_cn: str = ""
    name_en: str = ""
    quest_level: str = ""
    required_level: str = ""
    type: str = ""
    faction: str = ""
    reward_items: list[RewardItem] = field(default_factory=list)
    reward_is_choice: bool = False
    gold_copper: Optional[int] = None  # 金钱（铜板）
    location: str = ""

    def to_csv_dict(self) -> dict:
        """转为 CSV 行字典（保持与旧版 CSV 兼容）"""
        import json

        items_json = json.dumps(
            [{"item_id": i.item_id, "quantity": i.quantity} for i in self.reward_items],
            ensure_ascii=False,
        )
        return {
            "quest_id": self.quest_id,
            "name_cn": self.name_cn,
            "name_en": self.name_en,
            "quest_level": self.quest_level,
            "required_level": self.required_level,
            "type": self.type,
            "faction": self.faction,
            "reward_items": items_json,
            "reward_is_choice": "是" if self.reward_is_choice else "",
            "gold_copper": self.gold_copper,
            "location": self.location,
        }

    @classmethod
    def from_csv_dict(cls, row: dict) -> "Quest":
        """从 CSV 行字典恢复 Quest 对象"""
        import json

        items_raw = row.get("reward_items", "[]")
        try:
            items_data = json.loads(items_raw) if items_raw else []
        except json.JSONDecodeError:
            items_data = []

        reward_items = [RewardItem(item_id=i["item_id"], quantity=i.get("quantity", "1"))
                        for i in items_data]

        gold_raw = row.get("gold_copper")
        gold = int(gold_raw) if gold_raw and gold_raw.strip() else None

        return cls(
            quest_id=row.get("quest_id", ""),
            name_cn=row.get("name_cn", ""),
            name_en=row.get("name_en", ""),
            quest_level=row.get("quest_level", ""),
            required_level=row.get("required_level", ""),
            type=row.get("type", ""),
            faction=row.get("faction", ""),
            reward_items=reward_items,
            reward_is_choice=row.get("reward_is_choice", "") == "是",
            gold_copper=gold,
            location=row.get("location", ""),
        )
