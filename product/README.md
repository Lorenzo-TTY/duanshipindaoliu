# LIVEFLOW Quant Studio · 导流短视频量化工作台（本地全栈）

> **v3.4.1（R12 UX 稳定性）**：四阶段拆解（钩子 0–≤5s/产品/福利/进房）+ 全片分析覆盖 100% → 诊断详情给 **选择性修改**：不是所有段都改（43 8 段→改 5 保持 3；47 10 段→改 5 保持 5），`advice_summary` 显示「共 N 段/改 M 段/保持 K 段」；`kept_segments` 只说明原因、不给改法；changed 段给完整 quote/rewrite/visual；同阶段/同 product 段去同质化（不共用同一句）；所有建议可跳到对应秒数。
> 量表降级为**可选**（不知道从哪拍时 2–3 分钟理清推广信息 → 可照拍脚本）；客户版 5 项导航、浅色、大字号；内部模型/skill/案例库对客户黑箱，`?provider=1` 服务商模式可查。
>
> **v3.4.1（R12）**：修复拆解/诊断画面抖动、字号跳变与重复渲染；加载改骨架 + 阶段进度动画；运行时字体改写已移除（fontFixed/inline=0），字号由 CSS 保底；pageAdds=2、CLS 0.0859、indexing delta=0（pct 9→20）、失败重试、16:9/390/reduced-motion 回归通过。
> **v3.4.1 评分校准**：展示总分/维度分按 54 条原始样本的 v1/DEI 分布与 y_share 分位分段标定（高穿透样本 80–87，低分不再挤在 30–60）；不改冻结特征、权重、阈值。
> 本地原型，非 SaaS；不宣称成交/ROI 预测。模型与 skill **全部内置**，无需额外导入。
> 📖 完整产品说明：[`../09_可视化交互产品说明.md`](../09_可视化交互产品说明.md)｜交付包总览：[`../README.md`](../README.md)｜产品截图：[`docs/screenshots/v3_4/`](docs/screenshots/v3_4/)（7 张，1920×1080）


## 0. v3.4 选择性建议 + 去同质化（Round11，先看这里）

**五个导航**：首页 / 量表填写（可选） / 我的视频 / 视频诊断 / 帮我看看（设置=顶栏齿轮）。

**核心流程（在 v3.3 四阶段/全覆盖基础上）**：我的视频 → 导入/拆解 → 四阶段拆解页（分析覆盖 100%，钩子 0–≤5s，缺位补拍补说）→ 诊断详情：
- 顶部 `advice_summary`：「**共 N 段，建议修改 M 段，其余 K 段保持**」+「分析覆盖 100% · 改动覆盖 X%」；示例 43：共 8 段 → **改 5 / 保持 3**（改动覆盖 93.4%）；47：10 段 → **改 5 / 保持 5**；稀疏 5 段 → 改 4 / 保持 1（product 上限 3/2 + note）。
- **只渲染 changed 段修改卡**：quote 完整原台词、rewrite 完整可照读、visual 引用本片主体/景别/动作/关键帧时间、why、目标秒数「跳到这段」；changed 段时间全部合法可跳。
- **kept_segments（保持不变）**：折叠/横条显示段名+时间+原因（如「这段已有产品演示，信息已足够」）；**不显示 rewrite/visual**，避免误以为漏看。
- **去同质化**：同一阶段 rewrite/visual/issue/why 归一化 Jaccard<0.75 且无包含；product 段最多 1–2 段且各段改写/画面不同，不共用同一句（如「这瓶粉饼我直接上半张脸…」不能重复）。
- **双覆盖口径**：分析覆盖 `reviewed_coverage_pct=100%`（全片）；改动覆盖 `changed_coverage_pct` 可 <100%（只统计改的段）；两者分开展示，不混用。

**R10 能力保留**：四阶段（钩子 0–≤5s/产品/福利/进房）、缺位阶段补拍/补说、关键原因 3 条口语化、全时长分析、热力 4 档、统一 seek（0≤t≤duration、对齐≤0.5s）、时间轴/建议 index_ref 对齐。

**DeepSeek（可选）**：设置 → 模型列表（`deepseek-flash` 默认 / `deepseek-v4-pro`）+「测试连接」；Key 仅浏览器 localStorage、请求头传递、不落盘；无 Key 离线基础评估。

**视觉/工程**：主内容居中、正文 17/次要 15/标注 14；移动端单列；`?noanim=1` 截图；`python app/server.py --clean-userdata` 可重置。

## 1. 快速启动

### Windows（推荐）
```bat
双击 start.bat
```
或命令行：
```bat
cd deliverables\product
start.bat                       :: 自动找 Python 3.10+，端口占用自动 +1，自动开浏览器
python app\server.py --port 8787        :: 手动方式
python app\server.py --port 8787 --open
```

### macOS / Linux
```bash
cd deliverables/product
./start.sh
# 或
python3 app/server.py --port 8787 --open
```

启动成功后访问 **http://127.0.0.1:8787**（端口被占用会自动 +1，日志会打印实际地址）。
停止：`Ctrl+C`。交付/重装前可用 `python app/server.py --clean-userdata` 清空项目工作区数据。

## 2. 依赖与环境

| 项 | 要求 | 说明 |
|---|---|---|
| Python | **3.10+**（零第三方依赖） | 服务端/内置 skill 均为标准库实现；`start.bat` 自动探测 `py -3`/`python`/`python3`，也可设 `PRODUCT_PYTHON` 指定解释器 |
| ffmpeg | **可选**（视频拆解需要） | 自动探测 PATH / `config/product.json` 的 `ffmpeg` 字段 / 环境变量 `FFMPEG_PATH`；缺失时除「上传 mp4 拆解」外全部功能可用 |
| Pillow + numpy | 可选（自动画面指标） | 服务会自动探测「带 numpy+Pillow 的 Python」运行 skill；没有时拆解仍返回镜头/阶段/关键帧，自动画面指标标注不可用 |
| 网络 | 不需要（除非配置 DeepSeek） | 前端零 CDN/外链；DeepSeek 调用仅在用户配置 Key 后访问 `https://api.deepseek.com` |
| 浏览器 | Chrome / Edge（推荐） | 原生 HTML/CSS/JS，无构建步骤 |

## 3. 内置模型与 Skill（开箱即用）

- **内置 skill**：`app/skill/` 是 `daoliu-quant **v2.0.0-frozen**` 的完整 vendor 副本（197 文件：SKILL.md / config / references / assets / examples / scripts / tests / evals / VALIDATION_v2 / VERSION）。
  运行时**只**读取 `app/skill/`，不依赖 `deliverables/skills/` 外部路径；副本内已清理本机绝对路径。
- **内置数据**：`data/samples.json`（54 条案例）、`data/model_spec_ui.json`（冻结模型 UI 摘要）、`data/frozen_metrics.json`（交付数字）、`data/assets/case_{43,47,53,31,15}/`（封面/关键帧/报告）。
- **量化模型**：DEI（导流效果指数）= 4 效果维度（导流份额/引流效率/规模与承接/流量能力）按「类别×意图」条件化权重加权；
  分档阈值 S≥67.04 / A≥54.90 / B≥46.02 / C≥38.52（valid n=35）；v1 内容二维评分（钩子力 0.8 + 画面说服力 0.2）兼容保留。
- **双口径 DEI（不可混用，UI/文档都需标注）**
  | 口径 | 字段 | 含义 | 来源 |
  |---|---|---|---|
  | A 实测 | `dei_measured` / `dei_measured_tier` | 用直播间实测指标 I1-I9 计算，衡量真实导流效果 | 冻结 indicator_scores；54 条案例均有 |
  | B 内容代理 | `dei_content` / `dei_content_tier` | 基于文案/画面特征 + 类别先验估算的「内容导流潜力」，provisional，不是直播间实测 | skill v2 分析 / 5 个 featured 案例 |
  | —— | `caliber` / `caliber_note` | 当前主口径 + 人话说明 | 每次分析返回 |
  样例 43：`dei_measured=44.68/C`（口径 A），`dei_content=55.81/A`（口径 B）。
- **通俗化内容层**（商家/运营友好，术语不删只加解释）：术语词典 **92 条**（通俗 81 / 进阶 11）、一句话结论模板 **38 条**、建议库 **65 条**（P0 15 / P1 34 / P2 16，生成时保证 ≥8 条/视频，5 样例实际 12/8/12/11/12）、免责话术 **10 条**；分档通俗映射 S=标杆样板 / A=值得投放 / B=及格线 / C=需要优化 / D=建议重做。文案层 JSON **已随产品内置**（`app/web/js/content/{glossary,plain_language,advice_library,content_manifest}.json`，约 260KB，无需联网/无需配置；缺失时 explain_metric 回退内置 22 条）。验收见 `work/product_content/content_validation.md`。
- **AI 适配层**：DeepSeek 对话（工具循环，7 个内置工具含 `explain_metric`）+ 离线规则助手 + `narrate` 通俗叙述；`work/product_build/test_ai.py` **56/56 OK**（与 skill 的 48 单测是两套）；契约见 `work/product_build/AI_CONTRACT.md`，配置见 §4。

## 4. DeepSeek 配置（可选）

- 入口：页面「AI 助手」右上角设置（API Key / Base URL / 模型），Key **只存浏览器 localStorage**，
  请求时通过 `X-DeepSeek-Key` 请求头传给本地服务，服务端仅内存转发，**不落盘、不打印、不进日志**。
- 默认：`base_url=https://api.deepseek.com`、`model=deepseek-chat`（可选 `deepseek-reasoner`）。
- **无 Key 也能用**：自动进入离线规则助手（意图路由 + 内置分析工具直调 + 明确标注「离线模式」），
  并可用本地模板生成通俗诊断叙述/改写草稿（`/api/narrate`）。
- 服务端配置：`config/product.json` 的 `deepseek.{base_url,model,timeout_s}`（**不要在此填 Key**）；
  `config/deepseek.example.json` 为配置示例。

## 5. 功能与接口

| 能力 | 接口 | 说明 |
|---|---|---|
| 健康/能力探测 | `GET /api/health` | 版本、skill 版本、DeepSeek/ffmpeg/项目工作区能力 |
| 模型口径 | `GET /api/model` | 4 维/9 指标/三层权重/18 行类别矩阵/阈值/12 条边界声明 |
| 案例库 | `GET /api/samples` · `GET /api/samples/{id}` · `GET /api/samples/{id}/report` | 54 条案例 + 详情 + 报告 HTML |
| 内容分析 | `POST /api/analyze` | 文案+画面特征 → v1 评分 + v2 分类/DEI + **key_reasons / advice(P0-P2) / timeline / benchmark / glossary_ids** 结构化结果 + 双口径 DEI |
| 实测 DEI | `POST /api/indicators` | I1-I9 实测（或原始指标）→ 4 维/指标子分/敏感性/DEI（口径 A） |
| 视频拆解 | `POST /api/decompose` → `GET /api/decompose/{job_id}` / `.../frames/{f}` | mp4 → 抽帧/场景/镜头/四阶段（可带时间轴文案）+ 自动画面指标 + 语义填表建议；支持 Range |
| 通俗叙述 | `POST /api/narrate` | 结构化分析 → 通俗诊断叙述/建议文案/改写草稿（DeepSeek 优先，无 Key 模板） |
| AI 助手 | `POST /api/chat` | DeepSeek 对话 + 内置工具调用；无 Key 离线规则模式 |
| 项目工作区 | `/api/projects*` `/api/jobs*` `/api/files` | 多级文件夹拖拽导入、批量分析队列、项目报告、视频/帧 Range 静态服务 |
| 技能与评测 | `GET /api/skill` | 内置 skill 版本、48 单测、18 eval、7 步工作流、评测数字 |

完整字段/错误码见 `work/product_build/API_CONTRACT.md`（前端/QA 以此为准）。

## 6. 目录结构

```
deliverables/product/
├── README.md                  # 本文件
├── start.bat / start.sh       # 一键启动
├── config/
│   ├── product.json           # 端口/ffmpeg/skill 解释器/userdata/limits/DeepSeek 占位
│   └── deepseek.example.json  # DeepSeek 配置示例（不含真实 Key）
├── app/
│   ├── server.py              # stdlib ThreadingHTTPServer：静态 + JSON API + 上传/Range + 可选模块热挂载
│   ├── core/
│   │   ├── paths.py           # 相对 product 根路径解析、ffmpeg/skill 解释器探测、userdata、临时目录
│   │   ├── skill_bridge.py    # 调内置 skill：analyze/decompose/classify/indicators + 结构化结果 + 双口径
│   │   ├── data_store.py      # 54 案例/模型摘要/冻结指标/skill 元数据（数据包缺失自动降级内置样例）
│   │   ├── deepseek.py        # DeepSeek chat（OpenAI 兼容 + 工具调用循环）
│   │   ├── narrate.py         # 通俗叙述（DeepSeek 优先、模板兜底）
│   │   ├── tool_registry.py   # 内置工具（analyze_copy/decompose_video/classify_video/score_with_indicators/
│   │   │                      #   list_samples/explain_model/explain_metric）
│   │   ├── offline_agent.py   # 无 Key 离线规则助手
│   │   ├── projects.py        # 项目工作区（CRUD/多级上传/树/静态文件）
│   │   └── jobs.py            # 批量分析队列（状态机/重试/取消/持久化）
│   ├── skill/                 # ← 内置 daoliu-quant v2.0.0-frozen（vendor 副本）
│   └── web/                   # 前端单页应用（全部本地资源）
├── data/                      # 54 案例 / 模型摘要 / 冻结指标 / 案例素材
└── userdata/                  # 运行时项目工作区（交付包内为空，可 --clean-userdata 清理）
```

## 7. 验收与自检

```bash
python app/server.py --check          # 资源/数据/ffmpeg/AI/工作区能力自检
python work/product_build/smoke.py    # 后端全链路冒烟（**36/36 PASS**，自起服务 + 临时 userdata）
python work/product_build/build_vendor.py --check   # 内置 skill 完整性与无外部依赖校验
```

**文档组接口自测（2026-11-06）**：`work/product_docs/self_test_api.py` → **13/13 PASS**（health / model / samples 54 条双口径 / analyze 样例 43 → v1 87.04、dei_measured 44.68、dei_content 55.81 / indicators / chat 离线 / narrate 8 段 / decompose 12 镜头 6 段 / 错误输入 / 路径穿越）。结果与说明见 [`../09_可视化交互产品说明.md`](../09_可视化交互产品说明.md) §8.6。

## 8. 安全与边界

- 本地服务默认只监听 `127.0.0.1`；无用户系统/数据库/云部署（原型定位）。
- API Key 仅用户浏览器 localStorage + 请求头；服务端不落盘、不打日志。
- 上传/静态/帧接口均做路径穿越防护与文件名清洗；上传有大小限制。
- **12 条模型边界声明**（`/api/model.caveats`，`caveats_count=12`）与 `metric_scope` 内置在平台「模型与口径」页，明确：
  DEI 不是成交/ROI 预测；L1 有效样本 17、valid 35/54；K3-K6 类别权重为先验未校准等。
- 已知限制：仅支持美妆底妆品类（category pack 可扩展）；自动画面指标需 Pillow+numpy；
  视频拆解需 ffmpeg；在线 AI 需用户自备 DeepSeek Key。

## 9. FAQ

**Q：端口 8787 被占用？** 服务会自动 +1 并打印实际地址；也可 `--port 9000` 指定。
**Q：没有 ffmpeg/网络能用吗？** 能。除视频拆解外全部功能可用；在线 AI 无 Key 时自动离线模式。
**Q：数据会上传云端吗？** 不会。分析全部在本机完成；只有你配置 DeepSeek Key 后，对话/叙述文本才会发往 DeepSeek API。
**Q：为什么案例库 DEI 和视频分析页 DEI 不一样？** 两个口径：案例库 `dei_measured` 是实测口径（口径 A），分析页 `dei_content` 是内容代理口径（口径 B），详见 §3 与页面 tooltip。
**Q：如何清空项目/上传数据？** 页面删除项目，或 `python app/server.py --clean-userdata`。
