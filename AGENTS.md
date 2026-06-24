# TBC/WLK 任务数据爬虫

## 项目定位

爬取 **80.dvg.cn**（魔兽世界 WLK 数据库）的任务数据，存入 SQLite 数据库，支持按区域/类型/阵营分类查询和 CSV 导出。

## 目录结构

```
tbc-crawler/
├── main.py                  # CLI 入口（argparse）
│   ├── quests               # 爬取任务
│   └── query                # 查询已爬数据
│
├── src/
│   ├── crawlers/
│   │   ├── base.py          # [旧] 抽象基类（可删）
│   │   ├── quests.py        # [旧] tbc.60cj.com 爬虫（可删）
│   │   └── dvg_quests.py    # [新] 80.dvg.cn 爬虫 ← 主力
│   │
│   ├── database/
│   │   ├── db.py            # SQLite 建表/连接/迁移
│   │   └── models.py        # Quest 数据模型 + 字典表（ZONES/CATEGORIES/FACTIONS）
│   │
│   ├── parsers/
│   │   ├── quest_parser.py  # [旧] 60cj 解析器（可删）
│   │   └── dvg_parser.py    # [新] 80.dvg.cn 解析器 ← 主力
│   │
│   ├── config/
│   │   └── settings.py      # 请求超时 / 翻页间隔
│   │
│   ├── models/              # [旧] CSV 时代遗留（可删）
│   ├── storage/             # [旧] CSV 写入器（可删）
│   └── utils/               # [旧] Base64 工具（可删）
│
├── data/                    # 数据输出目录
│   └── tbc_quests.db        # SQLite 数据库（gitignore）
│
├── old/                     # 原始脚本备份
├── docs/                    # 项目文档
├── pyproject.toml           # 依赖管理（uv）
└── uv.lock                  # 锁定依赖版本
```

## 核心数据流

```
80.dvg.cn 列表页
  └─→ DvgQuestParser.parse_list_page()
       └─→ 提取 quest_id, name, level, side, type, xp, money, ...
            └─→ Quest 数据模型
                 │
80.dvg.cn 详情页（逐个请求, 0.8s 间隔）
  └─→ DvgQuestParser.parse_detail_page()
       └─→ 提取 objectives / description / progress / completion
            └─→ Quest (补充详情)
                 │
                 ↓
            SQLite quests 表 (INSERT OR REPLACE)
```

## 数据库结构

### quests 表
| 字段 | 来源 | 说明 |
|------|------|------|
| id | 列表页 | 任务 ID（主键） |
| name | 列表页 | 任务名称（中文） |
| level / req_level | 列表页 | 任务等级 / 要求等级 |
| zone_id → zones | 列表页 | 所属区域 |
| type_id → categories | 列表页 | 任务类型（普通/组队/PvP/地下城） |
| side_id → factions | 列表页 | 阵营（联盟/部落/双方） |
| xp / money | 列表页 | 经验 / 金钱（铜板） |
| item_rewards / item_choices / rep_rewards | 列表页 | JSON 奖励数据 |
| **objectives** | 详情页 | 🎯 任务目标/引导文本 |
| **description** | 详情页 | 📖 任务描述 |
| **progress** | 详情页 | 进行文本 |
| **completion** | 详情页 | 完成文本 |
| has_detail | - | 是否有详情页（0/1） |

### 字典表
- **zones**: `{12: 艾尔文森林, 40: 西部荒野, 10: 暮色森林, 33: 荆棘谷, 46: 燃烧平原}`
- **categories**: `{0: 普通, 1: 组队, 41: PvP, 81: 地下城}`
- **factions**: `{1: 联盟, 2: 部落, 3: 双方}`

## 当前数据量

| 区域 | 总数 | 有引导/描述 |
|------|:---:|:----------:|
| 暮色森林 | 78 | 30 |
| 艾尔文森林 | 37 | 14 |
| 荆棘谷 | 121 | 37 |
| 西部荒野 | 35 | 8 |
| 燃烧平原 | 24 | 5 |
| **合计** | **295** | **94** |

## 常用命令

```bash
# 爬取全部5个区域
uv run python main.py quests

# 只爬单个区域（12=艾尔文森林）
uv run python main.py quests --zone 12

# 查看统计
uv run python main.py query --stats

# 查询任务列表
uv run python main.py query --zone 33 --limit 10
```

## 关键设计决策

1. **数据源选用 80.dvg.cn**（WLK 库）而非 70.dvg.cn（TBC 库），按需求方要求
2. **SQLite 而非 CSV**，支持分类查询和后续扩展
3. **INSERT OR REPLACE** 策略，重爬时不会产生重复数据
4. **0.8s 请求间隔**，防止被封
5. **详情页逐个请求**，部分经典旧世任务 404 不影响爬取

## 待办 / 可扩展方向

- [ ] 装备/物品爬虫（继承 BaseCrawler 模式）
- [ ] Web 后台管理界面
- [ ] CSV 导出功能
- [ ] 更多区域的爬取
