# 古籍数字化修复管理平台

图书馆登记古籍、管理修复工序与扫描批次，追踪每册从入库到数字化的全流程。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 古籍登记 | `book` | 古籍 | 书名、著者、版本年代 |
| 修复工序 | `restore` | 修复单 | 古籍编号、损坏描述、修复方案 |
| 纸页检测 | `paper_test` | 检测记录 | 古籍编号、页号、纤维成分 |
| 扫描批次 | `scan_batch` | 扫描批 | 古籍编号、扫描页数、分辨率 |
| 版本比对 | `version_diff` | 比对记录 | 古籍编号、对照版本、异文条数 |
| 库房管理 | `storage` | 库房位置 | 库房编号、架号、层号 |
| 调阅记录 | `lend` | 调阅单 | 古籍编号、调阅人、调阅目的 |
| 专家鉴定 | `expert` | 鉴定单 | 古籍编号、鉴定领域、指派专家 |
| 损坏报告 | `damage` | 损坏记录 | 古籍编号、损坏类型、发现日期 |
| 数字发布 | `publish` | 数字版本 | 古籍编号、文件大小、开放范围 |
| 编目扩展 | `catalog` | 编目条目 | 古籍编号、分类号、主题词 |
| 委托审核 | `review_delegation` | 审核委托回执 | 古籍编号、鉴定领域、审核专家、审核轮次、委托状态 |
| 读者反馈 | `feedback` | 反馈记录 | 古籍编号、反馈内容、反馈人 |
| 经费项目 | `grant` | 项目档案 | 项目名称、经费来源、金额 |
| 展览策划 | `exhibit` | 展览活动 | 展览主题、展品数量、开展日期 |
| 保险登记 | `insurance` | 保险单 | 古籍编号、保险公司、保额 |
| 释读记录 | `transcript` | 释读稿 | 古籍编号、原文段落、释读结果 |
| 温湿度监控 | `temp_monitor` | 环境数据 | 库房编号、记录时间、温度 |
| 缩微拍摄 | `microfilm` | 缩微胶卷 | 古籍编号、胶卷编号、拍摄帧数 |
| 装帧修复 | `bind_repair` | 装帧记录 | 古籍编号、装帧类型、修复材料 |
| 应急方案 | `emergency` | 应急记录 | 方案名称、适用场景、演练日期 |

## 约定

- 通用模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由；委托审核因含回执、意见链与接续流程，使用独立工作台 `views/ReviewDelegationView.vue` 与专用路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 委托审核（编目扩展的审核范围与交接）

编目扩展原本只有审核人字段，委托审核补齐了专家意见对应的审核范围与交接能力，
领域逻辑在 `app/services/review_delegation.py`，接口前缀 `/api/review-delegation`
（连字符专用路由；下划线 `review_delegation` 仍走通用只读资源路由，写操作会被拦截）。

| 接口 | 角色 | 说明 |
| --- | --- | --- |
| `POST /api/review-delegation` | 馆员 | 选定编目条目、古籍编号、鉴定领域办理委托，取得审核委托回执；范围必须同时含古籍和鉴定领域 |
| `POST .../receipts/{回执}/opinions` | 被委托专家 | 按回执提交实际鉴定意见，办理端受理（尚未最终确认） |
| `POST .../receipts/{回执}/confirm` | 被委托专家 | 附原鉴定依据登记最终确认意见，每轮仅一个 |
| `POST .../receipts/{回执}/withdraw` | 馆员 | 撤回委托；与已受理意见冲突时标记冲突并明确接续责任 |
| `GET .../catalogs/{编目条目}/rounds` | 全部 | 各轮审核的委托链、意见链与接续责任追溯 |

规则要点：

- 回执同时锁定古籍与鉴定领域，专家不能凭版本年代委托审核另一册书或另一册的主题分类；
  非回执限定专家、未受委托的协调员提交均被拒绝并返回回执实际状态、写入审计轨迹。
- 协调员只有查看权限；越权办理、提交、撤回一律 `ok=false` 并附实际办理结果。
- 同一编目条目同一轮审核只允许一个最终确认意见；带相同请求标识的重复委托/意见请求
  返回原审核回执与原意见，不产生新记录。
- 撤回与已受理意见冲突时，原意见保留在意见链且署名不变（重新指派专家不会把甲的意见
  改登记成乙的意见），但撤回后的新意见不生效；馆员须办理接续委托（同一轮、同册同领域），
  由接续专家完成最终确认。
- 编目条目执行「提交编目条目」前由 `CatalogService` 闸门校验：无最终确认意见（含撤回
  冲突待接续）一律拦截；通过后把最终意见与原鉴定依据快照固化到编目条目，保证可追溯。

