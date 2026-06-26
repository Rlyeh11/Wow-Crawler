# WoW 任务数据爬虫

## 项目定位

爬取 **db.nfuwow.com/80**（魔兽世界 WLK 数据库，含 NPC/系列任务）的任务数据。旧版 80.dvg.cn 代码完整保留可切换。，存入 SQLite 数据库，支持按区域/类型/阵营分类查询、Web 后台管理、CSV 导出。

## 目录结构

```
wow-crawler/
├── main.py                  # CLI 入口（argparse）
│   ├── quests               # 爬取任务（旧版 80.dvg.cn）
│   ├── nfuwow               # 爬取任务（新版 db.nfuwow.com/80）
│   ├── query                # 查询已爬数据
│   ├── export               # CSV 导出
│   ├── items                # 提取物品数据
│   └── web                  # 启动 Web 后台
│
├── src/
│   ├── crawlers/
│   │   ├── base.py          # [旧] 抽象基类
│   │   ├── quests.py        # [旧] tbc.60cj.com 爬虫
│   │   ├── dvg_quests.py    # [旧] 80.dvg.cn 爬虫
│   │   └── nfuwow_quests.py # [新] db.nfuwow.com/80 爬虫 ← 主力
│   │
│   ├── database/
│   │   ├── db.py            # SQLite 建表/连接/迁移
│   │   └── models.py        # 数据模型 + 字典表
│   │
│   ├── parsers/
│   │   ├── quest_parser.py  # [旧] 60cj 解析器
│   │   ├── dvg_parser.py    # [旧] 80.dvg.cn 解析器
│   │   └── nfuwow_parser.py # [新] db.nfuwow.com/80 解析器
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
│   ├── tbc_quests.db        # 旧 80.dvg.cn 数据库
│   └── nfuwow_quests.db     # 新版 nfuwow 数据库 ← 主力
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
db.nfuwow.com/80 列表页
  └─→ NfuwowQuestParser.parse_list_page()
       └─→ 提取 quest_id, name(name_en), level, side, type, xp, money, ...
            └─→ Quest 数据模型
                 │
db.nfuwow.com/80 详情页（逐个请求, 0.8s 间隔）
  └─→ NfuwowQuestParser.parse_detail_page()
       └─→ 提取 objectives / description / progress / completion
            start_npc / end_npc / series_ids
            └─→ Quest (补充详情)
                 │
                 ↓
            SQLite quests 表 (INSERT OR REPLACE)
                 │
db.nfuwow.com/80 列表页（g_items JS 数据）
  └─→ NfuwowQuestParser.extract_items()
       └─→ 提取 item_id, name_zhcn, quality, icon
            └─→ SQLite items 表
```

## 数据库结构

### quests 表（任务主表）
| 字段 | 来源 | 说明 |
|------|------|------|
| id | 列表页 | 任务 ID（主键） |
| name | 列表页 | 任务名称（中文，Accept-Language 协商） |
| name_en | 列表页 | 英文任务名 |
| level / req_level | 列表页 | 任务等级 / 要求等级 |
| zone_id → zones | 列表页 | 所属区域 |
| type_id → categories | 列表页 | 任务类型 |
| side_id → factions | 列表页 | 阵营 |
| xp / money | 列表页 | 经验 / 金钱（铜板） |
| item_rewards / item_choices | 列表页 | JSON: [[item_id, qty], ...] |
| rep_rewards | 列表页 | 声望奖励 JSON: [[faction_id, rep], ...] |
| objectives | 详情页 | 任务目标/引导文本 |
| description | 详情页 | 任务描述 |
| progress | 详情页 | 进行文本 |
| completion | 详情页 | 完成文本 |
| start_npc | 详情页 | 接取NPC ID → npcs 表 |
| end_npc | 详情页 | 完成NPC ID → npcs 表 |
| series_ids | 详情页 | 系列任务链 JSON: [prev_id, current_id, next_id, ...] |
| has_detail | - | 是否有详情页（0/1） |

### items 表（物品/装备）
| 字段 | 来源 | 说明 |
|------|------|------|
| id | 列表页 g_items | 物品 ID（主键） |
| name | 列表页 g_items | 物品名称（中文） |
| quality | 列表页 g_items | 品质（1=白, 2=绿, 3=蓝, 4=紫） |
| icon | 列表页 g_items | 图标名（如 inv_sword_25） |
| source | - | 数据来源（list/detail） |

### npcs 表
| 字段 | 来源 | 说明 |
|------|------|------|
| id | 详情页 infobox | NPC ID（主键） |
| name | NPC 详情页 | NPC 中文名 |
| name_en | NPC 详情页 | NPC 英文名 |

### 字典表
| 表 | 内容 |
|----|------|
| **zones** | 9=北郡山谷, 10=暮色森林, 12=艾尔文森林, 33=荆棘谷, 40=西部荒野, 46=燃烧平原 |
| **categories** | 0=普通, 1=组队, 41=PvP, 81=地下城 |
| **factions** | 1=联盟, 2=部落, 3=双方 |
| **rep_factions** | 14 个声望势力（暴风城、奥格瑞玛、银色黎明等）|

### 表关系

```
quests.item_rewards → JSON: [[item_id, qty], ...]
quests.item_choices → JSON: [[item_id, qty], ...]
       │  通过 JSON 中的 item_id 关联
       ▼
items.id → name, quality, icon
```

**注意**：`item_choices` 是扁平数组。如果任务有多个选择组（如两个"三选一"），网站提供的数据也是合并到一个数组中，无法区分分组。

## 当前数据量

| 区域 | 任务数 | 有引导/描述 |
|------|:-----:|:----------:|
| 北郡山谷 | 16 | 16 |
| 暮色森林 | 78 | 77 |
| 艾尔文森林 | 37 | 36 |
| 荆棘谷 | 121 | 115 |
| 西部荒野 | 35 | 35 |
| 燃烧平原 | 24 | 19 |
| **合计** | **311** | **298** |

**物品**: 176 个
**NPC**: 127 个

## 常用命令

```bash
# 爬取全部6个区域（nfuwow 新版，主力）
uv run python main.py nfuwow

# 查看统计
uv run python main.py query --stats

# 提取物品数据（补爬，不重复爬任务）
uv run python main.py nfuwow --items

# 提取 NPC 名称
uv run python main.py nfuwow --npcs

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
- **数据源切换**：新版 nfuwow（20字段） / 旧版 80.dvg.cn（16字段）
- 区域筛选：按数据源动态加载
- 按字段分组勾选（基本信息/分类/奖励/任务详情/扩展信息）
- 导出表头自动使用中文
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
| `/api/stats` | GET | 数据库统计（支持 source 参数） |
| `/api/sources` | GET | 可用数据源列表 |
| `/api/progress` | GET | 爬虫实时进度 |
| `/api/crawl/start` | POST | 启动爬取 |
| `/api/crawl/stop` | POST | 停止爬取 |
| `/api/export` | POST | 导出 CSV（支持 with_items / source） |
| `/api/fields` | GET | 可用字段列表（支持 source 参数） |

## 关键设计决策

1. **数据源选用 db.nfuwow.com/80**（WLK 库），通过 Accept-Language 请求头获取中文名
2. **SQLite 存储**，支持分类查询和后续扩展
3. **INSERT OR REPLACE** 策略，重爬不会产生重复数据
4. **0.8s 请求间隔**，防止被封
5. **详情页逐个请求**，部分经典旧世任务 404 不影响爬取
6. **Web 后台用 FastAPI + Jinja2 + 原生 JS**，无前端构建步骤
7. **物品从列表页 g_items JS 提取**，176 个物品 100% 覆盖
8. **图标使用 wow.zamimg.com CDN**，格式 `/medium/{icon}.jpg`
9. **Git commit 禁止 emoji**，参见 `docs/git_commit.md`
10. **双数据源架构**，新旧数据库独立文件，互不干扰
11. **所有请求添加 `&domain=cn&power` 参数**，与网站实际 URL 一致

## 导出字段分组

| 分组 | 字段 |
|------|------|
| 基本信息 | ID, 任务名称, 等级, 要求等级 |
| 分类 | 区域ID(自动转名称), 区域名称, 类型, 阵营 |
| 奖励 | 经验, 金钱(铜板), 物品奖励, 可选物品, 声望奖励(自动转名称) |
| 任务详情 | 任务引导, 描述, 进行文本, 完成文本 |
| 扩展信息(nfuwow) | 英文名, 接取NPC, 完成NPC, 系列任务ID |

## 可扩展方向

- [ ] 装备/物品爬虫（独立于任务的物品详情）
- [ ] Docker 部署
- [ ] 定时自动爬取任务
- [ ] 更多区域扩展
