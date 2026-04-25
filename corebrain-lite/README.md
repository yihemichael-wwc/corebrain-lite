# CoreBrain-Lite

CoreBrain-Lite 是一个公司级通用 Agent Brain 的轻量内核：
- 通用实体/关系/时间线
- Source-first 归档
- Markdown 表现层 + SQLite 结构层
- 轻量检索与任务闭环

## Phase 1

目标：先跑通最小闭环：
1. init
2. add-source
3. upsert-entity
4. link
5. add-event
6. render-page
7. search
8. create-task
9. doctor

## 约束

- 内核通用，不预设行业
- Markdown 只做表现层
- SQLite 做结构与索引
- Domain Pack 放到后续扩展
