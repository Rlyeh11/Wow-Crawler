# TBC/WLK 任务数据爬虫

## 项目定位

爬取 **80.dvg.cn**（魔兽世界 WLK 数据库）的任务数据，存入 SQLite 数据库，支持按区域/类型/阵营分类查询、Web 后台管理、CSV 导出。

## 目录结构

```
tbc-crawler/
├── main.py                  # CLI 入口（argparse）
│   ├── quests               # 爬取任务
│   ├── query                # 查询已爬数据
│   ├── export               # CSV 导出
│   ├── items                # 提取物品数据
│   └── web                  # 启动 Web 后台
│
├── src/
│   ├── crawlers/
│   │   └── dvg_quests.py    # 80.dvg.cn 爬虫（含进度回调）
│   │
│   ├── database/
│   │   ├── db.py            # SQLite 建表/连接/迁移
│   │   └── models.py        # 数据模型 + 字典表
│   │
│   ├── parsers/
│   │   └── dvg_parser.py    # 80.dvg.cn 解析器（列表页+详情页+物品）
│   │
│   ├── web/                 # Web 后台界面
│   │   ├── server.py        # FastAPI 应用 + API 端点
│   │   ├── crawl_state.py   # 爬虫进度状态管理
│   │   ├── templates/       # Jinja2 模板
│   │   │   ├── dashboard.html  # 仪表盘
│   │   │   └── export.html     # 导出页
│   │   └── static/
│   │       └── style.css    # 样式
│   │
│   └── config/
│       └── settings.py      # 请求超时 / 翻页间隔
│
├── data/                    # 数据输出目录
│   └── tbc_quests.db        # SQLite 数据库
│
├── old/                     # 原始脚本备份
├── docs/
│   └── git_commit.md        # Git 提交规范
├── AGENTS.md                # 本文档
├── pyproject.toml           # 依赖管理（uv）
└── uv.lock                  # 锁定依赖版本
```

## 核心数据流

```
80.dvg.cn 列表页
  └─→ DvgQuestParser.parse_list_page()
       └─→ 提取 quest_id, name, level, side, type, xp, money, item_rewards, ...
            └─→ Quest 数据模型
                 │
80.dvg.cn 详情页（逐个请求, 0.8s 间隔）
  └─→ DvgQuestParser.parse_detail_page()
       └─→ 提取 objectives / description / progress / completion
            └─→ Quest (补充详情)
                 │
                 ↓
            SQLite quests 表 (INSERT OR REPLACE)
                 │
80.dvg.cn 列表页（g_items JS 数据）
  └─→ DvgQuestParser.extract_items()
       └─→ 提取 item_id, name_zhcn, quality, icon
            └─→ SQLite items 表
```

## 数据库结构

### quests 表（任务主表）
| 字段 | 来源 | 说明 |
|------|------|------|
| id | 列表页 | 任务 ID（主键） |
| name | 列表页 | 任务名称（中文） |
| level / req_level | 列表页 | 任务等级 / 要求等级 |
| zone_id → zones | 列表页 | 所属区域 |
| type_id → categories | 列表页 | 任务类型 |
| side_id → factions | 列表页 | 阵营 |
| xp / money | 列表页 | 经验 / 金钱（铜板） |
| item_rewards / item_choices | 列表页 | JSON: [[item_id, qty], ...] |
| rep_rewards | 列表页 | JSON: [[faction_id, rep], ...] |
| objectives | 详情页 | 任务目标/引导文本 |
| description | 详情页 | 任务描述 |
| progress | 详情页 | 进行文本 |
| completion | 详情页 | 完成文本 |
| has_detail | - | 是否有详情页（0/1） |

### items 表（物品/装备）
| 字段 | 来源 | 说明 |
|------|------|------|
| id | 列表页 g_items | 物品 ID（主键） |
| name | 列表页 g_items | 物品名称（中文） |
| quality | 列表页 g_items | 品质（1=白, 2=绿, 3=蓝, 4=紫） |
| icon | 列表页 g_items | 图标名（如 inv_sword_25） |
| source | - | 数据来源（list/detail） |

### 字典表
- **zones**: 12=艾尔文森林, 40=西部荒野, 10=暮色森林, 33=荆棘谷, 46=燃烧平原
- **categories**: 0=普通, 1=组队, 41=PvP, 81=地下城
- **factions**: 1=联盟, 2=部落, 3=双方

### 表关系

```
quests.item_rewards → JSON: [[item_id, qty], ...]
quests.item_choices → JSON: [[item_id, qty], ...]
       │  通过 JSON 中的 item_id 关联
       ▼
items.id → name, quality, icon
```

**注意**：`item_choices` 是扁平数组。如果任务有多个选择组（如两个"三选一"），
网站提供的数据也是合并到一个数组中，无法区分分组。

## 当前数据量

| 区域 | 任务数 | 有引导/描述 |
|------|:-----:|:----------:|
| 暮色森林 | 78 | 30 |
| 艾尔文森林 | 37 | 14 |
| 荆棘谷 | 121 | 37 |
| 西部荒野 | 35 | 8 |
| 燃烧平原 | 24 | 5 |
| **合计** | **295** | **94** |

**物品**: 156 个（白色 65 / 绿色 85 / 蓝色 5）

## 常用命令

```bash
# 爬取全部5个区域
uv run python main.py quests

# 查看统计
uv run python main.py query --stats

# 提取物品数据
uv run python main.py items
uv run python main.py items --stats

# CLI 导出 CSV
uv run python main.py export -o data/export.csv
uv run python main.py export --fields id,name,objectives,item_choices --with-items

# 启动 Web 后台
uv run python main.py web                    # 生产模式
uv run python main.py web --dev              # 开发模式（热加载）
```

## Web 后台界面

启动后访问 `http://localhost:8000`

### 仪表盘 `/`
- 各区域统计卡片
- 爬虫启动/停止，实时进度条
- 当前正在爬取的任务名

### 导出页 `/export`
- 按区域勾选
- 按字段分组勾选（基本信息/分类/奖励/任务详情）
- **包含物品名称和图标**（勾选后 item_rewards/item_choices 解析为结构化 JSON）
  ```
  [
    {"id": 4656, "qty": 5, "name": "小南瓜",
     "icon": "inv_misc_food_25",
     "icon_url": "https://wow.zamimg.com/images/wow/icons/medium/inv_misc_food_25.jpg"}
  ]
  ```
- 图标来源：wow.zamimg.com 官方 CDN

### API 端点
| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/stats` | GET | 数据库统计 |
| `/api/progress` | GET | 爬虫实时进度 |
| `/api/crawl/start` | POST | 启动爬取 |
| `/api/crawl/stop` | POST | 停止爬取 |
| `/api/export` | POST | 导出 CSV（支持 with_items） |
| `/api/fields` | GET | 可用字段列表 |

## 关键设计决策

1. **数据源选用 80.dvg.cn**（WLK 库），按需求方要求
2. **SQLite 存储**，支持分类查询和后续扩展
3. **INSERT OR REPLACE** 策略，重爬不会产生重复数据
4. **0.8s 请求间隔**，防止被封
5. **详情页逐个请求**，部分经典旧世任务 404 不影响爬取
6. **Web 后台用 FastAPI + Jinja2 + 原生 JS**，无前端构建步骤
7. **物品从列表页 g_items JS 提取**，156 个物品 100% 覆盖
8. **图标使用 wow.zamimg.com CDN**，格式 `/medium/{icon}.jpg`
9. **Git commit 禁止 emoji**，参见 `docs/git_commit.md`

## 可扩展方向

- [ ] 装备/物品爬虫（独立于任务的物品详情）
- [ ] Docker 部署
- [ ] 定时自动爬取任务
- [ ] 更多区域扩展
