# AGENTS.md · 给编码 Agent 的仓库约定

## 项目定位

LIVEFLOW Quant Studio：本地优先的抖音直播导流短视频量化诊断工作台。
后端 Python 标准库 `ThreadingHTTPServer`；前端原生 HTML/CSS/JS SPA；零第三方 Python 依赖、零 CDN、无数据库。

## 快速命令

```bash
# 前台启动（开发）
python product/app/server.py --port 8787 --no-open

# 或使用脚本
./scripts/bootstrap.sh --port 8787          # Linux/macOS
scripts\bootstrap.ps1 -Port 8787            # Windows

# 后台部署 + 自检（Agent 推荐）
./scripts/agent_deploy.sh --port 8787
powershell -ExecutionPolicy Bypass -File .\scripts\agent_deploy.ps1 -Port 8787

# 自检
python scripts/smoke.py --base http://127.0.0.1:8787
```

## 约束

- 不要提交 `product/userdata/`、`.run/`、`__pycache__/`、`*.pyc`、`.env`、日志、真实 API Key。
- DeepSeek Key 只能通过浏览器 localStorage、请求头 `X-DeepSeek-Key` 或进程环境变量 `DEEPSEEK_API_KEY` 使用；服务端不落盘、不写日志。
- 示例视频/截图/数据仅用于演示，不要替换为真实客户素材后提交。
- 修改前端后直接刷新；修改后端后重启服务并跑 `python scripts/smoke.py`。
- 客户版不得出现内部模型/skill/案例库/权重等内部术语；用 `?provider=1` 检查服务商模式。
- 不要改动冻结的评分权重/阈值/案例库数字；估算值必须标记 `estimated`。
- 提交前：`git status` 确认无敏感文件；`python -m py_compile` 检查后端语法。

## 关键目录

| 路径 | 内容 |
|---|---|
| `product/app/server.py` | HTTP 路由/静态文件/API 入口 |
| `product/app/core/` | 索引、诊断、AI、DeepSeek、项目/文件管理 |
| `product/app/web/` | 前端 SPA（pages/features/css/assets） |
| `product/data/` | 示例素材/索引/帧 |
| `scripts/` | 启动、后台部署、健康检查、冒烟 |
| `docs/` | 产品/模型/数据/汇报文档 |

## 验收基线（v3.4）

- `GET /api/health` → `version=3.4.0`、`samples_total=54`
- `GET /api/diagnosis?sample=43` → 4 维得分、`assessment`、结构化建议
- `GET /api/deepseek/models` → 含 `deepseek-flash` / `deepseek-v4-pro`
- 无 Key 时全部页面可用（离线基础评估）


