# TBC/WLK 数据爬虫

魔兽世界任务数据爬取工具（数据源: https://80.dvg.cn）

## 功能

- 爬取 5 个区域（艾尔文森林/西部荒野/暮色森林/荆棘谷/燃烧平原）的任务数据
- 获取任务基本信息 + 详情页引导/描述/进行/完成文本
- SQLite 数据库存储，按区域/类型/阵营分类
- **物品/装备数据**：从列表页提取 156 个物品（含名称/品质/图标）
- **CLI 导出 CSV**：支持字段选择、区域筛选、物品名称解析
- **Web 后台管理界面**：仪表盘 + 导出页 + 实时爬虫进度

## 已爬取数据

| 区域 | 总数 | 有引导/描述 |
|------|:---:|:----------:|
| 暮色森林 | 78 | 30 |
| 艾尔文森林 | 37 | 14 |
| 荆棘谷 | 121 | 37 |
| 西部荒野 | 35 | 8 |
| 燃烧平原 | 24 | 5 |
| **合计** | **295** | **94** |

**物品**: 156 个（白色 65 / 绿色 85 / 蓝色 5）

## 快速开始

```bash
# 安装依赖
uv sync

# 爬取全部5个区域
uv run python main.py quests

# 提取物品数据
uv run python main.py items

# 查看统计
uv run python main.py query --stats
uv run python main.py items --stats

# CLI 导出 CSV
uv run python main.py export -o data/export.csv --with-items

# Web 后台
uv run python main.py web              # 生产模式
uv run python main.py web --dev        # 开发模式（热加载）
```

## CLI 子命令一览

| 命令 | 说明 |
|------|------|
| `quests` | 爬取任务数据 |
| `query --stats` | 查看统计信息 |
| `items` | 提取物品/装备数据 |
| `items --stats` | 物品统计（品质分布、引用排行） |
| `export -o file.csv` | 导出数据 |
| `export --with-items` | 导出时解析物品名称和图标URL |
| `export --fields id,name,item_choices` | 选择字段导出 |
| `web` | 生产模式启动 Web |
| `web --dev` | 开发模式（代码修改自动重启） |

## Web 后台界面

```
http://localhost:8000
```

| 页面 | 说明 |
|------|------|
| `/` 仪表盘 | 各区域统计、启动/停止爬虫、实时进度条 |
| `/export` 导出 | 勾选区域和字段 → 一键下载 CSV |

**导出选项：**
- 勾选「包含物品名称和图标」后，`item_rewards` / `item_choices` 输出为：
  ```json
  [
    {"id": 4656, "qty": 5, "name": "小南瓜",
     "icon": "inv_misc_food_25",
     "icon_url": "https://wow.zamimg.com/images/wow/icons/medium/inv_misc_food_25.jpg"}
  ]
  ```

## 项目结构

```
tbc-crawler/
├── main.py                # CLI 入口
├── pyproject.toml         # 依赖管理（uv）
├── AGENTS.md              # 项目说明（AI 阅读用）
├── docs/git_commit.md     # Git 提交规范
├── data/
│   └── tbc_quests.db      # SQLite 数据库
├── src/
│   ├── crawlers/
│   │   └── dvg_quests.py  # 80.dvg.cn 爬虫
│   ├── database/
│   │   ├── db.py          # SQLite 建表/连接/迁移
│   │   └── models.py      # 数据模型 + 字典表
│   ├── parsers/
│   │   └── dvg_parser.py  # 解析器（列表页+详情页+物品）
│   ├── web/
│   │   ├── server.py      # FastAPI 应用
│   │   ├── crawl_state.py # 爬虫进度管理
│   │   ├── templates/     # Jinja2 模板
│   │   └── static/        # CSS
│   └── config/
│       └── settings.py    # 配置常量
└── old/                   # 原始脚本
```

## 数据库结构

### quests 表
| 字段 | 说明 |
|------|------|
| id | 任务ID（主键） |
| name | 任务名称(中文) |
| level / req_level | 等级 / 要求等级 |
| zone_id → zones | 所属区域 |
| type_id → categories | 任务类型 |
| side_id → factions | 阵营 |
| xp / money | 经验 / 金钱(铜板) |
| item_rewards / item_choices | JSON: [[item_id, qty], ...] |
| objectives | 任务目标/引导文本 |
| description | 任务描述 |
| progress | 进行文本 |
| completion | 完成文本 |
| has_detail | 是否有详情页 |

### items 表
| 字段 | 说明 |
|------|------|
| id | 物品ID（主键） |
| name | 物品名称(中文) |
| quality | 品质（1=白, 2=绿, 3=蓝, 4=紫） |
| icon | 图标名（用于拼接 URL） |

### 字典表
| 表 | 内容 |
|----|------|
| **zones** | 12=艾尔文森林, 40=西部荒野, 10=暮色森林, 33=荆棘谷, 46=燃烧平原 |
| **categories** | 0=普通, 1=组队, 41=PvP, 81=地下城 |
| **factions** | 1=联盟, 2=部落, 3=双方 |

## 任务分类

- **按区域**: 5 个野外区域
- **按类型**: 普通(284) / 组队(8) / PvP(2) / 地下城(1)
- **按阵营**: 联盟(166) / 部落(29) / 双方(100)
- **按详情**: 有引导(94) / 仅列表(201)

## 物品品质分布

- **蓝色（精良）**: 5 件 — 弃灵之戒、弃灵新月斧、水晶法袍、尼姆布亚的秘法之杖、勇气勋章
- **绿色（优秀）**: 85 件 — 人民军之剑、人民军之拳、收割者的长袍等
- **白色（普通）**: 65 件 — 初级治疗药水、小南瓜等

## 图标 URL 格式

```
https://wow.zamimg.com/images/wow/icons/medium/{icon_name}.jpg
https://wow.zamimg.com/images/wow/icons/large/{icon_name}.jpg
https://wow.zamimg.com/images/wow/icons/small/{icon_name}.jpg
```

## 导出字段分组

| 分组 | 字段 |
|------|------|
| 基本信息 | ID, 任务名称, 等级, 要求等级 |
| 分类 | 区域, 类型, 阵营 |
| 奖励 | 经验, 金钱, 物品奖励, 可选物品, 声望奖励 |
| 任务详情 | 任务引导, 描述, 进行文本, 完成文本 |
