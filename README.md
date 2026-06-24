# TBC/WLK 数据爬虫

魔兽世界任务数据爬取工具（数据源: https://80.dvg.cn）

## 功能

- 爬取 5 个区域（艾尔文森林/西部荒野/暮色森林/荆棘谷/燃烧平原）的任务数据
- 获取任务基本信息 + 详情页引导/描述/进行/完成文本
- SQLite 数据库存储，按区域/类型/阵营分类
- **CLI 导出 CSV**，支持字段选择和区域筛选
- **Web 后台管理界面**，实时显示爬虫进度，可视化导出

## 已爬取数据

| 区域 | 总数 | 有引导/描述 |
|------|:---:|:----------:|
| 暮色森林 | 78 | 30 |
| 艾尔文森林 | 37 | 14 |
| 荆棘谷 | 121 | 37 |
| 西部荒野 | 35 | 8 |
| 燃烧平原 | 24 | 5 |
| **合计** | **295** | **94** |

## 快速开始

```bash
# 安装依赖
uv sync

# 爬取全部5个区域
uv run python main.py quests

# 爬取单个区域
uv run python main.py quests --zone 12

# 查看统计数据
uv run python main.py query --stats

# 查询任务列表
uv run python main.py query --limit 10

# CLI 导出 CSV
uv run python main.py export -o data/export.csv
uv run python main.py export --fields id,name,level,objectives,description --zone 12

# 启动 Web 后台（浏览器打开 http://localhost:8000）
uv run python main.py web
```

## Web 后台界面

```
http://localhost:8000/
```

| 页面 | 说明 |
|------|------|
| `/` 仪表盘 | 各区域统计卡片、启动/停止爬虫、实时进度条 |
| `/export` 导出 | 勾选区域和字段 → 一键下载 CSV |

## CLI 子命令

| 命令 | 说明 |
|------|------|
| `quests` | 爬取任务数据 |
| `query --stats` | 查看统计信息 |
| `query --zone 12` | 查询特定区域任务 |
| `export -o file.csv` | 导出数据为 CSV |
| `web` | 启动 Web 后台管理界面 |

## 项目结构

```
tbc-crawler/
├── main.py                # CLI 入口
├── pyproject.toml         # 项目配置（uv）
├── AGENTS.md              # 项目说明（AI 阅读用）
├── docs/
│   └── git_commit.md      # Git 提交规范
├── data/
│   └── tbc_quests.db      # SQLite 数据库
├── src/
│   ├── crawlers/
│   │   └── dvg_quests.py  # 80.dvg.cn 爬虫
│   ├── database/
│   │   ├── db.py          # SQLite 连接/建表/迁移
│   │   └── models.py      # 数据模型 + 字典表
│   ├── parsers/
│   │   └── dvg_parser.py  # 80.dvg.cn 解析器
│   ├── web/
│   │   ├── server.py      # FastAPI 应用
│   │   ├── crawl_state.py # 爬虫进度管理
│   │   ├── templates/     # Jinja2 模板
│   │   └── static/        # 静态资源
│   └── config/
│       └── settings.py    # 配置常量
├── old/                   # 原始脚本（参考）
├── pyproject.toml
└── uv.lock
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
| item_rewards / item_choices / rep_rewards | 奖励(JSON) |
| **objectives** | 任务目标/引导文本 |
| **description** | 任务描述 |
| **progress** | 进行文本 |
| **completion** | 完成文本 |
| has_detail | 是否有详情页 |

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

## 导出字段

分组选择导出：
- **基本信息**: ID / 任务名称 / 等级 / 要求等级
- **分类**: 区域 / 类型 / 阵营
- **奖励**: 经验 / 金钱 / 物品奖励 / 可选物品 / 声望奖励
- **任务详情**: 任务引导 / 描述 / 进行文本 / 完成文本
