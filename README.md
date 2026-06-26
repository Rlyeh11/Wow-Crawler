# WoW 数据爬虫

魔兽世界任务数据爬取工具（数据源: https://db.nfuwow.com/80）

## 功能

- 爬取 6 个区域（北郡山谷/艾尔文森林/西部荒野/暮色森林/荆棘谷/燃烧平原）的任务数据
- 获取任务完整信息：引导/描述/进行/完成文本、NPC、系列任务链
- SQLite 数据库存储，按区域/类型/阵营分类
- **物品/装备数据**：176 个物品（含名称/品质/图标）
- **NPC 数据**：127 个 NPC（含名称）
- **CLI 导出 CSV**：中文表头，字段/区域可筛选，支持物品名解析
- **Web 后台管理界面**：双数据源切换，仪表盘 + 导出页 + 实时爬虫进度

## 已爬取数据

| 区域 | 总数 | 有引导/描述 |
|------|:---:|:----------:|
| 北郡山谷 | 16 | 16 |
| 暮色森林 | 78 | 77 |
| 艾尔文森林 | 37 | 36 |
| 荆棘谷 | 121 | 115 |
| 西部荒野 | 35 | 35 |
| 燃烧平原 | 24 | 19 |
| **合计** | **311** | **298** |

**物品**: 176 个 ｜ **NPC**: 127 个 ｜ **详情页覆盖率**: 100%

## 快速开始

```bash
# 安装依赖
uv sync

# 爬取全部6个区域
uv run python main.py nfuwow

# 提取物品/NPC数据
uv run python main.py nfuwow --items
uv run python main.py nfuwow --npcs

# 查看统计
uv run python main.py query --stats

# CLI 导出 CSV（中文表头）
uv run python main.py export -o data/export.csv --with-items
uv run python main.py export --fields id,name,objectives,item_choices --zone 12

# Web 后台
uv run python main.py web              # 生产模式
uv run python main.py web --dev        # 开发模式（热加载）
```

## CLI 子命令一览

| 命令 | 说明 |
|------|------|
| `nfuwow` | 爬取任务数据（新版主力，db.nfuwow.com/80） |
| `nfuwow --items` | 仅提取物品数据（不重复爬任务） |
| `nfuwow --npcs` | 补充 NPC 名称数据 |
| `quests` | 爬取任务数据（旧版 80.dvg.cn） |
| `query --stats` | 查看统计信息 |
| `query --zone 12` | 查询特定区域任务 |
| `items` | 提取物品数据（旧版） |
| `items --stats` | 物品统计 |
| `export` | 导出数据（中文表头） |
| `export --with-items` | 导出时解析物品名称和图标URL |
| `export --fields id,name,item_choices` | 选择字段导出 |
| `web` | 启动 Web 后台 |

## Web 后台界面

```
http://localhost:8000
```

| 页面 | 说明 |
|------|------|
| `/` 仪表盘 | 各区域统计、启动/停止爬虫、实时进度条 |
| `/export` 导出 | 数据源切换 + 区域/字段勾选 → 一键下载 CSV |

**数据源切换**：
- 新版 nfuwow（6区域，20字段，含NPC/系列任务）
- 旧版 80.dvg.cn（5区域，16字段）

## 项目结构

```
wow-crawler/
├── main.py                # CLI 入口
├── pyproject.toml         # 项目配置（uv）
├── AGENTS.md              # 项目说明（AI 阅读用）
├── docs/git_commit.md     # Git 提交规范
├── data/
│   ├── tbc_quests.db      # 旧 80.dvg.cn 数据
│   └── nfuwow_quests.db   # 新版 nfuwow 数据 ← 主力
├── src/
│   ├── crawlers/
│   │   └── nfuwow_quests.py  # 新版爬虫
│   ├── database/
│   │   ├── db.py           # SQLite 建表/连接/迁移
│   │   └── models.py       # 数据模型 + 字典表
│   ├── parsers/
│   │   └── nfuwow_parser.py # 新版解析器
│   ├── web/
│   │   ├── server.py       # FastAPI 应用
│   │   ├── crawl_state.py  # 爬虫进度管理
│   │   ├── templates/      # Jinja2 模板
│   │   └── static/         # CSS
│   └── config/
│       └── settings.py     # 配置常量
├── old/                    # 原始脚本参考
├── pyproject.toml
└── uv.lock
```

## 数据库结构

### quests 表（任务主表）
| 字段 | 说明 |
|------|------|
| id | 任务ID（主键） |
| name | 任务名称（中文） |
| name_en | 英文名 |
| level / req_level | 等级 / 要求等级 |
| zone_id → zones | 所属区域（导出时自动转名称） |
| type_id → categories | 任务类型 |
| side_id → factions | 阵营 |
| xp / money | 经验 / 金钱(铜板) |
| item_rewards / item_choices | JSON: [[item_id, qty], ...] |
| rep_rewards | 声望奖励（导出时自动转名称） |
| objectives | 任务目标/引导 |
| description | 任务描述 |
| progress | 进行文本 |
| completion | 完成文本 |
| start_npc → npcs | 接取NPC |
| end_npc → npcs | 完成NPC |
| series_ids | 系列任务链 [prev, current, next, ...] |

### 字典表
| 表 | 内容 |
|----|------|
| **zones** | 9=北郡山谷, 10=暮色森林, 12=艾尔文森林, 33=荆棘谷, 40=西部荒野, 46=燃烧平原 |
| **categories** | 0=普通, 1=组队, 41=PvP, 81=地下城 |
| **factions** | 1=联盟, 2=部落, 3=双方 |
| **rep_factions** | 14个声望势力（暴风城、奥格瑞玛、银色黎明等）|

## 任务分类

- **按区域**: 6 个野外区域
- **按类型**: 普通 / 组队 / PvP / 地下城
- **按阵营**: 联盟 / 部落 / 双方
- **按详情**: 有引导(298) / 仅列表(13)

## 导出字段

| 分组 | 字段 | 说明 |
|------|------|------|
| 基本信息 | ID / 任务名称 / 等级 / 要求等级 | |
| 分类 | 区域(自动转名称) / 区域名称 / 类型 / 阵营 | zone_id 导出时自动转中文 |
| 奖励 | 经验 / 金钱 / 物品奖励 / 可选物品 / 声望奖励(自动转名称) | rep_rewards 自动转"暴风城" |
| 任务详情 | 任务引导 / 描述 / 进行文本 / 完成文本 | |
| 扩展(nfuwow) | 英文名 / 接取NPC / 完成NPC / 系列任务ID | 仅新版数据源可用 |

## 图标 URL 格式

```
https://wow.zamimg.com/images/wow/icons/medium/{icon_name}.jpg
https://wow.zamimg.com/images/wow/icons/large/{icon_name}.jpg
https://wow.zamimg.com/images/wow/icons/small/{icon_name}.jpg
```
