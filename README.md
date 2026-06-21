# 曲库打分工具

内网 Windows 服务器部署的一键成片配乐曲库评分工具。

## 快速启动

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python scripts\init_db.py
python scripts\create_admin.py
run.bat
```

专家和管理员密码规则：

- 至少 8 位。
- UTF-8 编码后不超过 72 字节。
- 数据库只保存 bcrypt hash，不保存明文。

浏览器访问：

```text
http://服务器内网IP:8000
```

## 配置

修改 `config.yaml`：

- `paths.audio_library_dir`：备选音源目录。
- `audio/music_tag.json`：模型标签文件，按音频文件名精确匹配。
- `database.url`：SQLite 数据库位置。
- `security.session_secret`：部署前必须替换为随机字符串。

## 主要流程

1. 管理员登录后扫描音源目录。
2. 普通用户按登录页提示使用工号登录，例如 `z00123456`，并打 MOS 分。
3. 如果 `audio/music_tag.json` 中有当前歌曲标签，普通用户需要评价标签符合度。
4. 普通用户可在管理员触发初筛前修改自己的评分和标签符合度。
5. 管理员单首或批量触发普通用户初筛，系统按规则进入专家池、拒绝、待复核或继续收集评分。
6. 专家账号密码由管理员手动添加，登录后提交多维评分；有标签时也需要评价标签符合度。
7. 系统按专家评分准入、拒绝或待复核，标签符合度第一版不参与准入判断。
8. 管理员导出 CSV 或 Excel 结果。

导出规则：

- 直接访问 `/admin/export/tracks.csv` 或 `/admin/export/tracks.xlsx` 时，默认导出“准入歌曲”。
- 在管理员歌曲列表页点击导出时，导出当前筛选结果；如果状态选择“全部状态”，则导出全部当前匹配歌曲。

## 页面设计

界面按内网运营工具重新设计，设计说明见 `docs/ui_design_handoff.md`。

- 普通用户和专家评分页保持盲评。
- 普通用户和专家评分页展示 `music_tag.json` 中命中的场景标签 top3 和情绪标签。
- 普通用户评分页、专家评分池页和专家评分详情页展示当前待评总数、我已评、剩余未评。
- 有标签时，普通用户和专家必须选择“完全不符合 / 部分符合 / 非常符合”，标签备注和评分备注分开保存。
- 普通用户评分页展示 MOS 1-5 分描述，帮助统一打分尺度。
- 普通用户可从“已评分”列表对管理员触发初筛前、仍处于普通用户阶段的歌曲修改评分，只有最新评分计入统计。
- 管理员歌曲列表展示歌名、状态、普通用户人数和平均分、专家人数和平均分，支持列表内播放和批量触发普通用户初筛。
- 页面样式由 `app/static/css/app.css` 统一维护，不依赖外部前端构建工具。

## 内网交付文件

建议交付以下文件和目录：

- `app/`：后端、页面模板、静态资源。
- `scripts/`：初始化、创建管理员、清理测试结果等维护脚本。
- `docs/`：需求、技术设计、页面设计说明。
- `migrations/`：数据库迁移说明。
- `audio/`：音源目录和 `music_tag.json` 标签文件。
- `config.yaml`：服务器端口、数据库、音源、日志等配置。
- `requirements.txt`：Python 依赖清单。
- `run.bat`：Windows 启动脚本。
- `README.md`：部署和维护说明。
- `data/app.db`：可选。只有需要保留已扫描歌曲、账号和评分记录时才交付；如果希望内网从空库开始，不交付该文件，内网运行 `python scripts\init_db.py` 重新初始化。

不要交付以下运行期或缓存文件：

- `.venv/`
- `__pycache__/`
- `.pytest_cache/`
- `tests/__pycache__/`
- `logs/`
- `data/app.db-wal`
- `data/app.db-shm`
- `data/backups/`

如果内网机器不能联网安装依赖，需要单独准备离线 Python 依赖包；不建议直接复制 `.venv/`，除非 Python 版本、系统路径和机器架构完全一致。

## 清空测试打分结果

如果要保留当前已扫描歌曲和用户账号，但清空测试评分和准入结果：

1. 先关闭正在运行的 `run.bat` 窗口，避免 SQLite 数据仍在 `app.db-wal` 中。
2. 执行清理脚本：

```bat
.venv\Scripts\python scripts\clear_test_results.py --yes
```

脚本会自动在 `data/backups/` 下备份当前数据库，然后删除：

- 普通用户和专家评分明细。
- 跳过记录。
- 问题标记。
- 状态变更审计日志。

同时会把非“文件缺失”的歌曲状态重置为“普通用户待评”，并清空系统建议状态、准入时间和终态时间。

如果不需要自动备份，可以执行：

```bat
.venv\Scripts\python scripts\clear_test_results.py --yes --no-backup
```

如果要完全空库交付，不需要运行清理脚本，直接不要交付 `data/app.db`；内网机器启动前执行：

```bat
python scripts\init_db.py
python scripts\create_admin.py
```


