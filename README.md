# LIVEFLOW Quant Studio · 导流短视频量化工作台

> 把一条抖音直播导流短视频，自动拆成**时间轴 + 口播 + 关键帧**，用一套冻结的量化框架给出**内容导流力诊断**，再生成**精确到时间段的改写建议**。
>
> **本仓库内容对应最终交付包（产品 v3.4.1 / Round11）**：产品源码、示例素材、文档、PPT、截图均取自该版本；根 README 与 `scripts/`、`AGENTS.md` 是面向 GitHub/Agent 的部署增强。
> **v3.4.1（R12）**：修复拆解/诊断过程中的画面抖动、字号跳变与重复渲染，加载改为骨架 + 阶段进度动画；运行时字体改写已移除，字号由 CSS 保底。
> **评分校准（Raw-data Anchor）**：展示分按 54 条原始样本的 v1/DEI 分布与 y_share 分位分段标定，高穿透样本落在 80–87，低分不再挤在 30–60；只校准展示口径，不改变冻结特征、权重与阈值。
>
> 本地优先、零 CDN、零数据库、零 npm；只用 Python 标准库即可启动。无 DeepSeek Key 也能跑**离线基础评估**，有 Key 自动升级为 LLM 深度建议。

<p align="center">
  <a href="#快速开始"><img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white"></a>
  <a href="#快速开始"><img alt="Zero deps" src="https://img.shields.io/badge/runtime-stdlib%20only-2ea44f"></a>
  <a href="#deepseek-可选"><img alt="DeepSeek" src="https://img.shields.io/badge/LLM-DeepSeek--flash%20%2F%20v4--pro-4C6EF5"></a>
  <a href="#license"><img alt="License" src="https://img.shields.io/badge/code-MIT-blue"></a>
</p>

![选择性修改：只改该改的段](product/docs/screenshots/v3_4/01_selective_advice.png)

---

## 这是什么

LIVEFLOW Quant Studio 是一个**本地运行**的短视频诊断工作台，面向美妆/直播商家的「直播间导流短视频」场景：

- 上传视频或**整个拆解素材包（.zip/文件夹）** → 自动抽帧、识别口播文本、建立统一素材索引；
- 每条视频自动给出**内容导流力分数 / 档位 / 置信度 / 4 维得分**，并展示图表、术语解释、关键帧证据；
- 对**每个时间段**给出有顺序、可执行的修改建议：本片原台词 → 具体问题 → 改写台词 → 画面怎么改 → 为什么这样改；
- 全程本地存储，客户数据不上传服务器；DeepSeek Key 只在浏览器/请求头中使用，不落盘。

> 说明：这是本地原型，不是 SaaS，不宣称成交额/ROI/GMV 预测；模型与案例库为内置冻结版本。`?provider=1` 是服务商模式，客户版默认隐藏内部模型细节。

## 核心能力（v3.4）

| 模块 | 你能得到什么 |
|---|---|
| **我的视频** | 3 个入口：导入视频 / 导入素材包(.zip) / 导入文件夹；自动解包、识别视频+文案+keyframes+features；上传即索引 |
| **独立拆解页** | 点击视频行进入 `#/video?video=<id>`：播放器 + 索引摘要 + Tabs **时间轴 / 关键帧 / 文本 / 文件** + 播放/诊断/删除 |
| **视频诊断** | 跨项目总览（分数/档位/置信度/状态/时间）、筛选排序、点击进入 1:1 详情 |
| **量化诊断** | 内容导流力分数、4 维得分（缺失实测时用内容特征估算并标注）、雷达/维度条/指标表/时间轴热力 |
| **四阶段拆解** | 钩子（只取 0–≤5s）/ 产品介绍 / 福利机制 / 进房引导；每阶段含逐段口播+画面+阶段小结；缺位阶段 `missing=true` 并给**补拍/补说建议**，UI 显示「本片缺少 X 阶段」 |
| **全时长覆盖** | 时间轴从 0 覆盖到 duration、首尾闭合；缺段自动 `estimated` 补齐并注明；显示「覆盖 100%」 |
| **选择性修改** | 分析覆盖全片 ≠ 全部都要改：每片只挑该改的段（43 8 段→改 5 保持 3；47 10 段→改 5 保持 5），`advice_summary` 显示「共 N 段/改 M 段/保持 K 段」；`kept_segments` 有原因、**不给改法** |
| **去同质化** | 同阶段 rewrite/visual/issue/why Jaccard<0.75 且无包含；product 段最多 1–2 段且各段改写/画面不同，不共用同一句模板 |
| **逐段建议** | 仅对 changed 段：完整原台词 quote、完整改写 rewrite（可照读）、具体画面 visual（主体/景别/动作/关键帧时间）、why、`index_ref`/目标秒数；禁模板句、无「…」截断 |
| **统一跳转** | 所有 seek 0≤t≤duration、显示目标秒数、NaN/越界钳制；点击 currentTime 对齐 ≤0.5s；时间轴/关键帧/热力/建议共用同一时间轴 |
| **术语解释** | 内容导流力、钩子力、证明力、机制力、CTA 等 hover 卡：定义 + 怎么看 + 本片值 |
| **离线可用** | 无 Key 时：规则拆解 + 离线基础评估（分数 + 4 维 + 说明）；不空白、不伪造 |
| **DeepSeek（可选）** | 设置里填 Key，自动获取 `deepseek-flash` / `deepseek-v4-pro` 模型列表，支持「测试连接」；有 Key 时升级为 LLM 结构化建议 |
| **视觉 v3.4** | 主内容居中 max 1400、正文 17/次要 15/标注 14、热力 4 档、选择性建议摘要/保持段、柔和渐变/SVG 细节、180–220ms 动效、移动端单列 |

### 截图

| 选择性建议（共 8 段/改 5/保持 3） | 保持不变段（有原因、无改法） |
|---|---|
| ![](product/docs/screenshots/v3_4/01_selective_advice.png) | ![](product/docs/screenshots/v3_4/02_kept_segments.png) |

| 修改卡（quote/rewrite/visual/why） | 四阶段拆解 |
|---|---|
| ![](product/docs/screenshots/v3_4/03_changed_cards.png) | ![](product/docs/screenshots/v3_4/04_video_four_stages.png) |

更多：`product/docs/screenshots/v3_4/`（7 张，1920×1080）｜完整产品说明：[09_可视化交互产品说明.md](09_可视化交互产品说明.md)｜汇报 PPT：[05_汇报PPT.pptx](05_汇报PPT.pptx)

---

## 快速开始

### 环境要求

| 依赖 | 是否必须 | 说明 |
|---|---|---|
| Python **3.10+** | 必须 | 只用标准库；无需 pip install |
| ffmpeg | 可选 | 视频抽帧/索引；没有时仍可上传已有文案+关键帧的素材包 |
| 现代浏览器 | 必须 | Chrome / Edge / Safari 等 |
| DeepSeek API Key | 可选 | 不填 = 离线基础评估；填了 = LLM 深度建议 |

### Windows（普通用户）

```bat
git clone https://github.com/Lorenzo-TTY/duanshipindaoliu.git
cd duanshipindaoliu
scripts\bootstrap.ps1
```

如果 PowerShell 执行策略阻止脚本：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\bootstrap.ps1
```

### macOS / Linux（普通用户）

```bash
git clone https://github.com/Lorenzo-TTY/duanshipindaoliu.git
cd duanshipindaoliu
chmod +x scripts/*.sh
./scripts/bootstrap.sh
```

浏览器打开 **http://127.0.0.1:8787** 即可。默认端口被占用时可用 `--port 8790` 指定。

---

## 面向 AI Agent：一键下载 / 配置 / 部署（可直接复制）

下面每一段都可以**原样复制给 Claude Code、Cursor、Codex、OpenCode、DSH 等 Agent**。脚本会自动检查 Python、启动本地服务、等待健康检查并输出访问地址；不要提交/回显 API Key。

### 方式 A：Linux / macOS / WSL（后台启动 + 自检，推荐给 Agent）

```bash
# 1) 下载（浅克隆，速度更快）
git clone --depth 1 https://github.com/Lorenzo-TTY/duanshipindaoliu.git
cd duanshipindaoliu

# 2) 可选配置 DeepSeek Key（不配置也能离线运行）
export DEEPSEEK_API_KEY="sk-你的Key"

# 3) 一键后台启动 + 健康检查 + 冒烟测试
./scripts/agent_deploy.sh --port 8787

# 4) 查看结果
#    URL:  http://127.0.0.1:8787
#    log:  .run/server.log
#    pid:  .run/server.pid
```

停止：

```bash
./scripts/stop_server.sh
```

### 方式 B：Windows PowerShell（后台启动 + 自检，推荐给 Agent）

```powershell
git clone --depth 1 https://github.com/Lorenzo-TTY/duanshipindaoliu.git
Set-Location .\duanshipindaoliu

# 可选：不设置也能离线运行
$env:DEEPSEEK_API_KEY = "sk-你的Key"

# 一键后台启动 + 健康检查 + 冒烟测试
powershell -ExecutionPolicy Bypass -File .\scripts\agent_deploy.ps1 -Port 8787

# URL: http://127.0.0.1:8787  log: .run\server.log  pid: .run\server.pid
```

停止：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\stop_server.ps1
```

### 方式 C：交给 Agent 的完整任务提示词（复制粘贴）

```text
你是一名部署工程师。请在本机把 LIVEFLOW Quant Studio 部署起来，并做最小验收。

要求：
1. 克隆仓库：git clone --depth 1 https://github.com/Lorenzo-TTY/duanshipindaoliu.git
2. 进入目录，检查 Python 版本 >= 3.10；不要安装任何第三方 Python 包（项目零依赖）。
3. 若环境变量 DEEPSEEK_API_KEY 已提供，保留它；不要打印、写入文件或提交到 git。
4. 启动：Linux/macOS 运行 ./scripts/agent_deploy.sh --port 8787；Windows 运行
   powershell -ExecutionPolicy Bypass -File .\scripts\agent_deploy.ps1 -Port 8787
5. 等待健康检查通过，确认：
   - GET http://127.0.0.1:8787/api/health 返回 version=3.4.1、samples_total=54；
   - GET /api/diagnosis?sample=43 返回 4 维得分、assessment、结构化建议；
   - GET /api/deepseek/models 返回 deepseek-flash/deepseek-v4-pro（无 Key 也可返回内置列表）。
6. 输出：访问 URL、进程 PID、日志路径、健康检查与冒烟测试结果；如有失败，输出具体命令与错误，不要猜测。
7. 不要修改产品代码；不要清空 product/userdata；不要提交任何 Key。
```

### Agent 落地后的最小自检命令

```bash
curl -fsS http://127.0.0.1:8787/api/health | python -m json.tool | head -40
curl -fsS "http://127.0.0.1:8787/api/diagnosis?sample=43" | python -m json.tool | head -60
python scripts/smoke.py --base http://127.0.0.1:8787
```

> 如果没有浏览器/图形界面，服务仍可启动；Agent 可用上面的 curl 验证 API。`DEEPSEEK_API_KEY` 为空时，所有页面仍可用离线基础评估。

---

## DeepSeek（可选）

### 填 Key 的三种方式（任选一种）

1. **UI（推荐给普通用户）**：打开页面 → 右上角设置 → 填入 API Key → 选择模型 → 点「测试连接」。
2. **环境变量（推荐给 Agent/容器）**：

```bash
export DEEPSEEK_API_KEY="sk-..."
# 模型在页面设置中选择（默认 deepseek-flash）
./scripts/bootstrap.sh
```

Windows：

```powershell
$env:DEEPSEEK_API_KEY = "sk-..."
# 模型在页面设置中选择（默认 deepseek-flash）
.\scripts\bootstrap.ps1
```

3. **请求头（给二次开发/API 调用）**：`X-DeepSeek-Key: sk-...`，可加 `X-DeepSeek-Model: deepseek-flash`。

### 模型

| 模型 ID | 适用 |
|---|---|
| `deepseek-flash` | 默认；响应快、成本低，适合逐段建议/对话 |
| `deepseek-v4-pro` | 更强推理与写作，适合深度诊断/长文改写 |
| `deepseek-chat`、`deepseek-reasoner` | 兼容旧配置 |

- 设置页会从官方 `/models` 动态读取模型列表；无 Key 时展示内置推荐。
- Key 只在浏览器 localStorage 或请求头/进程环境中使用，服务端不落盘、不写日志。

### 无 Key 时会发生什么

- 诊断照常返回：**离线基础评估**（内容导流力 + 4 维基础分 + 解释），并标注 `estimated`；
- 建议仍会引用本片台词/画面，按时间排序（规则生成，质量低于 LLM）；
- 设置页「测试连接」会提示 MISSING_API_KEY，而不是 500。

---

## 使用流程（产品内）

1. 打开 `http://127.0.0.1:8787`；
2. 「我的视频」→ **导入视频 / 导入素材包(.zip) / 导入文件夹**；上传后自动进入「拆解中」→「索引完成」；
3. 点击视频行 → **拆解页**：看时间轴/关键帧/文本，或点「诊断」；
4. 侧栏「视频诊断」→ 总览列表 → 点击进入单条详情；
5. 详情里看量化图表、关键帧证据、**逐段建议**；可「继续问 AI」或看历史版本；
6. 右上角设置 → DeepSeek Key / 模型 / 测试连接。

### 素材包建议结构

```
我的素材包/
├── 视频.mp4
├── 文案.txt            # 或 字幕.srt；自动识别 UTF-8/GBK
├── keyframes/          # 或 frames/；jpg/png/webp
│   ├── 000.jpg
│   ├── 001.jpg
│   └── ...
└── features.json       # 可选：时长/镜头等特征
```

直接上传 `.zip` 也可以；后端会安全解包并识别视频/文本/关键帧，上传后自动索引。

---

## 项目结构

```
.
├── README.md                    # 本文件（中文总览 + Agent 部署）
├── AGENTS.md                    # 给编码 Agent 的仓库约定
├── .env.example                 # 环境变量示例（不含真实 Key）
├── scripts/
│   ├── bootstrap.sh / .ps1      # 前台一键启动
│   ├── agent_deploy.sh / .ps1   # 后台启动 + 健康检查 + 冒烟（Agent 推荐）
│   ├── stop_server.sh / .ps1    # 停止后台服务
│   └── smoke.py                 # 纯标准库自检脚本
├── product/                     # 产品源码与运行时
│   ├── app/                     # Python stdlib 服务 + 前端 SPA
│   ├── config/                  # 产品配置
│   ├── data/                    # 示例索引/关键帧/示例视频
│   ├── docs/screenshots/v3_4/   # 官方截图
│   ├── start.bat / start.sh     # 产品自身启动脚本
│   └── README.md                # 产品说明
├── 01_数据审计与洞察报告.md ... 08_工具链与插件扩充说明.md  # 数据/模型/产品/汇报文档
├── figures/                     # 模型图与可视化
├── skills/                      # 内置 daoliu-quant skill
├── 10_演示Demo/                 # 演示视频
└── data/                        # 样例数据
```

### 技术栈

- 后端：Python 3.10+ 标准库 `ThreadingHTTPServer`，零第三方依赖；
- 前端：原生 HTML/CSS/JS 单页应用，零 CDN、离线可用；
- 视频：ffmpeg（可选）抽帧；口播文本优先 sidecar，其次 Whisper（可选外部环境）；
- 模型：`daoliu-quant` v2.0.0-frozen（DEI 多因子框架）+ 内置规则 + 可选 DeepSeek；
- 存储：本地 `product/userdata/`（JSON），无数据库、无云依赖。

---

## 主要 API（本地）

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/health` | 健康检查/版本/能力 |
| GET | `/api/samples` | 54 条案例（内部路由，客户模式 403；服务商模式 `?provider=1` 可用） |
| GET | `/api/diagnosis/overview` | 诊断总览 |
| POST | `/api/diagnosis` | 诊断（`video_id`/`sample_id`） |
| GET | `/api/diagnosis?sample=43` | 示例诊断（免上传） |
| GET | `/api/videos` | 视频列表 |
| POST | `/api/projects/{pid}/files` | 上传视频/zip/文件夹文件 |
| GET | `/api/videos/{id}/material` | 拆解页数据 |
| DELETE | `/api/videos/{id}` | 删除视频及索引/诊断 |
| GET | `/api/deepseek/models` | 模型列表（Key 可选） |
| POST | `/api/deepseek/test` | 测试 DeepSeek 连通性 |
| POST | `/api/chat` | 对话/追问 |

完整契约见 `product/app` 内接口实现与 `09_可视化交互产品说明.md`。

---

## 开发 & 测试

```bash
# 前台启动（开发）
cd product
python app/server.py --port 8787 --no-open

# 一键自检（需服务已启动）
python scripts/smoke.py --base http://127.0.0.1:8787

# 后端冒烟/回归（可选，仓库内含测试脚本）
python work/product_build/smoke_r8.py 2>/dev/null || true
```

- 修改前端后刷新即可，无需构建；
- `product/userdata/` 是运行时数据，已加入 `.gitignore`，不会提交；
- 提交前请确认没有 `.env`、Key、日志、用户视频进入 git。

---

## 常见问题

**Q：启动后浏览器打不开/端口被占用？**
A：用 `--port 8790` 指定新端口；Windows 可 `scripts\bootstrap.ps1 -Port 8790`。

**Q：没有 ffmpeg 能上传视频吗？**
A：能。已有文案+关键帧的素材包不受影响；没有 ffmpeg 时自动抽帧不可用，可在「我的视频」上传带 sidecar 的素材包。

**Q：必须装 Node/npm 吗？**
A：不需要。纯 Python 标准库 + 原生前端。

**Q：Key 会保存在服务器吗？**
A：不会。服务端只在请求头/进程环境变量中临时使用；浏览器只存 localStorage。不要把 Key 写进仓库。

**Q：诊断分数是真实成交预测吗？**
A：不是。分数是内容侧相对评估，用于优化排序，不承诺成交/ROI/GMV；部分维度为内容估算并标注 `estimated`。

**Q：上传的素材会离开本机吗？**
A：默认全部本地处理；只有主动调用 DeepSeek 时，文本/索引摘要会发送到 DeepSeek API（Key 由你提供）。

---

## 文档索引

- [产品说明 v3.4](09_可视化交互产品说明.md)
- [数据审计与洞察](01_数据审计与洞察报告.md)
- [量化模型 v2](02_导流短视频量化模型_v2.md)
- [Agent Skill 框架设计](03_Agent_Skill框架设计.md)
- [演示与验收](04_演示与验收.md)
- [汇报 PPT](05_汇报PPT.pptx)
- [产品 README](product/README.md)（更细的页面/API 说明）
- [演示视频](10_演示Demo/LIVEFLOW_产品演示.mp4)（v2 界面，v3.4 待重录）

---

## License

- **代码**：MIT License，见 [LICENSE](LICENSE)。
- **示例视频/截图/数据**：仅用于本项目本地演示与评测，版权归原始内容权利人；请勿用于商业再分发。
- **模型/评分**：仅用于内容优化参考，不构成成交、ROI 或平台流量承诺。

如果这个项目对你有帮助，欢迎 Star ⭐ / 提 Issue。

---

> **文档版本：v3.4.1（Round11 选择性建议 + R12 UX 稳定性）** ｜ 更新：2026-12-02 ｜ 产品说明：[09_可视化交互产品说明.md](09_可视化交互产品说明.md)


