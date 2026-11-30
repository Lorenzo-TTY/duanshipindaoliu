# 抖音导流短视频量化模型 + Agent Skill 产品化 · 交付包说明（v2.0 模型 + 产品 v3.2）

> 项目：商家种草/导流短视频分析产品设计（选题 2）
> 数据：`I:\bid\dataanalysis\data` 54 条导流短视频样本（5 个采集批次 A–E）
> 交付日期：2026-11-06 ｜ 交付形态：报告 + 模型规格 + 可运行 Agent Skill v2.0.0-frozen + 演示视频（112.16s / 10.9MB）+ **本地全栈可视化产品 LIVEFLOW Quant Studio**
> 版本：**v2.0（Round2 模型）+ Round3 产品化 + Round4 客户版 + Round6 极简诊断 v3.0**——Round3 把模型/Skill 装进本地产品；Round4 客户版（量表→脚本）；**Round6 重构为 v3.0「上传视频→逐条诊断」**（5 项导航/不强制量表（量表为可选入口）/视频↔诊断 1:1/诊断默认 skill+版本记忆对比/帮我看看=skill+提示词对话/字号与极简视觉/播放修复）；Round7 产品升 v3.1（素材索引+深度诊断）；**Round8 产品升 v3.2「可用性修补 + 量化/建议质量 + DeepSeek + 视觉 v3.2」**（3 入口/`#/video` 拆解页/zip 素材包/删除、4 维估算+离线基础评估、结构化建议 ≥5 步有序、DeepSeek models/test、居中 1360–1440/17-15-14/热力 4 档；09 升 v3.2）；**旧结论与冻结数字一律不变**；`10_演示Demo` 为 **v2 演示，v3 待更新**（本轮不重录）

---

## 0. 产品化成果：LIVEFLOW Quant Studio v3.2（Round8 可用性修补 + 量化建议质量 + DeepSeek，先看这里）

**是什么**：把「54 条数据 + 冻结多因子模型 + daoliu-quant v2.0.0-frozen Skill」装进一个**本地全栈 Web 产品**。**v3.2（Round8）在 v3.1 深度诊断基础上升级可用性与质量**：
- **我的视频 3 入口**：导入视频 / 导入素材包(.zip) / 导入文件夹 初始即常驻；zip 安全解包，自动识别视频+文案+keyframes/features 并合并索引（仅素材包提示挂载到视频）。
- **独立拆解页**：行点击进 `#/video?video=`——播放器 + 索引摘要 + Tabs（时间轴/关键帧/文本/文件）+ [播放][诊断][删除]（删除确认、幂等、列表/总览同步）。
- **量化补全**：4 维得分不为 0（缺失实测用内容特征估算并标 `estimated`）；**离线基础评估**无 Key 也出分数+4 维+说明，永不空白；接 Key 升级深度。
- **结构化建议**：按时间顺序 ≥5 步（示例 10 步），每条含时间/原台词/问题/改写/画面怎么改/为什么/跳到这段；7 类空泛句扫描=0。
- **DeepSeek**：模型列表 + 测试连接（`deepseek-flash` 默认 / `deepseek-v4-pro`，兼容 chat/reasoner）；Key 仅浏览器 localStorage。
- **视觉 v3.2**：主内容居中 1360–1440、正文 17/次要 15/标注 14、热力 4 档+图例、柔和细节；5 导航/可选量表/客户黑箱不变。

| 入口 | 路径 | 说明 |
|---|---|---|
| 🚀 产品 | [product/](product/) ｜ [product/README.md](product/README.md) | 本地产品根目录（启动脚本/API/前端/内置 skill 与数据） |
| 📄 产品说明 | [09_可视化交互产品说明.md](09_可视化交互产品说明.md) | **v3.0 极简诊断**：5 导航/可选量表/诊断 1:1/版本记忆/对话耦合/视觉 v3/新 API/播放修复/验收 |
| 🖼️ 截图 | [product/docs/screenshots/v3_2/](product/docs/screenshots/v3_2/) | **v3.2 官方截图 9 张**（首页/我的视频 3 入口/拆解页·时间轴/关键帧/文本/按步骤修改/设置模型/移动端/热力；1920×1080） |
| 🧭 体验 | `http://127.0.0.1:8787` | 客户版默认；服务商模式 `?provider=1`；旧 `#/analyze` 自动重定向 `#/diagnose` |
| 🎬 Demo | [10_演示Demo/](10_演示Demo/) | **v2 版产品演示（110.02s）**；v3 交互已变化，**v3 演示待更新**（本轮不重录） |

**启动 / DeepSeek 配置**：`cd deliverables/product && python app/server.py --port 8787`（或 `start.bat`/`start.sh`）；DeepSeek 在顶栏齿轮「设置」填 Key/BaseURL/模型（仅浏览器 localStorage、不落盘）；无 Key 自动离线，诊断与对话仍可用。

**产品边界（不夸大）**：本地原型、非 SaaS、不预测成交/ROI；诊断是内容侧多因子测量与排序，不替代直播间实测；仅支持底妆品类；模型/Skill 冻结数字与 01–04 同源。

---

## 1. 一分钟读懂交付包

| # | 文件 | 是什么 | 给谁看 |
|---|---|---|---|
| 1 | [01_数据审计与洞察报告.md](01_数据审计与洞察报告.md) | 54 样本口径审计（最重要：xlsx 目标列混用 3 种指标）、EDA、目标重定义（L1=17）、产品启示；**v2 增补 §10 多因子效果定义 + §11 内容分类体系**（原结论不变） | 甲方评审 / 产品经理 / 数据团队 |
| 2 | [02_导流短视频量化模型_v2.md](02_导流短视频量化模型_v2.md) | **v2 模型客户版**：I1–I9 → 4 效果维度 → 三层权重 → DEI；指标层 AHP+熵权/CRITIC、维度层先验+EB、类别层 K1–K6×A/B/C；验证/敏感性/失效边界 | 算法 / 产品 / 评审 |
| 2b | [02_导流短视频量化模型_v1.md](02_导流短视频量化模型_v1.md) | v1 历史版：2 维内容评分卡（0.80 钩子 + 0.20 画面，1.0-frozen），保留为 `engine=v1` 兼容模式与份额基线 | 需要单一内容分时 |
| 3 | [03_Agent_Skill框架设计.md](03_Agent_Skill框架设计.md) | Skill v2.0.0 设计：视频拆解（decompose）、先分类（classify）、多因子 DEI（score v2）、三层权重配置、评测扩展、品类兼容框架 | 产品架构 / 研发 / 交付实施 |
| 4 | [04_演示与验收.md](04_演示与验收.md) | 端到端演示与验收：v1/v2 5 条真实样例、拆解/分类/DEI 输出、18/18 eval、48/48 单测、DEI 对拍（maxΔ≤0.0063）、权重敏感性、视频文件索引 | 评审 / 研发 / 运维 |
| 5 | [05_汇报PPT.pptx](05_汇报PPT.pptx) | **28 页汇报版**（16:9，含讲稿备注）：v1 审计 + v2 多因子/分类/拆解/演示视频页 + **Round8 v3.2 产品 4 页**（3 入口/拆解页/量化+建议/设置模型，官方截图） | 汇报 / 评审会 |
| 6 | [06_模型过程演示.mp4](06_模型过程演示.mp4) + [06_模型过程演示_分镜与脚本.md](06_模型过程演示_分镜与脚本.md) | 模型过程演示视频（**112.16s、1920×1080、30fps、10.9MB、含 AAC 音轨**）+ 分镜/旁白/实现说明/复现命令 | 汇报暖场 / 传播 |
| 7 | [skills/daoliu-quant/](skills/daoliu-quant/) | **可运行 Agent Skill v2.0.0-frozen**：SKILL.md 255 行 + 16 脚本 + 8 references + 15 config + 8 schema + 18 eval + 48 单测 + 5 条 v1 与 5 条 v2 输出 | 研发 / 后续实施 |
| 8 | [data/master_dataset.csv](data/master_dataset.csv) + [feature_dictionary.md](data/feature_dictionary.md) | 54 行建模底表（含目标置信分级、口径标记）+ 字段字典 | 数据 / 算法 |
| 9 | [figures/](figures/) | v1 图表（数据洞察 5 张 + 模型 7 张）；**v2 图表**：`figures/v2/f01–f09`（18 张：审计流程/指标结构/指标权重/维度权重/类别权重/DEI 排序/敏感性/文本评价/画面评价，深/浅色）+ `figures/model_v2_*.png`、`class_weight_matrix.png` | 所有人 |
| 10 | `build_ppt.py` / `build_figs_v2.py` | PPT 与 v2 图表可复现构建脚本 | 研发 |
| 11 | `07_多因子模型交互看板.html` | 交互看板（**已交付** 282KB，浏览器直接打开；含指标/维度/类别筛选与 DEI 排序） | 演示 / 评审 |
| 12 | [08_工具链与插件扩充说明.md](08_工具链与插件扩充说明.md) | Round2 工具链/插件/skill 扩充说明（实际安装与验证清单、离线复现、风险与回滚） | 研发 / 平台 |
| 13 | [product/](product/) ｜ [product/README.md](product/README.md) | **LIVEFLOW Quant Studio v3.2（本地全栈）**：3 入口/zip 素材包/拆解页/删除、4 维估算+离线基础评估、结构化建议、DeepSeek 模型测试、视觉 v3.2；一键启动；5 导航（首页/量表填写/我的视频/视频诊断/帮我看看）、不强制量表（量表为可选入口）、视频↔诊断 1:1、版本记忆对比、对话耦合、可播放视频、浅色视觉 v3；服务商模式 `?provider=1`；内置 skill 与模型、DeepSeek/离线 | 评审演示 / 产品 / 研发 |
| 14 | [09_可视化交互产品说明.md](09_可视化交互产品说明.md) | 产品说明 **v3.2（可用性修补+量化建议质量+DeepSeek+视觉）**：5 项导航/不强制量表（量表为可选入口）/视频↔诊断 1:1/诊断默认 skill+版本记忆对比/帮我看看=skill+提示词/视觉 v3 字号/新 API（videos/diagnosis/compare/chat/media）/播放修复/v3 截图 10–12 张/演示脚本/限制与路线/宣传文案 | 评审 / 产品 / 研发 |
| 15 | [10_演示Demo/](10_演示Demo/) | **产品演示 Demo 视频（v2 版，Round5；v3 待更新）**：`LIVEFLOW_产品演示.mp4`（110.02s / 1920×1080 / 30fps / 33.79MB / AAC），从首页→量表（v2 旧流程）→可照拍脚本→我的视频（随机原素材 **47/49/50** 真实导入/分析）→视频诊断 L1/L4→AI 助手→服务商模式；含分镜与旁白、素材清单、README_校验（QA 终验：可交付，32 PASS/0 FAIL） | 汇报暖场 / 销售演示 / 传播 |

**建议阅读顺序**：01 第 0/3 节（口径为什么被重定义）→ 02 v2 第 0/2–5 节（多因子模型与验证）→ 04（怎么用 + 边界）→ 03（产品化）→ skill 包内 `SKILL.md` → **产品 v3：[09 产品说明](09_可视化交互产品说明.md) + [product/README.md](product/README.md)** → Demo（v2 演示，v3 待更新）：[10_演示Demo/](10_演示Demo/README.md)。

---

## 2. 三句话讲清项目结论（v2）

1. **最重要的产出是把"尺子"校准了**：54 条样本 xlsx 的「所关联直播短视频穿透率」一列在不同批次混用了三种指标——平台穿透率（直播间承接效率）、付费/feed 流量来源占比、短视频引流占比（视频XX%）。逐张截图核对后，只有 **17 条（L1）** 是我们要的"短视频引流占比"，其余 20 条失效；若不审计直接建模，等于把三个不同因变量混在一起训练（详见 01 报告 §3）。
2. **v1 能解释的很有限，但结论是硬的**：在 L1 n=17 上，**唯一跨口径稳健的内容信号是"钩子力"**（前 3 秒的利益/痛点/悬念强度），加上画面说服力构成 0.80/0.20 的两维评分卡；其余 5 个理论维度在本样本中方向反常或无效，只作诊断分。L1 ρ=0.536（p=0.030，CI 很宽）、E 批 ρ=0.663；**中/低档不可分（56.2%）、跨批次外推失败（D4 ρ=0、B15 高估）、付费投放混杂未解**——三条边界都随输出显式披露。
3. **v2 把"导流效果"从单一分数扩展为多因子测量**：I1–I9 九指标 → 4 个效果维度（份额/效率/规模承接/流量能力）→ 三层权重（指标层 AHP+熵权/CRITIC、维度层先验+经验贝叶斯、类别层 K1–K6×A/B/C）→ **DEI 0–100**；E 批人工三档 pairwise **85.4%**，但**去掉份额维度后仅 37.5%**——DEI 与金标的一致性主要来自份额成分，**多因子 DEI 的价值在把效率/规模/承接/流量能力显性化与诊断，不在提高份额预测**。DEI 权重已冻结为 `2.0.0-frozen`，待 `model_spec_v2` 冻结（v2.1）。

---

## 3. 模型卡片（v2 摘要）

| 项 | 内容 |
|---|---|
| 模型名称 | daoliu-quant 多因子导流效果测量模型 v2（`2.0.0-frozen`，Lead 冻结 + advanced 交叉校验） |
| 测量目标 | 多因子导流效果（DEI）；**不是**成交/ROI 预测，也不是份额（I1）的点预测 |
| 指标池 | I1 份额 / I2 穿透率 / I3 进房效率 / I4 规模 / I5 承接质量 / I6 成交效率 / I7 曝光 / I8 成交增量 / I9 自然份额 |
| 效果维度 | D-A 份额（权重 0.4025）/ D-B 效率（0.2670）/ D-C 规模承接（0.2209）/ D-D 流量能力（0.1096） |
| 三层权重（冻结） | 指标层 I1 .832/I9 .168、I2 .314/I3 .686、I4 .451/I5 .242/I6 .242/I8 .065、I7 1.0（I2 总 .0838≤.10）；维度层 .4025/.2670/.2209/.1096；类别层 K1/K2 数据校验、K3–K6 prior_only（偏移≤±0.15） |
| DEI 公式 | `DEI = 100 × Σ W_d·Z_d / Σ W_d`（仅在可用维度归一化；coverage≥0.75 且份额维度可用为有效；valid n=35/54） |
| 分档（冻结推荐） | S≥67.04 / A≥54.90 / B≥46.02 / C≥38.52 / D<38.52（参考样本百分位，n=35；金标校准阈值 50.7/49.4/44.9/40.6 仅验证用） |
| 验证 | E 批三档 pairwise **85.4%**（高>低/中>低 100%、高>中 56.25%）、相邻 **100%**（官方 5→3 映射；严格映射 91.7%）；DEI 对拍 maxΔ=0.0063 / Spearman=1.0 / 分档 100%；±20% OAT τ=0.892–0.950（16 情景 0.751–1.0，中位 0.916） |
| 内容结构模型 | 仅"钩子力+画面说服力"可弱预测份额（OOF ρ=0.494，p=0.052）与效率（0.307）；规模/承接/流量能力不可预测 |
| 类别差异化 | 类内 vs 全局 τ≈0.917–0.926；`e_tier`（FROZEN）Δ=0.0（CI[0,0]）、`e_tier_primary`（SENSITIVITY，非冻结）Δ=+2.08pp（CI[0,+0.122]），均不显著；K3–K6 prior_only_uncalibrated |
| 不适用 | 非底妆（无 pack）；把 DEI 当份额预测；跨批不校准直接套用；I2 单独作导流结论；I6 RPM 作内容 KPI；类内权重做个体级强结论 |
| 已知混杂 | 付费投放（钩子力×自然份额 ρ=−0.63）、场次规模、账号体量、选择偏差（视频为最大来源的场次才可见）；内容→DEI PLS Q²≤0（不可稳定预测） |

---

## 4. 快速开始（Skill）

```bash
cd deliverables/skills/daoliu-quant

# v1（默认，兼容模式；2 维评分卡）
python scripts/pipeline.py --input assets/examples/example_input_43.json --outdir /tmp/run_43

# v2（拆解→分类→多因子 DEI）
python scripts/pipeline.py --engine v2 --input assets/examples/example_input_43.json --outdir /tmp/run_43_v2

# 视频拆解（真实 mp4）
python scripts/decompose_video.py --video ../../data/43/视频.mp4 --transcript ../../data/43/时间轴文案.txt --outdir /tmp/dl43 --video-id 43

# 测试与评测
python -m unittest discover -s tests -t .     # 48/48 OK
python evals/run_eval.py --mode pipeline      # 18/18 PASS

# v1 模型↔skill 对拍（开发环境）
python scripts/check_consistency.py --model-spec ../work/model/modeler/model_spec.json \
  --per-video ../work/model/modeler/per_video_scores.csv \
  --feature-matrix ../work/model/modeler/feature_matrix.csv \
  --text-csv ../work/coding/text/text_features.csv \
  --visual-csv ../work/coding/visual/visual_features_a.csv ../work/coding/visual/visual_features_b.csv
```

> 工作目录 = skill 根目录（含 SKILL.md 的目录）。样例输出见 `examples/outputs/`（v1）与 `examples/outputs_v2/`（v2）。

---

## 5. 本轮（Round2 / v2.0）变更清单

| 变更 | 说明 |
|---|---|
| 新增 02 v2 | 多因子测量模型（I1–I9→4 维→三层权重→DEI）+ 分类差异化权重 + 验证/敏感性/失效边界；v1 保留为历史版与兼容模式 |
| 03 升级 v2.0.0-frozen | Skill v2.0.0-frozen：拆解/分类/多因子 DEI、三层冻结权重、评测扩展（18 eval/48 单测）、品类兼容保留 |
| 04 升级 v2 | 新增 v2 端到端示例（类别/DEI/类内建议）、拆解验证、权重敏感性、视频文件索引 |
| 05 PPT 升级 v2 | 20→24 页：新增"多因子加权模型""内容分类差异化权重""视频拆解能力""演示视频"页；更新 v2 数字；保留讲稿 |
| 01 增补 v2 | 新增 §10 多因子效果定义、§11 内容分类体系、附录 D 变更说明；**原审计结论不删不推翻** |
| Skill v2.0.0-frozen | decompose_video / classify_video / score --engine v2 / advice_v2 / report_v2；18 eval、48 单测、5 条 v2 输出；已接入 `model_spec_v2` 冻结权重 |
| 图表 v2 | `figures/v2/f01–f09`（18 张，viz-engineer，深/浅色，含 `video_cover.png`）+ `figures/model_v2_*.png`、`class_weight_matrix.png`（报告用） |
| 演示视频 | `06_模型过程演示.mp4`（已交付：112.16s、1080p、30fps、10.9MB）+ 分镜脚本；封面 `figures/v2/video_cover.png` |
| **Round8 可用性修补+量化建议质量+DeepSeek（v3.2，新增）** | **LIVEFLOW Quant Studio v3.2**：我的视频 3 入口（视频/zip 素材包/文件夹）、独立 `#/video` 拆解页（时间轴/关键帧/文本/文件/删除确认）、zip 安全解包合并、4 维估算（estimated 不显示 0）、离线基础评估（永不空白）、结构化建议（≥5 步有序/禁空泛句）、DeepSeek models/test（deepseek-flash 默认/deepseek-v4-pro）、视觉 v3.2（居中 1360–1440/17-15-14/热力 4 档）；QA 终版 59 项 58 PASS/0 FAIL/SKIP 0/INFO 1 + E2E 19/19；真实 Key 由 Lead 实测通过并计入 PASS（models/test/diagnosis/chat） |
| **Round7 素材索引+深度诊断（v3.1）** | **LIVEFLOW Quant Studio v3.1**：上传视频/文件夹即自动拆解（画面关键帧+口播/ASR）→ 统一 `material_index.v1`；诊断总览（跨项目分数/状态/筛选排序）；详情量化图表（雷达/维度条/指标表/时间轴热力）+ 术语 hover + 关键帧跳转；逐段针对性建议（时间范围+本片原文/画面事实+改前→改后+画面改法，LLM/离线）；新 API（index/overview/advice/frames）；截图 9 张 |\n| **Round6 极简诊断（v3.0）** | **LIVEFLOW Quant Studio v3.0**：5 项导航（首页/量表填写/我的视频/视频诊断/帮我看看）、**不强制量表（量表为可选入口）**、**视频↔诊断 1:1**（`#/diagnose?video=`）、**诊断默认 skill 结果 + 版本记忆/历史对比**、**帮我看看=skill+提示词对话**、字号与极简视觉 v3（正文 16/次要 14/标注 ≥13px、首页 ≤3 块）、新 API（videos/diagnosis/compare/chat/media）、视频播放修复（Range 206/seek/错误重试）、客户黑箱与服务商模式保留；验收以 Round6 QA 报告为准 |
| **Round4 客户版（v2.0，新增）** | **LIVEFLOW Quant Studio v2 客户版**：客户/服务商双模式（内部页黑箱隐藏，`?provider=1` 才显示）、**美妆浅色视觉系统**、**8 模块自适应量表**（26 题/≤14 屏/≤6 追问/2–3 分钟；v2 旧流程，v3 已改为可选入口）、**可照拍脚本**（30s/60s/5 类变体/合规/116 模板）、**§7.7 量表评估×内置模型（brief-bridge）**、新 API（survey/brief/products/script/evaluate）、13 张浅色截图；验收：量表 96/96、脚本 JS 16/16 + Python 73/73、内容 76/76、AI 79/79、数据 64 checks |
| **Round3 产品化（新增）** | **LIVEFLOW Quant Studio 本地全栈产品**：`product/`（start.bat/start.sh + stdlib HTTP 服务 + **7 页面 SPA（6 页面 + 项目工作区）** + 内置 daoliu-quant v2.0.0-frozen + 54 条数据 + **20+ API 路由（含 projects/jobs/files/narrate 与 projects 批量分析）**）+ DeepSeek 适配（工具调用/离线降级/Key 不落盘）+ [09 产品说明](09_可视化交互产品说明.md)；模型/Skill 数字与 Round2 冻结口径一致 |

---

## 6. 诚实边界（随交付披露，不隐藏）

1. **样本量小**：n=54（L1=17，9 素材簇），所有 ρ 的 CI 很宽；不做点预测、不承诺 ROI/成交。
2. **中/低档不可分**（v1）：E 批"中 vs 低"pairwise 56.2%；v2 DEI 的分档结构不同（低 vs 非低可分、高 vs 中不可分）。
3. **跨批需校准**：v1 留批 D ρ=0、B15 高估；v2 内容模型 leave-batch E ρ=0.69、D ρ=0、C ρ=−0.80 → 跨批直接套用不成立。
4. **DEI 已冻结但样例含代理**：`model_spec_v2=2.0.0-frozen`、skill `VERSION=2.0.0-frozen`；样例报告 `calibration_status=provisional`（含内容代理/先验类），必须披露，不得宣称"能预测成交/ROI"。
5. **DEI ≠ 份额预测**：E 三档 85.4% 含份额成分；去份额后 37.5%——DEI 的价值在多因子显性化，不是替代金标。
6. **类别差异化未获数据显著支持**：类内 vs 全局 τ≈0.917–0.926；`e_tier`（FROZEN 口径）Δ=0.0（CI[0,0]）；`e_tier_primary`（SENSITIVITY 口径，仅 primary 标签）Δ=+2.08pp（CI[0,+0.122]）——**非冻结数字，勿混用**；K3/K5/K6 样本过小、K5 全在 E 批、K6 无 I1 覆盖 → 仅先验。
7. **付费混杂未解**：钩子力×自然份额 ρ=−0.63；控制付费后 v1 钩子力偏ρ=0.41（ns）→ 不声称因果。
8. **单品类/单平台/时点**：底妆为主（94%）、抖音、2025 双11 前后；跨品类/跨季节未验证。

---

## 7. 维护与复现

- 模型复算：`cd work/model/round2 && python backtest_v2.py && python figures_v2.py && python report_v2.py`（seed 20261106）。
- Skill 回归：`cd deliverables/skills/daoliu-quant && python -m unittest discover -s tests -t . && python evals/run_eval.py --mode pipeline`。
- **产品运行**：`cd deliverables/product && python app/server.py --port 8787`（或 `start.bat`/`start.sh`）；健康检查 `curl http://127.0.0.1:8787/api/health`；产品目录独立运行，不依赖 `deliverables/skills` 外部路径。
- **产品自测/回归**：`cd work/product_build && python smoke.py`（后端冒烟）；API 对抗测试见 `work/product_qa2/api_tests.py`；产品验收见 `work/product_qa/qa_report.md`。
- **产品文档/PPT 更新**：`python deliverables/build_ppt.py`（重建 05 PPT，含产品页）。
- PPT 复现：`python deliverables/build_ppt.py`（≤28 页）；v2 图表：`python deliverables/build_figs_v2.py`。
- 版本号：**产品 v1.1.0**（服务端 `/api/health.version=1.1.0`；Round3 含项目工作区/L1–L6 增补）；Skill `VERSION=2.0.0-frozen`；模型 `model_version=2.0.0-frozen`；v1 兼容 `1.0-frozen`。
- 知识库：`work/research/`（指标口径/分类验证/多因子框架）、`work/model/round2/`（模型层）、`deliverables/skills/daoliu-quant/references/`（Skill 内方法论文档）、`work/product_design/product_architecture.md`（产品架构基准）。
