"""站点配置与常量"""

# 目标站点
HOST = "https://tbc.60cj.com"

# 请求配置
REQUEST_TIMEOUT = 30  # 单次请求超时（秒）
PAGE_INTERVAL = 0.8  # 翻页间隔（秒），避免被封

# 输出配置
CSV_ENCODING = "utf-8-sig"  # 带 BOM 的 UTF-8，Excel 友好
DATA_DIR = "data"

# CSV 列定义
QUEST_CSV_FILENAME = "tbc_quests.csv"
QUEST_CSV_HEADER = [
    "quest_id",
    "name_cn",
    "name_en",
    "quest_level",
    "required_level",
    "type",
    "faction",
    "reward_items",
    "reward_is_choice",
    "gold_copper",
    "location",
]
