# TBC/WLK 数据爬虫

魔兽世界任务数据爬取工具（数据源: https://80.dvg.cn）

## 已爬取数据

| 区域 | 任务数 | 有详情描述 |
|------|-------|----------|
| 暮色森林 | 78 | 31 |
| 艾尔文森林 | 37 | 14 |
| 荆棘谷 | 121 | 43 |
| 西部荒野 | 35 | 8 |
| 燃烧平原 | 24 | 5 |
| **合计** | **295** | **101** |

## 快速开始

```bash
# 安装依赖
uv sync

# 爬取全部5个区域
uv run python main.py quests

# 爬取单个区域（12=艾尔文森林）
uv run python main.py quests --zone 12

# 查看统计数据
uv run python main.py query --stats

# 查询任务列表
uv run python main.py query --limit 10
```

## 项目结构

```
tbc-crawler/
├── main.py                # CLI 入口
├── pyproject.toml         # 项目配置（uv）
├── data/
│   └── tbc_quests.db      # SQLite 数据库
├── src/
│   ├── crawlers/
│   │   ├── base.py         # 旧版：抽象基类（可删除）
│   │   ├── quests.py       # 旧版：60cj爬虫（可删除）
│   │   └── dvg_quests.py   # 新版：80.dvg.cn 爬虫
│   ├── database/
│   │   ├── db.py           # SQLite 连接/建表
│   │   └── models.py       # 数据模型 + 字典表
│   ├── parsers/
│   │   ├── quest_parser.py # 旧版：60cj解析器（可删除）
│   │   └── dvg_parser.py   # 新版：80.dvg.cn 解析器
│   ├── storage/
│   │   ├── base.py         # 旧版：存储抽象（可删除）
│   │   └── csv_writer.py   # 旧版：CSV写入（可删除）
│   ├── config/
│   │   └── settings.py     # 配置常量
│   └── utils/
│       └── base64.py       # Base64工具（可删除）
└── old/                    # 原始脚本（可删除）
```

## 数据库结构

### quests 表（任务主表）
| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 任务ID |
| name | TEXT | 任务名称(中文) |
| level | INTEGER | 任务等级 |
| req_level | INTEGER | 要求等级 |
| zone_id | INTEGER | 区域ID → zones |
| type_id | INTEGER | 类型ID → categories |
| side_id | INTEGER | 阵营ID → factions |
| xp | INTEGER | 经验奖励 |
| money | INTEGER | 金钱(铜板) |
| item_rewards | TEXT | 物品奖励(JSON) |
| item_choices | TEXT | 可选物品(JSON) |
| rep_rewards | TEXT | 声望奖励(JSON) |
| description | TEXT | 任务描述(详情页) |
| progress | TEXT | 进行文本 |
| completion | TEXT | 完成文本 |
| has_detail | INTEGER | 是否有详情页 |

### 字典表
- **zones**: 12=艾尔文森林, 40=西部荒野, 10=暮色森林, 33=荆棘谷, 46=燃烧平原
- **categories**: 0=普通, 1=组队, 41=PvP, 81=地下城
- **factions**: 1=联盟, 2=部落, 3=双方

## 任务分类

- **按区域**: 5个野外区域
- **按类型**: 普通(284) / 组队(8) / PvP(2) / 地下城(1)
- **按阵营**: 联盟(166) / 部落(29) / 双方(100)
- **按详情**: 有描述(101) / 仅列表(194)
