# CoreBrain-Lite 使用说明书

CoreBrain-Lite 是 OpenClaw 的**轻量记忆层原型**，也是一个公司级、领域无关的 Agent Brain Core。

它的目标不是做一个大而全的知识图谱，而是把对话、资料、任务和实体沉淀成**可检索、可关联、可回写、可持续巩固**的结构化记忆。

---

## 1. 产品定位

CoreBrain-Lite 适合用于：

- 记录和管理实体信息
- 归档来源资料（source-first）
- 构建实体、关系、时间线
- 创建和追踪任务
- 生成可阅读的 Markdown 页面
- 在轻量数据库中做检索和回溯

它并不追求“大而全”的知识图谱系统，而是强调：

- 轻量
- 可用
- 容易初始化
- 容易维护
- 适合公司内部或个人 Agent 工作流

---

## 2. 核心工作方式

CoreBrain-Lite 采用两条协同回路：

- **Brain-Agent Loop**：对话前检索背景，对话后自动抽取新知识并回写
- **Dream Cycle**：夜间或空闲时做补全、去重、修复引用、巩固知识

目标是把一次性对话变成长期可积累的记忆资产。

---

## 3. 安装

进入项目目录后安装：

```bash
cd corebrain-lite
pip install -e .
```

安装完成后，你应该可以使用：

```bash
corebrain --help
```

---

## 4. 初始化

首次使用前需要初始化工作区：

```bash
corebrain init
```

### 初始化会做什么

- 创建工作区目录
- 初始化 SQLite 数据库
- 准备页面目录
- 准备索引目录

### 什么时候需要重新初始化

通常只在以下情况需要：

- 新环境首次安装
- 数据库损坏或需要重建
- 你想在一个全新的工作区里开始

---

## 5. 基本工作流

推荐按下面顺序使用：

1. `corebrain init`
2. `corebrain source add ...`
3. `corebrain entity upsert ...`
4. `corebrain task create ...`
5. `corebrain page render --entity ...`
6. `corebrain doctor`
7. `corebrain search ...`

这套顺序基本覆盖了从资料进入、到实体落库、到任务生成、再到页面输出和检索的主路径。

---

## 6. CLI Smoke Test

如果你想验证“文档里的关键命令现在是否真的都还能跑通”，直接执行：

```bash
python scripts/cli_smoke_test.py
```

这个脚本会在临时工作区串行验证：

- 初始化：`corebrain init`
- 配置与健康：`corebrain status` / `corebrain doctor`
- 最小闭环：source / entity / task / page
- 检索：`corebrain search --json`
- 导入 dry-run：`corebrain import markdown|json --dry-run --json`
- Dream Cycle：`corebrain dream run` / `corebrain dream status`
- Merge proposals：`corebrain merge proposals` / `corebrain merge diff --task ...`
- 作业状态：`corebrain jobs list|status`
- 备份：`corebrain backup create --json`
- Web 入口：`corebrain web serve --help`

建议在改 CLI 参数、输出结构、或 README/USAGE 示例后跑一遍。

## 7. 常用命令

### 7.1 健康检查

```bash
corebrain doctor
```

用于查看当前数据库里的基础统计信息，通常包括：

- entities
- pages
- tasks
- sources

这个命令适合在你导入一批数据后快速确认系统是否正常。

---

### 6.2 添加来源

```bash
corebrain source add \
  --id source-001 \
  --type web \
  --title "Example Source" \
  --url "https://example.com" \
  --platform web \
  --author "someone"
```

### source 的作用

来源记录用于保存原始信息出处，例如：

- 网页
- 文档
- 邮件
- 文章
- 会议记录
- 外部系统导入记录

建议尽量先存 source，再围绕 source 去建立实体和任务。

---

### 6.3 新建或更新实体

```bash
corebrain entity upsert \
  --id ent-001 \
  --name "Acme Seafood" \
  --type company \
  --domain core \
  --summary "Seafood importer"
```

### entity 的作用

实体表示你要管理的核心对象，例如：

- 公司
- 人
- 产品
- 项目
- 组织
- 事件

`upsert` 的意思是：

- 如果实体不存在，就创建
- 如果实体已存在，就更新

这适合持续维护同一个对象的资料。

---

### 6.4 查询实体

```bash
corebrain entity get --id ent-001
corebrain entity get --name "Acme Seafood"
corebrain entity list
corebrain entity list --type company
corebrain entity list --domain core
```

### 适合的场景

- 快速查看某个客户或公司
- 按类型筛选实体
- 批量检查当前已录入对象

---

### 6.5 创建任务

```bash
corebrain task create \
  --id task-001 \
  --title "Follow up with Acme" \
  --type followup \
  --priority 2 \
  --description "Send intro message" \
  --entity ent-001
```

### task 的作用

任务用于把实体后续动作结构化，例如：

- 跟进
- 联系
- 调研
- 修复
- 复核
- 抽取信息

如果你的工作流需要“待办”或“下一步动作”，就应该建 task。

---

### 6.6 查看任务

```bash
corebrain task list
corebrain task list --status open
```

适合用于：

- 看当前有哪些未完成工作
- 按状态筛选任务
- 进行批量处理前的检查

---

### 6.7 完成任务

```bash
corebrain task complete --id task-001
```

当任务已经处理完毕时，用这个命令把状态收口。

---

### 6.8 生成页面

```bash
corebrain page render --entity ent-001
```

### page 的作用

页面是 Markdown 表现层，适合：

- 人类阅读
- 快速回看实体信息
- 把结构化数据转换成文档

这层不是数据库本身，而是面向阅读的输出层。

---

### 6.9 读取页面内容

```bash
corebrain page get --entity ent-001
corebrain page get --id page-001
```

适合在你想直接看某个实体对应页面时使用。

---

### 6.10 搜索

```bash
corebrain search "seafood importer"
corebrain search "Acme" --limit 10
corebrain search "Acme" --json
```

用于在已建知识库中快速检索：

- 实体
- 页面
- 任务
- 来源索引

这是日常使用里最常用的命令之一。

### 6.11 查看当前配置

```bash
corebrain status
```

适合在多环境、多工作区下快速确认当前到底连的是哪个 workspace / sqlite。

### 6.12 导入目录

```bash
corebrain import markdown --path ./imports --dry-run --json
corebrain import json --path ./imports-json --dry-run --json
```

适合在真正写入前先预览 planned sources / tasks / entities / links。

### 6.13 查看作业状态

```bash
corebrain jobs list --limit 10
corebrain jobs status
```

用于检查最近 Dream Cycle、notify、repair、dedupe 等作业是否正常落库。

### 6.14 生成备份

```bash
corebrain backup create
corebrain backup create --json
```

会复制当前 sqlite，并生成带 counts / entities / tasks / sources 摘要的 manifest。

---

## 7. 命令分类说明

### 基础命令

- `corebrain init`：初始化工作区与数据库
- `corebrain doctor`：查看基础健康状态
- `corebrain status`：查看当前配置（workspace / sqlite / pages_dir）
- `corebrain search`：统一搜索入口，支持 `--json`

### `corebrain entity`

- `upsert`：创建或更新实体
- `get`：按 id 或 name 获取实体
- `list`：列出实体

### `corebrain source`

- `add`：添加来源记录

### `corebrain task`

- `create`：创建任务
- `list`：列出任务
- `complete`：完成任务

### `corebrain page`

- `render`：为实体生成页面
- `get`：读取页面内容（支持 `--json`）

### `corebrain link`

- 创建实体之间的关系
- 写入后同步刷新页面与索引

### `corebrain event`

- 记录时间线事件
- 便于回溯历史变化

### `corebrain dream`

- `scan / dedupe / repair / remind / notify / status / run / proposals`
- `notify --push` 会在配置 Telegram 环境变量后推送分组提醒

### `corebrain import`

- `markdown`：导入 Markdown 目录
- `json`：导入 JSON 目录
- 支持 `--dry-run` 和 `--json` 用于预览与自动化消费

### `corebrain enrich`

- `import`：批量富化导入入口
- 默认输出 JSON，只有加 `--apply` 才会真的写入

### `corebrain jobs`

- `list`：查看最近作业（支持 `--json`）
- `status`：查看 Dream Cycle 相关作业总览

### `corebrain backup`

- `create`：生成数据库副本与 manifest（支持 `--json`）

### `corebrain web`

- `serve`：启动本地 Web UI

---

## 8. 推荐使用方式

### 场景 A：导入一个新客户

```bash
corebrain source add ...
corebrain entity upsert ...
corebrain task create ...
corebrain page render --entity ...
```

### 场景 B：查看当前积压任务

```bash
corebrain task list --status open
```

### 场景 C：检查数据库是否健康

```bash
corebrain doctor
```

### 场景 D：想找某个对象

```bash
corebrain search "关键词"
```

---

## 9. 设计原则

CoreBrain-Lite 的核心设计是：

- **source-first**：先保留来源，再做结构化抽取
- **Markdown 表现层**：便于人类阅读与协作
- **SQLite 结构层**：便于检索、更新和维护
- **轻量闭环**：实体、任务、页面、搜索能形成最小可用系统

---

## 10. 注意事项

- `link` 和 `event` 目前是过渡入口，主流程优先使用：
  - `entity`
  - `source`
  - `task`
  - `page`
- `link` 和 `create-task` 会同步刷新页面和检索索引
- `page get` 已修复参数兼容问题，可以直接使用
- Markdown 只是表现层，SQLite 才是结构与索引的基础

---

## 11. Dream Cycle 运行

更完整的部署步骤见 [`DEPLOY.md`](DEPLOY.md)。
更直接的命令清单见 [`RUNBOOK.md`](RUNBOOK.md)。

如果你想跑一轮完整的离线整理，可以直接执行：

```bash
bash scripts/run_dream_cycle.sh
```

这会依次执行：

- `corebrain dream scan`
- `corebrain dream dedupe`
- `corebrain dream repair`
- `corebrain dream remind`

适合挂在 cron、heartbeat 或外部定时任务中。

`dream remind` 会把提醒分成三类：

- urgent
- follow-up
- compression warning

如果你希望把提醒推到 Telegram，可以用：

```bash
export COREBRAIN_TELEGRAM_BOT_TOKEN=...
export COREBRAIN_TELEGRAM_CHAT_ID=...
corebrain dream notify --push
```

### 上线配置清单

1. 初始化工作区：`corebrain init`
2. 复制 `.env.example`，设置 Telegram token 和 chat_id
3. 手动执行一次：`corebrain dream notify --push`
4. 用 `corebrain dream status` 查看最近执行结果（总览足够手机扫一眼）
5. 确认没问题后，把 `scripts/run_dream_cycle.sh` 挂到 cron

### Cron 示例

```cron
# Every day at 02:15
15 2 * * * /bin/bash /absolute/path/to/corebrain-lite/scripts/run_dream_cycle.sh >> /absolute/path/to/corebrain-lite/logs/dream-cycle.log 2>&1
```

如果你要推送到 Telegram，cron 环境里记得带上：

```bash
COREBRAIN_TELEGRAM_BOT_TOKEN=...
COREBRAIN_TELEGRAM_CHAT_ID=...
```

---

## 12. 状态说明

根据当前仓库说明，CoreBrain-Lite 已完成 Phase 1 的功能闭环与回归测试：

- `pytest -q` 通过
- 可作为稳定候选版使用

---

## 12. 一页版速记

如果你只想记住最核心的用法：

```bash
corebrain init
corebrain source add ...
corebrain entity upsert ...
corebrain task create ...
corebrain page render --entity ...
corebrain web serve --host 127.0.0.1 --port 8000
corebrain doctor
corebrain search "keyword"
```

这就是最小闭环。
