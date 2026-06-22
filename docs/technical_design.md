# 曲库打分工具网站技术实现文档

## 1. 技术栈

第一版采用单体 Web 应用，技术栈如下：

- Python 3.11：主要开发语言。
- FastAPI：Web 框架，负责页面路由、表单接口、音频流式播放、健康检查。
- Jinja2：服务端 HTML 模板渲染。
- HTMX：页面局部刷新和轻量交互。
- SQLite：第一版数据库。
- SQLAlchemy：数据库 ORM 和查询层。
- Alembic：数据库迁移。
- Mutagen：音频元信息解析。
- OpenPyXL：Excel 导出。
- Passlib bcrypt：专家和管理员密码哈希。
- PyYAML：读取 `config.yaml`。
- Pytest：自动化测试。

前端不引入 React、Vue、npm 构建链或外部 CDN。HTMX 以本地静态文件方式随项目部署。

## 2. 部署方案

第一版部署在一台可联网的内网 Windows 服务器上，评分用户也使用 Windows 电脑浏览器访问。

部署形态：

- 应用运行在 Windows 服务器。
- 使用 `uvicorn` 直接运行 FastAPI。
- 不使用 Nginx。
- 不使用 systemd。
- 应用监听 `0.0.0.0:8000`。
- 用户访问 `http://服务器内网IP:8000`。
- Windows 防火墙需要放行 TCP 8000 端口。

运行方式：

- 试运行：提供 `run.bat`，手动启动。
- 稳定运行：推荐使用 NSSM 将 uvicorn 注册为 Windows 服务。
- Windows 服务配置为开机自启、异常退出自动重启。
- 应用日志写入项目配置的日志文件，不依赖 Windows 事件查看器。

如果未来需要 HTTPS、域名、统一入口或更标准的反向代理，再引入 Nginx、Caddy 或 IIS。第一版不做。

## 3. 部署图

```mermaid
flowchart LR
    U["Windows 用户浏览器"] -->|HTTP :8000| S["Windows 内网服务器"]
    S --> UV["uvicorn 进程"]
    UV --> APP["FastAPI 应用"]
    APP --> DB["SQLite 数据库"]
    APP --> FS["音源目录"]
    APP --> LOG["日志文件"]
    APP --> BK["备份目录"]
```

## 4. 项目目录结构

```text
曲库打分工具/
  app/
    main.py
    config.py
    database.py
    models/
    schemas/
    services/
      auth.py
      scanning.py
      scoring.py
      state_machine.py
      import_export.py
      audio.py
      backup.py
      music_tags.py
    routers/
      auth.py
      novice.py
      expert.py
      admin_tracks.py
      admin_users.py
      admin_system.py
      audio.py
      export.py
      health.py
    templates/
    static/
      css/
      js/
      vendor/
  migrations/
  docs/
    requirements.md
    technical_design.md
  data/
    app.db
  logs/
  scripts/
    init_db.py
    create_admin.py
    clear_test_results.py
  tests/
  config.yaml
  requirements.txt
  run.bat
  README.md
```

分层原则：

- `routers/` 只处理 HTTP 请求、权限入口和返回页面。
- `services/` 放业务逻辑。
- `models/` 放 SQLAlchemy ORM。
- `schemas/` 放 Pydantic 校验模型。
- `templates/` 放 Jinja2 页面。
- `static/` 放本地 CSS、JS 和 HTMX。
- `scripts/` 放初始化和运维脚本。

## 5. 配置设计

配置文件使用 `config.yaml`，关键配置允许后续通过环境变量覆盖。

示例：

```yaml
server:
  host: "0.0.0.0"
  port: 8000

database:
  url: "sqlite:///D:/music_rating/data/app.db"

paths:
  audio_library_dir: "D:/music_candidates"
  backup_dir: "D:/music_rating/backups"

logging:
  file: "D:/music_rating/logs/app.log"
  max_bytes: 20971520
  backup_count: 10

security:
  session_secret: "replace-with-random-secret"
  session_days: 7

app:
  version: "0.1.0"
```

当前仓库默认 `config.yaml` 使用相对路径：

```yaml
database:
  url: "sqlite:///data/app.db"

paths:
  audio_library_dir: "audio"
  backup_dir: "data/backups"

logging:
  file: "logs/app.log"
```

相对路径均以项目根目录为基准，例如当前项目根目录为 `C:\03_project\02_曲库打分工具` 时，`audio` 实际对应 `C:\03_project\02_曲库打分工具\audio`。

### 5.1 配置路径说明

`database.url = sqlite:///data/app.db`

- 存放 SQLite 主数据库文件。
- 当前默认实际文件为 `data/app.db`。
- 数据库中保存用户、歌曲记录、评分、状态、批次、审计日志、备份记录等结构化数据。
- SQLite 开启 WAL 后，同目录下可能同时出现 `app.db-wal` 和 `app.db-shm`。
- 不要在服务运行时手动删除或直接复制这些数据库文件；备份应使用系统提供的备份功能或 SQLite Online Backup API。

`paths.audio_library_dir = audio`

- 存放待评分的候选音源文件。
- 管理员点击“扫描音源目录”时，系统会递归扫描该目录及其子目录。
- 第一版只识别 `.mp3` 和 `.wav`。
- 可以按批次、模型版本或来源建立子目录，例如 `audio/batch_001/song_a.mp3`。
- 系统不会把音频复制到数据库里，只在数据库保存相对路径、hash 和音频元信息。
- 部署到正式 Windows 服务器时，建议改成容量更充足的绝对路径，例如 `D:/music_candidates` 或 UNC 路径 `//server/share/music_candidates`。

`audio/music_tag.json`

- 固定存放在音源目录下，不单独配置路径。
- JSON 顶层 key 使用音频文件名精确匹配歌曲，例如 `Ring01.wav`。
- 评分页只读取 `scene_mapping` 和 `emotional_style`。
- `scene_mapping` 按 `score` 从高到低排序，只展示 `score >= 0.7` 的前 3 个 `scene` 值。
- `emotional_style` 为非空字符串时展示为情绪标签。
- JSON 缺失、匹配不到歌曲或解析失败时，不阻止评分；页面不展示标签符合度评分项，解析失败写日志。
- 使用文件修改时间做内存缓存，JSON 文件变更后自动刷新。

`paths.backup_dir = data/backups`

- 存放管理员手动生成的备份包。
- 备份包包含数据库一致性备份、配置文件、`music_tag.json`。
- 备份包不包含音频文件，音频文件仍需要按文件服务器或磁盘策略单独备份。
- 当前默认实际目录为 `data/backups`。
- 正式部署时建议改到独立备份盘或定期同步目录，例如 `D:/music_rating/backups`。

`logging.file = logs/app.log`

- 存放应用运行日志。
- 记录启动、请求错误、扫描异常、标签 JSON 解析异常、导出异常、播放失败等运行排查信息。
- 业务审计仍写入数据库，`logs/app.log` 主要用于定位系统问题。
- 日志按大小轮转，默认单文件 20MB，保留 10 个历史文件。
- 当前默认实际目录为 `logs`。

`server.host` 和 `server.port`

- 控制 Web 服务监听地址和端口。
- 默认 `0.0.0.0:8000`，表示监听服务器所有网卡的 8000 端口。
- Windows 用户通过 `http://服务器内网IP:8000` 访问。

`security.session_secret`

- 用于签名登录 Session Cookie。
- 正式部署前必须替换为随机长字符串。
- 修改后，已有登录态会失效，需要重新登录。

`security.session_days`

- 控制登录态有效天数。
- 默认 7 天。

`app.version`

- 应用版本号。
- 用于健康检查、管理员系统信息和排查部署版本。

Windows 路径处理规则：

- 后端统一使用 `pathlib.Path`。
- 数据库存储相对路径时统一使用 `/` 作为分隔符。
- 音频播放时再转换为 Windows 实际路径。
- 如果使用共享盘，推荐使用 UNC 路径，例如 `\\server\share\music_candidates`，不依赖映射盘符。
- 所有由相对路径拼出的绝对路径必须做规范化校验，确保仍位于音源根目录内。

## 6. 依赖安装

第一版 Windows 服务器可联网，使用普通在线安装。

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

`requirements.txt` 主要包含：

```text
fastapi
uvicorn
sqlalchemy
alembic
jinja2
python-multipart
pyyaml
passlib[bcrypt]
itsdangerous
mutagen
openpyxl
pytest
```

HTMX 不通过 CDN 获取，文件放在：

```text
app/static/vendor/htmx.min.js
```

## 7. 启动方式

### 7.1 试运行

提供 `run.bat`：

```bat
@echo off
call .venv\Scripts\activate
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 7.2 Windows 服务

稳定运行推荐 NSSM：

```text
nssm install MusicRatingTool
```

服务配置：

- Application：项目下 `.venv\Scripts\python.exe`
- Arguments：`-m uvicorn app.main:app --host 0.0.0.0 --port 8000`
- Startup directory：项目根目录
- Restart：异常退出自动重启

## 8. 数据库策略

SQLite 配置：

- 开启 WAL 模式。
- 设置 `busy_timeout=5000`。
- uvicorn 第一版使用单 worker。
- 所有评分提交、状态重算、状态覆盖和评分作废放在同一个事务中。
- 不在长事务内做文件 hash、Excel 解析或音频元信息解析。
- 扫描目录同一时间只允许一个运行。

SQLite 不是独立数据库进程，只是数据库文件。应用通过 SQLAlchemy 直接读写。

## 9. 核心表设计

### 9.1 表清单

- `users`：用户。
- `tracks`：歌曲主表。
- `batches`：批次。
- `scan_logs`：扫描记录。
- `file_duplicates`：同批次重复文件记录。
- `rating_dimensions`：评分维度配置。
- `ratings`：评分主表。
- `rating_scores`：评分明细。
- `skip_logs`：普通用户跳过记录。
- `issue_marks`：问题标记。
- `state_audit_logs`：状态变更审计。
- `backup_logs`：备份记录。

第一版不单独建 `track_versions` 表。路径相同但 hash 变化的版本关系直接放在 `tracks` 表。

### 9.2 `tracks` 关键字段

- `id`
- `display_code`
- `relative_path`
- `content_hash`
- `file_size`
- `duration_seconds`
- `format`
- `bitrate`
- `status`
- `batch_id`
- `title`
- `artist`
- `genre`
- `mood`
- `previous_track_id`
- `version_no`
- `is_current_path_version`
- `system_suggested_status`
- `finalized_at`
- `approved_at`
- `created_at`
- `updated_at`

索引和约束：

- `display_code` 唯一。
- `relative_path + batch_id + version_no` 唯一。
- 对非空 `batch_id` 可建 partial unique index 控制同批次 hash 唯一。
- 不指定批次时，同 hash 去重由扫描 service 控制。
- 常用索引：`status`、`batch_id`、`content_hash`、`relative_path`。

### 9.3 `ratings` 状态

评分记录使用状态字段支持作废和修改历史：

- `active`：当前有效。
- `voided`：管理员作废。
- `superseded`：被同一普通用户后续修改评分或专家修改评分替代。

约束：

```sql
CREATE UNIQUE INDEX uq_active_rating
ON ratings(track_id, user_id, role)
WHERE status = 'active';
```

作用：

- 同一普通用户对同一首歌只能有一条有效评分。
- 作废后可在业务规则允许时再次产生新的有效评分。
- 专家修改评分时，旧记录变成 `superseded`，新记录为 `active`。

标签符合度字段：

- `tag_fit`：标签符合度枚举，仅歌曲有可展示标签时填写。
  - `not_fit`：完全不符合。
  - `partially_fit`：部分符合。
  - `very_fit`：非常符合。
- `tag_fit_comment`：标签符合度备注，最多 200 字。

标签符合度跟随一次评分记录保存。评分被修改时，旧评分变成 `superseded`，新评分保存新的标签符合度；评分被作废时，标签符合度也随该评分一起作废。标签符合度第一版不参与普通用户初筛、专家准入、拒绝或待复核规则。

## 10. ER 图

```mermaid
erDiagram
    USERS ||--o{ RATINGS : submits
    USERS ||--o{ SKIP_LOGS : skips
    USERS ||--o{ STATE_AUDIT_LOGS : operates
    BATCHES ||--o{ TRACKS : contains
    TRACKS ||--o{ RATINGS : has
    TRACKS ||--o{ SKIP_LOGS : has
    TRACKS ||--o{ ISSUE_MARKS : has
    TRACKS ||--o{ FILE_DUPLICATES : has
    TRACKS ||--o{ STATE_AUDIT_LOGS : has
    RATING_DIMENSIONS ||--o{ RATING_SCORES : defines
    RATINGS ||--o{ RATING_SCORES : contains
    USERS {
      int id
      string username
      string role
      string password_hash
      bool is_active
    }

    TRACKS {
      int id
      string display_code
      string relative_path
      string content_hash
      string status
      int batch_id
      int previous_track_id
    }

    RATINGS {
      int id
      int track_id
      int user_id
      string role
      string status
      decimal total_score
    }

    RATING_SCORES {
      int id
      int rating_id
      int dimension_id
      decimal score
    }
```

## 11. 路由设计

```text
GET  /login
POST /login/novice
POST /login/password
POST /logout

GET  /novice/rate
GET  /novice/history
GET  /novice/tracks/{track_id}/rerate
POST /novice/ratings
POST /novice/skips

GET  /expert/tracks
GET  /expert/tracks/{track_id}
POST /expert/tracks/{track_id}/ratings
GET  /expert/results

GET  /tracks/{track_id}/audio

GET  /admin
GET  /admin/tracks
POST /admin/tracks/novice-screening
GET  /admin/tracks/{track_id}
POST /admin/tracks/{track_id}/novice-screening
POST /admin/tracks/scan
POST /admin/tracks/{track_id}/state
POST /admin/ratings/{rating_id}/void
POST /admin/tracks/{track_id}/issues

GET  /admin/users
POST /admin/users
POST /admin/users/{user_id}
POST /admin/users/{user_id}/password

GET  /admin/export/tracks.csv
GET  /admin/export/tracks.xlsx
POST /admin/backups

GET  /health
```

HTMX 请求通过请求头区分，后端可返回完整页面或局部 HTML 片段。

## 12. 认证与会话

会话方案：

- 使用服务端签名 Cookie Session。
- Session 保存 `user_id`、`username`、`role`。
- 登录态默认 7 天有效。
- 禁用用户后，新请求检查 `is_active=false`，强制退出。

登录规则：

- 普通用户：只输入用户名；不存在时自动创建普通用户。
- 专家：用户名 + 密码。
- 管理员：用户名 + 密码。

密码：

- 使用 passlib bcrypt 哈希。
- 只存密码 hash。
- 密码最少 8 位。
- 密码 UTF-8 编码后最多 72 字节。

## 13. CSRF 与表单安全

CSRF 用于防止其他网站借用用户登录态发起修改操作。

实现：

- 登录后 session 中生成 `csrf_token`。
- 所有 POST 表单包含隐藏字段 `csrf_token`。
- HTMX 请求通过 `X-CSRF-Token` header 携带。
- 后端统一校验修改类请求。
- GET 页面、音频播放和导出下载不要求 CSRF。

所有表单字段必须后端二次校验，包括：

- 角色权限。
- 分数范围和 0.1 步长。
- 文本长度。
- 状态枚举。
- 排序字段白名单。
- 文件路径规范化。
- 歌曲状态是否允许当前操作。

## 14. 权限控制

普通用户：

- 可访问普通用户评分页。
- 可访问自己的已评分歌曲列表。
- 可播放处于普通用户可评状态的歌曲。
- 可在管理员触发初筛前，对仍处于普通用户阶段的已评分歌曲修改评分。
- 同一普通用户对同一歌曲同一时刻只能有一条 active 评分。

专家：

- 可访问专家评分池、评分详情、自己的评分结果。
- 可播放专家池或自己评分记录相关歌曲。
- 最终状态确定前可修改自己的评分。

管理员：

- 可访问管理后台所有页面。
- 可扫描、导出、备份、管理用户、作废评分、覆盖状态。
- 可单首或批量触发普通用户初筛。

防重复评分：

- 不使用 assignment token。
- 不使用 `rating_page_views`。
- 首次评分写入 active 评分。
- 修改评分时，将当前 active 评分改为 `superseded`，再写入新的 active 评分。
- 普通用户统计只计算 active 评分。
- 数据库 partial unique index 兜底。

## 15. 音频播放设计

接口：

```text
GET /tracks/{track_id}/audio
```

实现要求：

- 不暴露真实文件路径。
- 根据数据库相对路径拼接音源根目录。
- 做路径规范化校验，防止路径穿越。
- 支持 HTTP Range 请求，支持浏览器拖动进度条。
- 返回正确 `Content-Type`：`audio/mpeg` 或 `audio/wav`。
- 文件不存在返回 404，并记录播放失败日志。
- 不提供下载按钮。

第一版不做强防下载或音频加密。

### 15.1 音乐标签读取

标签文件固定为：

```text
audio/music_tag.json
```

实现放在 `services/music_tags.py`：

- 根据 `settings.paths.audio_library_dir / "music_tag.json"` 定位文件。
- 使用歌曲 `tracks.relative_path` 的文件名部分做精确匹配。
- JSON 顶层必须是 object；key 为音频文件名，value 为标签对象。
- 只读取 `scene_mapping` 和 `emotional_style`。
- `scene_mapping` 缺失或格式异常时视为没有场景标签。
- `emotional_style` 为空、`null` 或缺失时不展示情绪标签。
- 文件不存在、匹配不到或无可展示标签时，评分页不展示标签区域，也不要求填写标签符合度。
- JSON 解析失败时记录日志，不阻止评分。
- 使用 mtime 缓存 JSON 内容，文件修改后自动刷新。

`scene_mapping` 展示规则：

- 按 `score` 从高到低排序。
- 仅保留 `score >= 0.7`。
- 最多展示前 3 个 `scene`。
- 页面和导出均只展示 `scene` 文本，不展示分数。

有可展示标签时：

- 普通用户评分页和专家评分页都在播放器上方展示标签。
- 普通用户和专家都必须填写标签符合度。
- 标签符合度选项为：完全不符合、部分符合、非常符合。
- 标签符合度备注最多 200 字，和 MOS 备注/专家主观评价分开保存。

## 16. 播放时长统计

播放时长统计在用户 Windows 浏览器中执行，由页面 JavaScript 监听 `<audio>` 事件。

前端提交：

- `played_seconds`
- `max_position_seconds`
- `submit_elapsed_seconds`

后端不再用播放时长作为提交拦截条件。

这些数据可被懂技术的用户伪造，因此只作为行为记录和后续异常分析依据。第一版不做强风控。

## 17. 普通用户评分流程

```mermaid
flowchart TD
    A["普通用户登录"] --> B["GET /novice/rate"]
    B --> C["后端选择有效评分数最少且当前用户未评过的可评歌曲"]
    C --> D["返回评分页"]
    D --> E["用户播放音频并打 MOS"]
    E --> F["POST /novice/ratings"]
    F --> G{"是否已有当前用户 active 评分"}
    G -->|是| H["旧评分改为 superseded"]
    G -->|否| I["直接写入新评分"]
    H --> J["写入新的 active 评分和 rating_scores"]
    I --> J
    J --> K["更新普通用户统计"]
    K --> L["保持 novice_scoring"]
    L --> M["等待管理员触发初筛"]
```

普通用户初筛规则集中放在 `services/scoring.py`。

普通用户 MOS 评分控件默认显示 `1.0`，滑动条和数字输入框保持同步。提交评分不再要求播放满指定时长或指定比例，播放时长数据仅用于记录和后续异常分析。

普通用户评分进度：

- 实现放在 `services/ratings.py` 的 `novice_progress(db, user)`。
- 总数 = 当前 `novice_pending` / `novice_scoring` 歌曲数。
- 已评 = 当前用户在这些歌曲中的 active 普通用户评分数。
- 剩余 = 总数 - 已评。
- `GET /novice/rate` 和 `GET /novice/tracks/{track_id}/rerate` 都实时计算并传给模板。
- 进度只用于页面展示，不落库、不导出、不按批次筛选。
- 页面展示“当前待评总数 / 我已评 / 剩余未评”，替代旧的历史累计文案。

普通用户已评分列表：

- `GET /novice/history` 展示当前用户所有 active 普通用户评分。
- 页面只展示歌曲展示编号、自己的当前有效评分、评分时间和修改评分入口。
- 不展示歌名、作者、风格、来源文件名、来源路径、全局评分结果和最终状态。
- 如果歌曲仍处于 `novice_pending` 或 `novice_scoring`，可进入 `GET /novice/tracks/{track_id}/rerate` 修改评分。
- 如果歌曲已进入专家池、待复核、准入、拒绝或文件缺失，修改评分入口置灰，并提示 `当前歌曲已进入下一阶段，不能修改评分`。

普通用户修改评分：

- 修改评分沿用 `POST /novice/ratings`。
- 后端先校验歌曲状态必须仍处于普通用户阶段。
- 若当前用户已有该歌曲 active 评分，则旧评分改为 `superseded`，新评分写为 `active`。
- `ratings.superseded_by_rating_id` 指向新评分。
- 修改评分后只更新普通用户统计和普通用户收集状态，不自动进入专家池、拒绝或待复核。

管理员触发普通用户初筛：

- 单首触发：`POST /admin/tracks/{track_id}/novice-screening`。
- 批量触发：`POST /admin/tracks/novice-screening`。
- 批量触发按管理员歌曲列表当前筛选条件重新查询全部匹配歌曲，不只处理当前页展示的前 200 首。
- 只处理 `novice_pending` 和 `novice_scoring` 状态歌曲，其他状态计入跳过数量。
- 有效评分人数小于 3 时，保持普通用户阶段，不锁分，并提示继续收集评分。
- 有效评分人数大于等于 3 时，按普通用户初筛规则进入 `expert_pending`、`rejected` 或 `review_pending`，并锁定普通用户评分修改。
- 状态发生变化时写 `state_audit_logs`，`source=admin`，`reason=管理员触发普通用户初筛`。
- 批量触发后在管理员歌曲列表页展示匹配数量、处理数量、进入专家池、拒绝、待复核、人数不足和跳过数量。

MOS 评分页展示 1-5 分整数锚点描述，0.1 分仅作为微调用：

- 1 分：明显不适合，听感差或问题严重，不建议进入曲库。
- 2 分：整体偏弱，有明显短板，通常不建议使用。
- 3 分：基本可听但普通，缺少亮点，是否使用需要谨慎。
- 4 分：整体好听且完成度较高，适合进入进一步评审。
- 5 分：非常出色，记忆点强，明显适合进入曲库。

## 18. 专家评分流程

专家评分维度由 `rating_dimensions` 配置，不写死为数据库列。

专家提交后：

- 根据当前启用专家维度计算等权平均分。
- 总均分大于等于 4.0：准入。
- 总均分大于等于 3.5 且小于 4.0：待复核。
- 总均分小于 3.5：拒绝。

专家修改评分：

- 旧 active 评分改为 `superseded`。
- 新评分写为 `active`。
- 重新计算状态。

专家评分进度：

- 实现放在 `services/ratings.py` 的 `expert_progress(db, user)`。
- 总数 = 当前 `expert_pending` / `review_pending` 歌曲数。
- 已评 = 当前专家在这些歌曲中的 active 专家评分数。
- 剩余 = 总数 - 已评。
- `GET /expert/tracks` 和 `GET /expert/tracks/{track_id}` 都实时计算并传给模板。
- 进度只用于页面展示，不落库、不导出、不按批次筛选。
- 页面展示“当前待评总数 / 我已评 / 剩余未评”。

## 19. 状态机

状态和流转集中放在 `services/state_machine.py`。

```mermaid
stateDiagram-v2
    [*] --> novice_pending: 扫描入库
    novice_pending --> novice_scoring: 开始普通用户评分
    novice_scoring --> expert_pending: 管理员触发普通用户初筛通过
    novice_scoring --> rejected: 管理员触发普通用户初筛拒绝
    novice_scoring --> review_pending: 管理员触发普通用户初筛待复核
    expert_pending --> approved: 专家总均分 >= 4.0
    expert_pending --> review_pending: 专家总均分 3.5-4.0
    expert_pending --> rejected: 专家总均分 < 3.5
    review_pending --> novice_pending: 管理员送回普通用户池
    review_pending --> expert_pending: 管理员送回专家池
    review_pending --> approved: 管理员直接准入
    review_pending --> rejected: 管理员直接拒绝
    approved --> review_pending: 管理员退回复核
    rejected --> novice_pending: 管理员送回普通用户池
    rejected --> expert_pending: 管理员送回专家池
    novice_pending --> file_missing: 文件缺失
    expert_pending --> file_missing: 文件缺失
```

每次状态变化写 `state_audit_logs`，标明来源为 system 或管理员。

## 20. 扫描设计

扫描第一版同步执行。

流程：

- 管理员提交扫描请求。
- 服务端检查全局扫描锁。
- 递归扫描音源目录。
- 只识别 `.mp3` 和 `.wav`。
- 使用 `hashlib.sha256` 分块计算 content hash。
- 使用 Mutagen 解析时长、格式、码率。
- 扫描结果先形成内存列表。
- 短事务写入数据库。
- 返回扫描报告。

规则：

- 同一时间只允许一个扫描任务。
- 同一批次 hash 重复不重复入库，记录到 `file_duplicates`。
- 不同批次同 hash 可作为独立歌曲入库。
- 相同路径 hash 变化时，创建新版本歌曲记录。
- 单个文件失败记录失败项，继续处理其他文件。

如果后续扫描超过 1 到 2 分钟，再改成后台任务。

## 21. 标签与导出

标签：

- 第一版不提供 Excel/CSV 元数据模板导入。
- `metadata_import_template.xlsx` 不再使用。
- 歌曲标签直接从音源目录下的 `music_tag.json` 读取。
- 管理员页面不提供标签导入入口；更新 `music_tag.json` 后，系统通过 mtime 缓存自动读取新内容。

导出：

- 支持 CSV 和 Excel。
- 同步生成下载。
- 直接访问 `/admin/export/tracks.csv` 或 `/admin/export/tracks.xlsx` 时，默认导出准入列表。
- 管理员歌曲列表页点击导出时携带 `scope=filtered`、`status` 和 `keyword`，导出当前筛选结果。
- 当列表页状态筛选为空时，导出全部当前匹配歌曲，不回退为准入列表。
- 导出字段包含当前展示场景标签、当前展示情绪标签、普通用户标签符合度三档统计、专家标签符合度和专家标签符合度备注。

## 22. 列表、筛选与分页

所有管理和专家列表使用后端分页：

- 默认每页 50 条。
- query 参数保留筛选条件。
- HTMX 局部刷新表格。
- URL 可刷新和复制。
- 排序字段使用白名单。
- 大文本只展示摘要，详情页查看全文。

常用筛选：

- `status`
- `batch_id`
- `keyword`
- `issue_type`
- `sort`
- `order`

管理员歌曲列表展示字段：

- 歌名：`tracks.title`。
- 状态：歌曲当前状态的中文展示。
- 普通用户打分人数：当前 active 普通用户评分数量。
- 普通用户平均分：当前 active 普通用户评分的平均 MOS，无评分时显示 `-`。
- 专家打分人数：当前 active 专家评分数量。
- 专家平均分：当前 active 专家评分的平均分，无评分时显示 `-`。
- 播放：每行一个播放按钮，点击后把该歌曲音频加载到列表页顶部的共享播放器。
- 详细：进入 `/admin/tracks/{track_id}` 查看完整评分明细、问题标记、状态调整和审计日志。

列表页播放按钮使用 `/tracks/{track_id}/audio`，仍走管理员权限校验和 Range 音频接口，不暴露真实文件路径。

## 23. 日志

日志使用 Python 标准 `logging`。

日志文件由 `config.yaml` 配置，例如：

```text
D:/music_rating/logs/app.log
```

格式包含：

- 时间。
- 级别。
- 模块。
- request_id。
- user_id。
- 消息。

每个请求生成 `request_id`。

日志轮转：

- 单文件 20MB。
- 保留 10 个历史文件。

业务审计写数据库，文件日志用于运行问题排查。

## 24. 备份与恢复

SQLite 开启 WAL 后会产生：

- `app.db`
- `app.db-wal`
- `app.db-shm`

管理员手动备份时，后端使用 SQLite Online Backup API 生成一致性备份，不直接复制数据库文件。

备份包包含：

- 数据库备份。
- 配置文件。
- `music_tag.json`。

不包含音频文件。

备份目录由 `config.yaml` 配置。

定时备份第一版可使用 Windows 任务计划程序执行备份脚本。

恢复流程：

1. 停止 Windows 服务或关闭运行窗口。
2. 替换数据库文件。
3. 检查配置路径。
4. 重启应用。

### 24.1 内网交付与测试结果清理

交付到内网时，建议交付源代码、配置、文档和必要音源：

- `app/`
- `scripts/`
- `docs/`
- `migrations/`
- `audio/`
- `config.yaml`
- `requirements.txt`
- `run.bat`
- `README.md`

以下运行期文件不建议交付：

- `.venv/`
- `__pycache__/`
- `.pytest_cache/`
- `logs/`
- `data/app.db-wal`
- `data/app.db-shm`
- `data/backups/`

`data/app.db` 是否交付取决于目标：

- 如果内网要从空库开始，不交付 `data/app.db`，在内网运行 `python scripts\init_db.py` 和 `python scripts\create_admin.py` 初始化。
- 如果内网要保留当前已扫描歌曲和用户，则先关闭应用，再清理测试评分结果，最后只交付清理后的 `data/app.db`，不要交付 `app.db-wal` 和 `app.db-shm`。

清理测试评分结果使用：

```bat
.venv\Scripts\python scripts\clear_test_results.py --yes
```

脚本会先使用 SQLite Online Backup API 在 `data/backups/` 下生成数据库备份，然后执行：

- 删除 `rating_scores`。
- 删除 `ratings`。
- 删除 `skip_logs`。
- 删除 `issue_marks`。
- 删除 `state_audit_logs`。
- 将非 `file_missing` 歌曲重置为 `novice_pending`。
- 清空 `system_suggested_status`、`finalized_at`、`approved_at`。

脚本不会删除：

- 用户。
- 歌曲。
- 批次。
- 扫描记录。
- 重复文件记录。
- 评分维度配置。
- 音频文件。

## 25. 初始化

提供脚本：

- `scripts/init_db.py`：创建数据库表、补齐运行期新增字段、初始化评分维度、创建音源目录。
- `scripts/create_admin.py`：创建第一个管理员账号和密码。
- `scripts/clear_test_results.py`：清空测试评分、跳过、问题标记和状态结果，同时保留用户、歌曲和批次。

应用启动时只检查必要配置和数据库可用，不自动创建管理员。

评分维度初始化必须幂等，已存在则不重复插入。

## 26. 错误处理

统一错误处理：

- 未登录跳转登录页。
- 无权限返回 403。
- 找不到资源返回 404。
- 系统异常返回 500，不展示堆栈。
- 表单校验错误回显当前页面，不丢输入。
- HTMX 请求返回局部错误片段。
- 音频文件缺失返回 404，并记录播放失败日志。

扫描：

- 单个文件失败不终止整体扫描。

## 27. 测试策略

测试框架使用 Pytest。

单元测试覆盖：

- 普通用户初筛规则。
- 专家准入规则。
- 状态流转。
- 评分作废后重算。
- 0.1 分校验。
- `music_tag.json` 文件名精确匹配、top3 和阈值过滤。
- 标签符合度必填校验。
- 导出中的标签和标签符合度统计。
- 路径规范化和路径穿越防护。

集成测试覆盖：

- 普通用户登录、派歌、评分提交。
- 专家登录、评分提交。
- 管理员扫描、导出。
- 音频 Range 请求。

测试使用临时 SQLite 数据库和临时音源目录。

第一版不要求浏览器 E2E 自动化，但保留手工验收清单。

## 28. 手工验收清单

- Windows 服务器可通过 `run.bat` 启动。
- 内网 Windows 浏览器可访问 `http://服务器IP:8000`。
- 管理员可创建专家账号。
- 普通用户使用工号可登录。
- 管理员可扫描音源目录。
- 只入库 mp3 和 wav。
- `audio/music_tag.json` 可按音频文件名精确匹配歌曲标签。
- 普通用户和专家评分页在播放器上方展示场景标签 top3 和情绪标签。
- 有可展示标签时，普通用户和专家必须填写标签符合度。
- 标签符合度备注和 MOS 备注/专家主观评价分开保存。
- 普通用户评分页展示当前待评总数、我已评、剩余未评。
- 普通用户可在管理员触发初筛前，对仍处于普通用户阶段的已评分歌曲修改评分。
- 普通用户修改评分时只有最新 active 评分计入统计，旧评分保留为 `superseded`。
- 普通用户不需要满足播放时长即可提交评分。
- 普通用户评分页展示 MOS 1-5 分整数锚点描述。
- 普通用户提交或修改评分后不会自动进入专家池、拒绝或待复核。
- 管理员可单首或批量触发普通用户初筛。
- 管理员批量触发普通用户初筛时，按当前筛选条件处理全部匹配歌曲并展示汇总。
- 普通用户初筛规则在管理员触发后正确进入专家池、拒绝、待复核或继续普通用户评分。
- 专家评分池页和专家评分详情页展示当前待评总数、我已评、剩余未评。
- 专家可提交 7 个维度评分。
- 专家总均分自动决定准入、拒绝或待复核。
- 标签符合度不参与普通用户初筛和专家准入判断。
- 管理员可作废评分并触发状态重算。
- 管理员可导出 CSV/XLSX。
- 音频播放支持拖动进度条。
- `/health` 返回服务和数据库状态。
- 管理员可生成数据库备份。

## 29. 后续扩展预留

第一版保留以下扩展空间：

- SQLite 迁移 PostgreSQL/MySQL。
- 多专家评分和多专家准入规则。
- 专家维度权重。
- 后台扫描任务。
- 更严格的服务端播放日志校验。
- 接入企业账号体系。
- HTTPS 和反向代理。
- 音频波形展示。
- 曲库上线系统联调。

## 30. UI 设计实现说明

本轮页面改版已形成独立交付文档：`docs/ui_design_handoff.md`。

第一版 UI 按内网运营工具设计，采用浅色工作台风格：

- 登录页按普通用户和专家/管理员分区。
- 普通用户评分页只展示评分进度、播放器、盲评编号、模型标签、MOS 评分、MOS 评分描述、标签符合度、备注和跳过原因。
- 普通用户已评分页只展示歌曲编号、自己的当前有效评分、评分时间和重评入口。
- 专家评分池和专家评分详情保持盲评，不展示歌名、作者、风格、路径和普通用户统计；专家池和详情展示评分进度，专家详情展示模型场景标签和情绪标签。
- 管理员首页展示状态概览、音源目录、扫描摘要、扫描入口和备份入口。
- 管理员歌曲列表展示歌名、状态、普通用户打分人数、普通用户平均分、专家打分人数、专家平均分、播放按钮和详细入口。
- 管理员歌曲详情展示模型标签、状态覆盖、问题标记、评分明细、标签符合度、问题日志和审计日志。

前端实现仍使用 Jinja2 模板、原生 CSS 和少量原生 JavaScript，不引入前端构建链路。静态资源通过 `settings.app.version` 作为缓存版本号。

状态标签使用 `status_class(status)` 做语义化颜色映射；角色展示使用 `role_label(role)`。评分控件默认显示 `1.0`，滑动条和数字输入框保持同步。

专家评分维度和问题类型常量已恢复为正常中文。应用启动时的维度初始化会按角色和排序位置修正历史乱码维度名称，避免数据库里已有旧维度时重复插入新维度。


