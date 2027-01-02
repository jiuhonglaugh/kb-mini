# KB Mini — 轻量多租户知识库

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)

面向个人普通用户的知识库系统：Web 管理界面 + 对外 MCP 服务，多用户数据隔离。
范围只做知识库管理与召回测试（问答为可选层），不做智能体/工作流。

## 特性

- **知识库管理**：多知识库、文档上传（PDF / DOCX / XLSX / Markdown / 文本 / 图片等，上传前后端都校验类型，`.doc` 只接受真正的 docx）、切块预览与手动编辑、重建索引、更新内容（原地替换文档保留 ID，历史来源与评测用例不失效；删除被评测用例引用的文档需二次确认）
- **团队知识库（团队版）**：团队 / 成员 / 角色 / 邀请码；访问档位（none/snippet/read/edit/manage）+ 独立下载开关 + 文档级 ACL；系统权限委派（创建团队 / 用户管理 / 审计日志）；团队共享向量化 / 问答接口；ZIP 批量导入
- **空间维度**：审计日志与概览支持个人 / 团队 / 全部空间筛选；API Token 三层授权树（空间→库→文档）
- **可安装应用（PWA）**：在浏览器里「安装到桌面 / 主屏幕」，独立窗口、离线外壳、任务栏快捷方式；需要 HTTPS 或 localhost（做法见文档 7.13）
- **召回测试**：语义检索（可选混合关键词）、Top-K 与相似度阈值、结果带出处、测试历史留存
- **重排序 Rerank（可选精排层）**：先粗排召回候选再用外部 `/rerank` 接口精排，兼容 Jina / Cohere / SiliconFlow / Xinference / vLLM / TEI；未配置或调用失败自动回退粗排（fail-open + 熔断），不改索引；看板与历史按「未重排 / 已重排」双轨参考线统计（做法见文档 7.14）
- **OCR 识别（可选，扫描件 / 图片 / 文档内图片）**：「模型接口」新增 🔍 OCR 识别类型——本地引擎用 PP-OCR ONNX 模型离线推理（4 档模型按需下载、SHA-256 校验、可取消/卸载；线程数、GPU、DPI、置信度下限、小字检测基准、缩进版面还原可调），或接远程视觉模型（OpenAI 兼容多模态）逐字转写；GPU 先自动体检再按提示装依赖，不就绪自动回退 CPU。扫描版 PDF 逐页识别、图片文件整图入库、docx 内嵌图片文字**独立成块**（不混进正文块，检索命中子块还原整图返回，BM25 长度归一），原文预览、测试问答 / 历史 / 召回详情与答案区直接显示图片块原图；MCP `retrieve` 命中图片块可按 Token 开关附带原图 image content（长边自动缩到 1600 转 JPEG）
- **问题改写 Query Rewrite（可选增强）**：按 API Token 设「关闭 / 低分兜底 / 总是改写」三档，检索前用已配置的问答模型生成 1~3 条检索查询补充召回（原始问题始终参与、同片段取最高分、丢词校验、失败静默回退原文）；REST 与 MCP 支持单次 `rewrite` 参数覆盖，审计日志有「问题改写」筛选与改写卡片，测试问答页可临时切换对比（做法见文档 7.20）
- **可选问答**：检索片段拼接后调用外部 LLM 生成带引用答案（配置 `QA_API_KEY` 启用）
- **检索评测**：个人评测集与用例（期望文档 / 期望关键词）、A/B 双轨批量评测、Recall@K / MRR / nDCG@K 与逐题双分数片段对比
- **反馈闭环与调参建议**：Agent 模型自动回传差评（MCP `submit_feedback` / REST，记 `source=model`，与网页人工反馈分轨）、召回快照归因（无命中 / 低于参考线 / 命中了但答不好）、差评工作台与「差评转评测用例」、基于反馈 + 检索质量 + A/B 的调参建议（T1~T8）与一键应用；网页端人工反馈（测试问答 / 历史详情 👍/👎 + 原因多选，可撤回）、差评工作台关键字可搜答案快照、库外问题单独观测（`out_of_scope` 不计入差评率，提供「库外待复核」视图并用命中快照标出「疑似误判」，支持人工改判回真实差评）、失效评测期望文档一键重绑（做法见文档 7.16、7.15）
- **对外 MCP**：Streamable HTTP，6 个标准工具，API Token 鉴权；`retrieve` 命中图片块可按 Token 开关附带原图（image content，base64，长边自动缩到 1600 并转 JPEG）
- **多用户隔离**：所有数据带 `user_id` 强制过滤；身份只从凭证解析，工具参数无法越权
- **弱机器友好**：向量用 numpy 暴力检索（个人级数据量足够），重活全走外部 embedding/LLM

## 目录结构

后端 `backend/app/` 的顶层模块已全部按同名包组织（每个包用 `__init__.py` 全量再导出原符号与 `__all__`），**外部调用方写法完全不变**，例如 `from app import permissions`、`app.main:app`、`auth.audit(...)`、`settings_store.update(...)` 均照旧可用。

```
kb-app/
├── backend/
│   ├── app/                     # 全部为同名包（对外符号与包化前一致）
│   │   ├── main/                # FastAPI 入口：lifecycle / errors / frontend（REST + MCP + SPA 托管）
│   │   ├── config/              # 配置（paths / settings；全部可用环境变量/.env 覆盖）
│   │   ├── database/            # SQLite 连接、审计上下文、init_db 入口
│   │   ├── schema/              # 建表 DDL（按域切片后按原顺序拼接 SCHEMA）
│   │   ├── migrations/          # 幂等补列 / 重建 / 回填
│   │   ├── auth/                # bcrypt / JWT / API Token / 隔离依赖
│   │   ├── permissions/         # 权限唯一收口（访问档位 / 团队角色 / 委派 / 可见范围）
│   │   ├── token_scope/         # API Token 三层授权树与过滤
│   │   ├── profiles/            # 模型接口作用域化与个人 / 团队解析链
│   │   ├── embedding/ / llm/ / rerank/   # 外部向量化 / 问答 / 重排适配层
│   │   ├── ocr/                 # OCR：本地模型清单与下载、PP-OCR 推理与版面还原、扫描页渲染、docx 图片提取、GPU 体检
│   │   ├── vectorstore/         # 向量存储与余弦 / BM25 混合检索
│   │   ├── chunking/ / chunkers/ # 文档解析、去空行、切块与自定义解析沙箱
│   │   ├── importer/ / cleanup/ / scheduler/ / tasks/   # ZIP 导入、清理、调度、任务队列
│   │   ├── services/            # 业务层包（网页与 MCP 共用：common/kbs/documents/retrieval/qa/ingest…）
│   │   ├── feedback_service/ / tuning_service/ / eval_service/ / monitoring/
│   │   ├── backup_service/ / runtime_config/ / settings_store/ / sys_config/ / sandbox_config/
│   │   ├── schemas/ / audit_actions/ / params/ / mdrender/ / mcp_auth/ / middleware/
│   │   ├── mcp_server/          # MCP 工具定义（security / tools / ...）
│   │   └── routers/             # REST 路由（按业务域拆分为子包）
│   ├── data/                    # SQLite 与上传文件（自动生成）
│   ├── *.env.example / requirements.txt / requirements-ocr.txt / run.py
│   ├── *_test.py                # 各功能回归测试（46 个）
│   └── docs_gen_test.py         # 文档与代码一致性测试
├── docs/                        # 自动生成的参考文档（接口清单 / 审计动作 / 调参规则，勿手改）
├── tools/
│   └── gen_docs.py              # 从代码生成 docs/*.md、刷新部署文档规则表，并校验是否落后于代码
└── frontend/                    # Vue3 + Vite + 原生 PWA（manifest / sw.js / icons）
```

### 文档与代码一致性

三份参考文档与部署文档里的调参规则表都由代码生成，不手写：

| 产物 | 数据源（单一来源） |
| --- | --- |
| `docs/接口清单.md` | FastAPI 实际注册的 `/api/*` 路由 + `mcp_server/` 的 `@mcp.tool()` 工具 |
| `docs/审计动作.md` | `backend/app/audit_actions/` 包的 `AUDIT_ACTIONS`（审计日志页的中文标签也走同一字典 `GET /api/audit/actions`） |
| `docs/调参规则.md` 与《部署与使用文档》7.16 规则表 | `backend/app/tuning_service/common.py` 的 `RULES` 注册表 |

```bash
python tools/gen_docs.py --write   # 改完代码/规则/审计动作后重新生成
python tools/gen_docs.py --check   # 只校验（不一致退出码 1；backend/docs_gen_test.py 已包含）
```

新增审计动作：先在 `audit_actions/actions_*.py` 对应分组登记（动作名 / 中文标签 / 说明 / 分组），再在代码里 `auth.audit(...)`；`docs_gen_test.py` 会静态扫描全部审计调用，漏登记会直接报出动作名。新增调参规则：在 `tuning_service/common.py` 的 `RULES` 加一条并在 `suggestions.py` 的 `suggestions()` 里 `add(...)`，级别不一致同样会被测试拦下。

## 获取与安装（Git 仓库 · 飞牛 fpk · Docker 镜像）

- **GitHub 仓库**：<https://github.com/jiuhonglaugh/kb-mini>（私有仓库，需授权）｜**Releases**：<https://github.com/jiuhonglaugh/kb-mini/releases>（最新 `v1.0.3`，资产 `cn.kb.mini_1.0.3.fpk`）｜仓库内安装包：`fnos/cn.kb.mini_1.0.3.fpk`
- **飞牛 fnOS 安装包**：应用中心 →「手动安装」→ 选 `cn.kb.mini_1.0.3.fpk`，向导里选安装版本（完整版 / 精简版，见下）、填端口（默认 8010）与模型接口即可；装完也能在「应用设置 → 配置 → 镜像版本」随时切换
- **Docker 镜像**：`zhujiuhong/kb-mini:latest`（完整版，含本地 OCR 推理，约 600 MB）与 `zhujiuhong/kb-mini:slim`（精简版，不含本地 OCR 推理、保留远程视觉 OCR 接口，约 330 MB），<https://hub.docker.com/r/zhujiuhong/kb-mini>，推送代码后由 GitHub Actions 自动构建两个镜像
- 详细步骤（包信息、安装 / 改配置 / 升级 / 卸载、常见问题、重新打包 fpk）见 [获取与安装指南.md](./获取与安装指南.md)

## 快速开始

> 生产部署、全部参数、升级迁移（含团队知识库版升级 Runbook → 第 11 章）、Docker 与 Docker Compose 部署（第 10 章）、PWA 安装（7.13）、重排序（7.14）、检索评测（7.15）、反馈闭环与调参建议（7.16）、文档原地更新与历史引用保护（7.17）、问题改写（7.20）、备份恢复等完整内容见 [部署与使用文档.md](./部署与使用文档.md)。

### 1. 后端

```bash
cd backend
python -m pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
# 想用「本地 OCR 引擎」离线识别扫描件 / 图片，再补装（约多 270 MB；只用远程视觉接口可不装）
python -m pip install -r requirements-ocr.txt -i https://mirrors.aliyun.com/pypi/simple/

# 复制配置并按需修改（尤其是 JWT_SECRET）
cp .env.example .env

# 启动（内网端口 8010；8000 已被本机向量化服务占用）
# 用 run.py 会从配置读端口，避免用错
python run.py
# 或：uvicorn app.main:app --host 0.0.0.0 --port 8010 --no-proxy-headers
```

启动日志会打印 embedding 探测结果，例如：
`[embedding] model=bge-small-zh-v1.5 dim=512 style=openai url=http://192.168.1.10:8000/v1`

访问 `http://<host>:8010/api/health` 确认。

> 端口约定：**8000 = 本机向量化服务示例端口**，**8010 = 本后端**。两者可同时运行，互不冲突。如需改端口，改 `.env` 的 `SERVER_PORT`。

### 2. 前端

```bash
cd frontend
npm install --registry=https://registry.npmmirror.com
npm run dev
```

开发模式默认 5173 端口，已配 `/api` 代理到后端 8010。
生产构建：`npm run build`，产物 `dist/` 由后端直接托管（`KB_SERVE_FRONTEND=1`，默认开启），浏览器只访问后端 8010 即可；若自己用 Nginx 托管静态文件，记得把 `/api` 与 `/mcp` 转发到后端 8010。

### 3. 手机端 PWA 使用

装到手机主屏后默认**不显示桌面版细侧栏**，通过顶部左侧汉堡按钮拉出抽屉菜单；也支持从屏幕最左缘向右滑动打开、在抽屉内向左滑动关闭。触屏设备统一使用 44～46px 的大点击热区，并适配状态栏安全区；独立窗口下锁定页面缩放，避免误缩小后点不准菜单。模型接口弹窗点「获取模型」后弹出浅色自定义下拉，支持关键字过滤、↑↓/Enter 选择、Esc 或点击外部收起，也可继续手输自定义名称（无匹配时回退显示全部已获取模型）。审计日志与检索评测的召回片段详情不再显示无效的「定位原文」按钮；备份与恢复页的文件树默认折叠，点箭头逐层展开（勾选状态仍默认全选）。

## Docker 部署（镜像已发布）

镜像：`zhujiuhong/kb-mini:latest`（完整版，含本地 OCR 推理，约 600 MB）；精简版 `zhujiuhong/kb-mini:slim`（不含本地 OCR 推理、只保留远程视觉 OCR 接口，约 330 MB）：把 `docker-compose.yml` 的 `image:` 或 `docker run` 里的 tag 换成 `slim` 即可，界面里 OCR 接口只剩 ☁ 远程视觉可选。

```bash
cd kb-app
cp docker.env.example kb.env      # 按注释改：JWT_SECRET / EMBEDDING_BASE_URL / QA_API_KEY / MCP_ALLOWED_HOSTS
mkdir -p storage
docker compose pull
docker compose up -d --no-build  # 用发布镜像；想本地构建改成 --build
curl -s http://127.0.0.1:8010/api/health
```

不想用 Compose 也可以 `docker run` 单容器启动（等价参数见文档 10.3）。Docker / Docker Compose 的安装步骤、离线镜像交付、升级与回滚，见 [部署与使用文档.md](./部署与使用文档.md) 第 10 章。

## 扫描件与文档内图片（OCR）

在「模型接口」页新增 **🔍 OCR 识别** 接口后启用（不配置则不启用，不影响其它功能）：

> 镜像差异：完整版 `zhujiuhong/kb-mini:latest` 两种引擎都支持；精简版 `zhujiuhong/kb-mini:slim` 不含本地 OCR 推理（rapidocr / onnxruntime / opencv，约省 270 MB），界面里「本地引擎」不可选，只能用 🌐 远程视觉接口。裸机部署默认只装 `requirements.txt`，要用本地引擎需补装 `requirements-ocr.txt`。

- **引擎二选一**：💻 本地引擎（离线，PP-OCR ONNX，模型清单 `ppocrv6-tiny` 约 6 MB / `ppocrv6-small` 约 30 MB / `ppocrv5-mobile` 约 22 MB / `ppocrv5-server` 约 171 MB，在表单里点下载并按 SHA-256 校验落盘到 `data/models/ocr/`，镜像不内置权重）；🌐 远程视觉（OpenAI 兼容多模态模型逐字转写，提示词要求保留代码 / 配置缩进与符号）。
- 扫描版 PDF：逐页判断，无文本层的页渲染成图识别并回填页码；有文本层的页原样保留。单文档最多识别 50 页，超出跳过并提示。
- 图片文件（png / jpg / jpeg / webp / bmp / tif / tiff）：整图识别后作为 1 页文档入库。
- Word（docx）内嵌图片：原文预览直接显示原图；入库时按默认 OCR 接口识别图内文字，**图片文字独立成块**（不混进正文块）：正文块的图片占位只留 `[图N]`，其后紧跟 `[图N 图片文字] …` 图片块；一张图超过切块大小（默认 500 字）时按行边界拆成若干块，每块带 `[图N 图片文字 i/m]` 前缀。检索命中任意一段都会还原成整张图的文字返回（同一张图只返回一条；整图超过 `IMG_RETURN_MAX_CHARS` 默认 2000 字时降级为命中段 + 说明）。图标类装饰小图（两边都小于 24px 且整体很小）自动忽略。**已有 docx 文档**需要点一次「重建」才会按新规则重新切块；只想看图，刷新预览即可（不用重建）。
- 识别失败不阻断入库：失败原因写在文档的 ⚠ 提示和审计日志里。未配置或未启用 OCR 接口时，扫描件与图片不识别（图片入库会提示需要 OCR），docx 内嵌图片只在正文块留 `[图N]` 占位、不产出图片块，并给出说明。
- 识别结果在页面可见：原文预览显示 docx 内嵌图片原图；测试问答 / 历史 / 召回详情与审计抽屉里的图片块带缩略图（点击放大）；答案正文下方列出答案实际引用到的图片（`[n]` 对应的图片块）。
- 本地 PP-OCR 对代码 / 配置截图这类小字号图仍有上限（个别字符混淆、符号丢失），开启「还原缩进版面」可保留层级；要更准建议用远程视觉引擎或更大模型。
- 本地 OCR 可调参数（模型接口 → OCR 识别 → 编辑本地接口）：CPU 线程数（1~32，默认 3）、推理设备（CPU / GPU）、扫描页渲染 DPI（72~400，默认 200，只影响扫描版 PDF 的页面渲染）、文字置信度下限（0~1，默认 0.5，低于它的文字行丢弃）、小字检测基准（320~2048，默认 736，调大后更小的字也能检出但更耗 CPU）、是否还原缩进版面（默认开，代码 / 配置类截图按文字框坐标保留层级）。参数保存在接口配置里，下次入库或重建时生效。

## 本地 OCR 的 GPU 加速（可选）

本地 OCR 默认 CPU 推理（NAS / N100 等无独显设备够用），镜像里**不带** CUDA 相关库——各人环境不同，写死版本反而装不上。有 NVIDIA 显卡想用 GPU 时，在 模型接口 → OCR 识别 → 编辑本地接口 → 推理设备选「GPU（CUDA）」：后端会自动体检本机环境，环境 OK 直接可用；不 OK 时把缺的东西列出来并给出对应命令（如换 `onnxruntime-gpu`、补 CUDA / cuDNN 运行库、Docker 加 `--gpus all` 映射显卡）。能自动解决的情况（显卡与驱动没问题，只是缺 `onnxruntime-gpu` / CUDA 运行库）面板上会直接给出「⚡ 自动安装 GPU 组件」按钮：后台把 `onnxruntime-gpu[cuda,cudnn]` 装到数据目录 `gpu_libs/`（约 1~2 GB，容器重建不丢；自动在腾讯云 / 阿里云 / 清华 / 官方源间逐个尝试，安装中显示已下载大小与速度、可取消），装完点「重启服务并生效」即可；安装失败会显示原因与 pip 输出尾部，下面仍保留手动步骤。

排查用的命令行入口（可选，和界面检查同一份逻辑）：

```bash
cd kb-app/backend
python gpu_check.py          # 打印体检结论与要执行的命令
python gpu_check.py --json   # 输出 JSON，便于贴给别人排查
```

Docker 部署要用 GPU：宿主机装 NVIDIA Container Toolkit，容器加 `--gpus all`（compose 里给服务加 `gpus: all`），然后在 OCR 接口里点「⚡ 自动安装 GPU 组件」并重启服务（或自己装 `onnxruntime-gpu` 连同运行库，镜像会变大）；没映射显卡时界面检查会直接提示。未就绪时选 GPU 会自动回退 CPU，不会导致识别失败。

## Embedding 适配说明

配置示例：`http://<host>:8000/v1/embeddings`

适配层做了三件事，换服务基本不用改代码：

1. **认证兼容**：`.env` 里 `EMBEDDING_API_KEY` 留空 → 请求不带 `Authorization` 头（适配当前无认证服务）；填上 → 自动加 `Bearer` 头。
2. **格式兼容**：自动识别标准 OpenAI 格式（`input` → `data[].embedding`）与私有格式（`texts` → `embeddings`），首次探测后固定。
3. **维度/模型探测**：`EMBEDDING_DIMENSIONS=0`、`EMBEDDING_MODEL` 留空时自动探测。

**重要**：知识库会记录创建时的 `端点|模型|维度` 指纹。一旦更换 embedding 服务或模型，系统会拒绝查询并提示重建索引——因为入库与查询必须用同一个 embedding，混用会导致检索失效。

## 部署安全说明

- HTTPS/TLS 由你的反向代理负责；本服务只监听内网明文端口。
- 认证：网页用 JWT（httpOnly cookie），MCP 用 API Token；密码 bcrypt 存储。
- 用户身份只从凭证解析；REST 与 MCP 共用 `services` 层，所有查询强制带 `user_id`。
- API Token 明文只在创建时显示一次，数据库只存 SHA-256 哈希，支持吊销。
- 生产环境务必修改 `JWT_SECRET`，并按需关闭 `ALLOW_REGISTER`。

## MCP 客户端配置示例

在用户界面「API Token」页创建 Token 后：

```json
{
  "mcpServers": {
    "kb-mini": {
      "type": "streamable-http",
      "url": "http://你的内网地址:8010/mcp",
      "headers": { "Authorization": "Bearer 你的Token" }
    }
  }
}
```

可用工具：`list_knowledge_bases`、`list_documents`、`retrieve`、`get_document`、`get_chunks`、`submit_feedback`。
`retrieve` 命中图片块（docx 内嵌截图等，`items` 里 `img_key` 非空）时，除检索结果 JSON 外还会把原图作为 MCP image content（base64，单次最多 4 张）附在 content 里，前面有一段说明文本列明每张图对应的文件名、图号与 `img_key`，支持显示图片的客户端（如 dsh）可直接看图回答；长边超过 `MCP_IMAGE_MAX_SIDE`（默认 1600）的图返回前会等比缩到该长边并转 JPEG（质量 `MCP_IMAGE_JPEG_QUALITY`，默认 85），说明文本里注明缩放前后尺寸与体积，设 `MCP_IMAGE_MAX_SIDE=0` 关闭缩放；非 png/jpeg/webp/gif 或超 4 MB 的图只保留 OCR 文字并在说明里列出；每个 API Token 可在 Token 管理里单独关闭「🖼 MCP 返回原图」，关闭后 retrieve 只返回检索结果 JSON（图片块仅 OCR 文字），适合不支持看图的客户端省上下文。


Token 开了问题改写时，`retrieve` 会自动改写并合并召回结果（原始问题仍参与，响应里的 `rewrite` / `rewritten_queries` 可看是否生效与改写内容；按需传 `rewrite=false` 可单次关掉，能力强的 Agent 建议保持关闭）。

`retrieve` 响应带 `interaction_id`；模型判断「库里本应有相关内容却没召回」时，可调 `submit_feedback(interaction_id, rating=-1, reason="not_found", comment="...")` 自动回传（差评必须带原因代码），系统会把它纳入「反馈与调优」页的差评工作台与调参建议。检索为空或低分时应先用 `list_knowledge_bases` 核验文档清单：有相关文档却查不到就是真实召回缺陷，必须回传 `-1 / not_found`；只有检索完全没有命中且清单里确实没有相关内容才属库外问题，是正常无答案，不要给差评（需要记录时回传 `reason=out_of_scope` 并写明核验依据，不计入差评率与调参建议）；只要检索有命中就不得回传 `out_of_scope`。误判可在差评工作台的「库外待复核」里逐条查看（有命中却判库外的会标「疑似误判」排最前），点「改判」修正。

推荐每次检索后都回传（有用也回 `rating=1`，`answer` 带上最终回答），否则统计里只有负样本。dsh 等 MCP Agent 的完整接入步骤、system prompt 示例，以及不走 MCP 的 REST 方式（`POST /api/feedback/interactions/{interaction_id}`，人工反馈需显式 `source: "user"`）见《部署与使用文档》7.16 第 5 小节。调参建议「一键应用」后的效果验证（前后 14 天反馈 / 召回对比 + A/B 对照，可撤销）同样在 `/feedback` 页查看。

## 许可证

本项目采用 [MIT License](./LICENSE) 开源，可自由使用、修改与分发，需保留版权与许可声明。
