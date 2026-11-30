# LIVEFLOW Quant Studio · 品牌与视觉规范 v1.1

> 产品：**LIVEFLOW Quant Studio（导流短视频量化工作台）** · Round 3 可视化交互产品
> 视觉母版：`deliverables/06_模型过程演示.mp4` 片头/片尾 + `deliverables/figures/v2/*_dark.png` + `deliverables/07_多因子模型交互看板.html`
> 资产源文件：`work/product_brand/**`；一键复现：`python work/product_brand/gen/build.py`
> 适用对象：product-frontend / product-motion / product-docs / product-qa / 后续任何产品页面与物料
> v1.1（2026-11-06）：并入 `ui-animation` 动效基线（product-motion 已按 `--lf-*` 落地）、`frontend-design` 反模板化原则、`accessibility-review` WCAG 2.1 AA 检查项（product-skills-scout task-9 输入）。

---

## 0. 一页速查（TL;DR）

| 项目 | 规范 |
|---|---|
| 主底色 | `#0B1220`（页面）/ `#101A2E`（抬升）/ `#080D18`（最深） |
| 卡片 | `#121E32`，圆角 **16px**，描边 `#22314F` 1px |
| 品牌青 | `#35E0D0`（数据、在线、DEI、CTA 主色） |
| 强调橙 | `#FF7A45`（重点 KPI、警告、对比、**面积 ≤10%**） |
| 主文字 | `#F2F6FF`；次文字 `#8AA0B8`；辅助 `#5C7088` |
| 字体 | `"Microsoft YaHei", "PingFang SC", "Noto Sans SC", system-ui, sans-serif`（**只用系统字体**） |
| 数字 | 启用 `font-variant-numeric: tabular-nums`，KPI 用 `--lf-fw-bold` |
| 间距 | 4px 基准：4/8/12/16/20/24/32/40/48 |
| 圆角 | 小控件 8px、卡片 16px、弹窗 20px、胶囊 999px |
| 动效 | 按压 120 / tooltip 150 / 位移 240 / 入场 260 / 弹窗 280ms；enter `(.22,1,.36,1)`、move `(.25,1,.5,1)`、stagger 45ms；只动 transform/opacity；reduce 保颜色反馈（§7） |
| 图标 | 24×24、描边 1.7、`currentColor`、56 个（`assets/brand/icons.js`） |
| 设计 token | `assets/design-tokens.css`（全部 `--lf-*` 前缀） |
| 资产总量 | **2.01 MB / 30 files**（< 5 MB 硬约束），无 CDN、无外链、无外嵌位图 |

---

## 1. 品牌核心

### 1.1 定位与口号

- **一句话定位**：把「抖音导流短视频」的导流效果变成可量化、可解释、可优化的工程流程。
- **主口号（全产品统一）**：**从流量到导流**。
- **价值三连（片尾/海报/PPT 统一）**：**可量化 · 可解释 · 可优化**（青 / 橙 / 青）。
- **产品名**：`LIVEFLOW Quant Studio`；**中文副标**：`导流短视频量化工作台`。
- **版本口径**：模型与内置 Skill 统一标注 `v2.0.0-frozen`，不得出现 `v2.0-rc`、`provisional` 等旧标记。

> 与 Round 2 视频的关系：视频片头/片尾使用母品牌 `LIVEFLOW BEAUTY`；Round 3 产品品牌为
> `LIVEFLOW Quant Studio`，沿用母品牌六边形 + L 图形与深蓝科技风。产品物料**不得**再写 `LIVEFLOW BEAUTY`
> 作为产品名（仅可在"数据/方法来源"叙述中提及）。

### 1.2 品牌关键词

**量化 · 可解释 · 证据 · 冷静 · 精确 · 轻科技 · 不夸张**

### 1.3 语气（Tone of voice）

- 用数字说话：先给结论数字，再给口径与边界（例："E 批 pairwise 85.4%（n=12，金标三档）"）。
- 明确边界：始终保留模型的限制声明（中低档不可分、跨批需校准、内容无法稳定预测 DEI 等）。
- 不承诺成交、不承诺涨粉、不使用"爆款/必爆/稳赚"类词。
- 中文为主、英文仅用于品牌名 / 指标名 / 版本号；数字与中文之间加一个空格（"54 条""85.4%"）。

### 1.4 核心数字（禁止改动，全产品唯一事实源）

| 指标 | 数值 | 说明 |
|---|---|---|
| 样本 | **54** 条 / 5 批次 / 51 张截图 | 抖音导流短视频 |
| L1 高置信 | **17** | 主目标训练集（E12 + D31/32/33/34 + B15） |
| DEI 有效 | **35/54**（64.8%） | 覆盖 ≥0.75 才有效 |
| v2 验证 | **E 批 pairwise 85.4%**、允许相邻错位 100%、权重 ±20% 排序 τ 0.94–0.99 | v2.0.0-frozen |
| DEI 分档阈值 | **S≥67.04 / A≥54.90 / B≥46.02 / C≥38.52 / D<38.52** | 仪表、徽标、阈值线统一 |
| 4 个效果维度 | D-A 导流份额 .4025 / D-B 引流效率 .2670 / D-C 规模与承接 .2209 / D-D 流量能力 .1096 | 权重含 95%CI |
| 内置 Skill | v2.0.0-frozen · 48 单测 · 18 eval · 8 schema | 模型/Skill 内置，离线可用 |

示例 43 的口径（截图/文档引用基准）：`v1 = 87.04 / S`、`K1 × B1`、`DEI = 55.81 / A`。

---

## 2. Logo 系统

### 2.1 构成与含义

```
六边形量化框（青渐变） → "量化的边界：一个可计算的样本空间"
白色 L              → LIVEFLOW 首字母 / 流量入口
橙色上行箭头         → "从流量到导流" 的增长与转化信号
（favicon 版保留橙色信号点，小尺寸下箭头简化为一个点）
```

六边形角度为尖顶六边形（pointy-top），线宽 2.6（64 viewBox），圆端圆角；与视频片尾的小六边形 logo 同源，
但产品版增加了"L + 上行箭头"的组合以表达产品语义。**不得**重绘图形、改变比例或替换为圆形/方形底。

### 2.2 文件清单

| 文件 | 尺寸 | 使用场景 |
|---|---|---|
| `logo-mark.svg` | 64×64 | 深色底纯标志（≥16px） |
| `logo-mark-light.svg` | 64×64 | 浅色底纯标志 |
| `logo-lockup-dark.svg` | 243×92 | **主锁定组合**：标志 + LIVEFLOW + QUANT STUDIO + 中文副标（深底） |
| `logo-lockup-light.svg` | 243×92 | 同上（浅底，文档/PPT 白底页） |
| `logo-nav-dark.svg` | 151×44 | 顶栏精简版（56px 顶栏内，建议高 36px） |
| `logo-wordmark-dark.svg` / `-light.svg` | 159×64 | 纯字标（无标志），用于窄空间/水印 |
| `logo-stacked-dark.svg` | 360×210 | 竖排组合：启动页/海报/封面 |
| `favicon.svg` | 64×64 | 浏览器图标（SVG） |
| `favicon-16/32/180.png` | 16/32/180 | favicon + apple-touch-icon（已按小尺寸加粗描边优化） |

### 2.3 最小尺寸与安全空间

| 版本 | 最小尺寸 | 安全空间 |
|---|---|---|
| 纯标志 | 16×16px（数字界面）/ 12mm（印刷） | 四周 ≥ 标志高度的 **25%** |
| 顶栏组合 | 高度 ≥ 28px | 左右 ≥ 标志宽度 0.5× |
| 主锁定组合 | 高度 ≥ 48px | 四周 ≥ 标志高度的 30% |
| 竖排组合 | 高度 ≥ 120px | 四周 ≥ 标志宽度的 20% |

- 任何背景（图片、视频帧、图表）上放 Logo 时，必须保证标志区域明度差足够，必要时加 16px 羽化的
  深色遮罩（`rgba(5,8,15,.55)`）或放在纯色容器内。
- 不得裁切六边形、不得让虚线/网格穿过标志。

### 2.4 正确 / 错误用法

| ✅ Do | ❌ Don't |
|---|---|
| 深底用 `-dark`，浅底用 `-light` | 深色版放在白底/浅灰底（L 会消失） |
| 等比缩放（`width:auto` 或指定 height） | 拉伸/压扁/旋转/倾斜 |
| 保持原始青-橙配色 | 改成单色、换紫/绿、加外发光/描边/投影 |
| 使用提供的 SVG 文件 | 用文字重新排一个"LIVEFLOW"（字距/字重会不一致） |
| 在复杂背景上加遮罩或纯色容器 | 直接把 logo 压在截图/热力图上 |
| 用 favicon-16.png 做 16px 图标 | 把 180px 图缩到 16px（会糊） |

---

## 3. 色彩

### 3.1 背景阶梯（深色科技风）

| Token | 色值 | 用途 |
|---|---|---|
| `--lf-bg-0` | `#070C16` | 最深：页面外框、视频底、遮罩底层 |
| `--lf-bg-1` | `#0B1220` | **页面主底色**（品牌底，视频片头底色） |
| `--lf-bg-2` | `#101A2E` | 顶栏/侧栏/面板底（视频渐变底） |
| `--lf-bg-3` | `#14223A` | hover、次级面板 |
| `--lf-bg-card` | `#121E32` | 卡片 |
| `--lf-bg-inset` | `#0C1524` | 输入框、图表内衬、代码块 |
| `--lf-bg-overlay` | `rgba(6,10,18,.72)` | 抽屉/弹窗遮罩 |
| `--lf-bg-topbar` | `rgba(11,18,32,.86)` | 毛玻璃顶栏（`backdrop-filter: blur(12px)`） |

页面背景推荐：`--lf-gradient-page`（青/橙双径向光晕 + 160° 深蓝渐变），**不要**用纯黑 `#000`。

### 3.2 品牌色

| Token | 色值 | 语义 | 用量 |
|---|---|---|---|
| `--lf-cyan` | `#35E0D0` | 数据/主操作/在线/DEI 正向 | 主力，8–12% 面积 |
| `--lf-cyan-bright` | `#5BF2E4` | 高亮/细线/发光 | 小面积 |
| `--lf-cyan-dark` | `#1C807C` | 深底上的次强调/渐变末端 | 小面积 |
| `--lf-orange` | `#FF7A45` | 重点数字/警告/对比/CTA 点缀 | **≤5–10% 面积** |
| `--lf-orange-bright` | `#FF9B72` | 橙色 hover/梯度末端 | 点缀 |
| `--lf-blue` | `#5B8CFF` | 图表系列 2 / 分类 B | 图表 |
| `--lf-violet` | `#B388FF` | 图表系列 3 / 分类 C | 图表 |
| `--lf-yellow` | `#FFC94D` | S 档/提示 | 小面积 |
| `--lf-green` | `#3DDC97` | 成功/在线/measured | 小面积 |
| `--lf-red` | `#FF5A5A` | 错误/失败/直播录制点 | 小面积 |

> 比例建议：**深底 70% + 中性文字/描边 20% + 青 8% + 橙 ≤5%**。橙色是"强调"不是"底色"，
> 不要用橙做大面积背景或正文颜色。

### 3.3 DEI 分档色（与冻结阈值绑定）

| 档位 | 阈值 | 实色 | 浅底 |
|---|---|---|---|
| S | ≥ 67.04 | `--lf-tier-s` `#FFC94D` | `--lf-tier-s-soft` |
| A | ≥ 54.90 | `--lf-tier-a` `#35E0D0` | `--lf-tier-a-soft` |
| B | ≥ 46.02 | `--lf-tier-b` `#5B8CFF` | `--lf-tier-b-soft` |
| C | ≥ 38.52 | `--lf-tier-c` `#FF9B72` | `--lf-tier-c-soft` |
| D | < 38.52 | `--lf-tier-d` `#8AA0B8` | `--lf-tier-d-soft` |

规则：**颜色 + 字母必须同时出现**（S/A/B/C/D），不得仅靠颜色区分档位（无障碍要求）。

### 3.4 文字与对比度（WCAG 2.1 实测）

| 前景 | 背景 | 对比度 | 结论 |
|---|---|---|---|
| `#F2F6FF` 主文字 | `#0B1220` | **17.30** | AAA |
| `#F2F6FF` | `#121E32` 卡片 | **15.43** | AAA |
| `#8AA0B8` 次文字 | `#0B1220` | **6.96** | AA/AAA（小字可用） |
| `#8AA0B8` | `#121E32` | **6.20** | AA |
| `#5C7088` 辅助 | `#0B1220` | **3.68** | 仅限 ≥18px 或纯装饰 |
| `#35E0D0` | `#0B1220` | **11.34** | AAA |
| `#FF7A45` | `#0B1220` | **7.24** | AAA |
| `#FFC94D` | `#0B1220` | **12.23** | AAA |
| `#5B8CFF` | `#0B1220` | **5.92** | AA |
| `#3DDC97` | `#0B1220` | **10.59** | AAA |
| `#06121A`（青底文字） | `#35E0D0` | **11.47** | AAA（主按钮配色） |
| `#1A0A04`（橙底文字） | `#FF7A45` | **7.46** | AAA |

结论：主文字/次文字/品牌色均可用；`--lf-text-3` 禁止用于 12–14px 正文，只用于辅助说明 ≥18px 或描边/装饰。

### 3.5 图表色板与热力图

- 系列色顺序：`--lf-chart-1..8` = `#35E0D0 / #5B8CFF / #B388FF / #FFC94D / #FF7A45 / #3DDC97 / #FF6FA5 / #8AA0B8`。
- 网格 `--lf-chart-grid`、坐标轴 `--lf-chart-axis`、标签 `--lf-chart-label`；
  DEI 阈值线用橙色虚线 `--lf-chart-threshold`（1.5px，`stroke-dasharray: 6 6`）。
- 热力图色阶 `--lf-heat-0..5`：`#101A2E → #123A46 → #155F63 → #1C807C → #2BB4A9 → #35E0D0`，
  **深色底上不要用白→青的连续插值**（会发灰），必须走这套色阶；单元格圆角 4px，格间距 2px。

---

## 4. 字体与排印

### 4.1 字体栈（禁止 CDN / webfont）

```css
--lf-font-sans: "Microsoft YaHei", "PingFang SC", "Noto Sans SC",
  "Source Han Sans SC", "Hiragino Sans GB", system-ui, -apple-system,
  "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
--lf-font-mono: "Cascadia Mono", Consolas, "SF Mono", Menlo, "DejaVu Sans Mono", monospace;
```

- 中文正文/标题：Microsoft YaHei（Windows 系统自带，与视频/PPT 完全一致）。
- 英文小标签/版本号/数字代码：等宽字体（视频里的 `MODEL v2.0 · MEASURED WEIGHTS` 风格）。
- 不允许 `@font-face` 加载外部字体；不允许 `font-family: 思源黑体` 之类未安装字体作为首选（可作 fallback）。

### 4.2 字号阶梯

| Token | 字号 | 行高 | 用途 |
|---|---|---|---|
| `--lf-fs-2xs` | 11px | 1.3 | 图表刻度、时间戳、极小辅助（**不用于正文**） |
| `--lf-fs-xs` | 12px | 1.5 | 辅助说明、表格次要列、标签 |
| `--lf-fs-sm` | 13px | 1.55 | 表格正文、卡片说明 |
| `--lf-fs-base` | 14px | 1.55 | **正文基准**、表单、按钮 |
| `--lf-fs-md` | 16px | 1.5 | 小标题、卡片标题 |
| `--lf-fs-lg` | 18px | 1.4 | 区块标题 |
| `--lf-fs-xl` | 20px | 1.35 | 页面内 H2 |
| `--lf-fs-2xl` | 24px | 1.3 | 页面标题（tab 内容区） |
| `--lf-fs-3xl` | 28px | 1.25 | 大区块标题 |
| `--lf-fs-4xl` | 32px | 1.2 | 强调数字 |
| `--lf-fs-5xl` | 40px | 1.15 | KPI 数值 |
| `--lf-fs-6xl` | 48px | 1.1 | 主 KPI / DEI 大数 |
| `--lf-fs-7xl` | 56px | 1.05 | 仪表中心数字 |
| `--lf-fs-8xl` | 64px | 1.0 | 首页/海报大标题 |

### 4.3 字重与字距

- 字重：400 正文 / 500 强调文字 / 600 小标题 / 700 标题与数字。
- 英文全大写小标签（kicker）：**字母间距 0.16–0.24em**，字号 11–12px，颜色用青或次文字，
  例：`MODEL v2.0 · MEASURED WEIGHTS`、`FROM TRAFFIC TO CONVERSION`。
- 中文标题：`letter-spacing: 0.02–0.04em`；**中文正文不要加字距**（>0.06em 会松散）。
- 数字统一 `font-variant-numeric: tabular-nums`（表格、KPI 对齐）；大数字可加 `font-feature-settings: "tnum" 1`。

### 4.4 中英混排

- 中文与数字/英文之间留 1 个空格：`54 条样本`、`DEI 有效 35/54`、`v2.0.0-frozen 模型`。
- 英文/数字用半角；中文标点用全角（，。：；）。
- 括号：中文语境用中文括号（"（n=12）"），纯英文/公式用半角。
- 版本号、指标名（DEI、I1–I9、D-A~D-D、K1–K6）保持大写/固定写法，不翻译。

---

## 5. 间距与布局

### 5.1 间距（4px 基准，只用 token）

`4 / 8 / 12 / 16 / 20 / 24 / 28 / 32 / 40 / 48 / 56 / 64 / 80 / 96`

| 场景 | 间距 |
|---|---|
| 图标与文字 | 8px |
| 卡片内边距 | 20px（大卡 24px） |
| 卡片之间 | 20–24px |
| 页面左右留白 | 32px（≤1100px 时 20px） |
| 区块之间 | 32–48px |
| 表格单元格 | 横向 12–16px，行高 44px |
| 按钮内边距 | 横向 16px，高度 32/36/40 |

### 5.2 布局骨架

- 顶部品牌栏：高 **56px**，左 Logo，中/左 6 页签，右状态（DeepSeek 在线/离线）+ 设置。
- 侧边导航：宽 **220px**（折叠 64px，仅图标）。
- 内容最大宽 `--lf-content-max: 1440px`，居中；页面内边距 32px。
- 图表高度：小 160 / 中 240 / 大 320；KPI 卡高度 96–120。
- 断点：
  - `≥1440px`：双栏（左输入/右结果、左图表/右表格）；
  - `1280–1439px`：双栏压缩，图表最小 200px；
  - `1100–1279px`：单栏，侧栏折叠为图标；
  - `≤1100px`：单栏，顶部导航横向滚动；
  - `≤720px`：单列卡片、字号降一档（页面标题 24→20）。
- 不允许横向滚动条（除表格内部横向滚动）；长文本 `overflow-wrap: anywhere`。

### 5.3 视觉层级与反模板化（frontend-design）

深色科技风最容易滑向"SaaS 同款圆角卡片墙 + 渐变堆叠"。以下为硬性约束：

- **每页只有一个英雄元素**：工作台 = DEI 分布图或主 KPI 数值；视频分析 = DEI 仪表；
  案例库 = 54 行数据表；模型与口径 = 指标→维度→DEI 结构图；AI 助手 = 对话窗；技能与评测 = 评测数字。
  其余信息降级为列表/表格/侧栏，不与英雄元素争夺同一视觉重量。
- **卡片墙禁令**：同一屏卡片形态 ≤ 2 种（KPI 卡 / 内容卡），圆角只用 16px 一档；
  允许 1 张主卡跨列或更高（非等分栅格），其余用分隔线 / 留白 / 分栏，不再套第二层卡片。
- **渐变 / 辉光预算**：一屏 ≤ 1 个渐变背景 + ≤ 2 处辉光（青/橙各一）；强调橙面积 ≤ 10%。
- **字体层级 ≤ 3 级**（标题 / 正文 / 辅助）；只在 Hero、封面、PPT 使用全大写 kicker，
  不要在每张卡片标题上再加小标签；行宽 < 80 字符（`max-width: 68ch`）。
- **非对称布局**：主内容 2/3 + 上下文 1/3；KPI 行允许 1 个主指标卡占 2 列；表格页不要用卡片包住每一行。
- **动效克制**：一个编排时刻（页面一次性入场）> 满屏 fade-up；hover 不做"位移 + 缩放 + 发光"三件套。
- 参考小样：`work/product_research/samples/l1_overview_mockup.html`（单英雄仪表 + 列表层级 + 术语 tooltip）。

---

## 6. 圆角、描边、阴影、光效

### 6.1 圆角

| Token | 值 | 用途 |
|---|---|---|
| `--lf-radius-xs` | 4px | 标签、热力图格 |
| `--lf-radius-sm` | 6px | 小徽标、tooltip |
| `--lf-radius-md` | 8px | 按钮、输入框、小卡 |
| `--lf-radius-lg` | 12px | 中卡、toast |
| `--lf-radius-xl` | 16px | **卡片（默认）**、空状态容器 |
| `--lf-radius-2xl` | 20px | 弹窗、抽屉圆角 |
| `--lf-radius-3xl` | 24px | 大面板（安装/启动遮罩） |
| `--lf-radius-pill` | 999px | 胶囊标签、状态徽标、分段控件 |
| `--lf-radius-full` | 50% | 圆点、头像 |

### 6.2 描边

`--lf-border-1`（默认 `#22314F`）、`--lf-border-2`（强 `#2E4468`）、`--lf-border-3`（hover `#3A557D`）、
`--lf-border-accent-soft`（青 18%）、`--lf-border-accent`（青 45%）。1px 为主，重要容器 1px + 顶部 2–3px 青/橙渐变条。

### 6.3 阴影与光效

- 深色底上**优先用"描边 + 内高光 + 青/橙辉光"制造层次**，避免大面积黑色投影。
- 卡片：`--lf-shadow-card`；抽屉 `--lf-shadow-drawer`；弹窗 `--lf-shadow-modal`。
- 焦点：`--lf-shadow-focus`（3px 青色 30% 环）；危险操作 `--lf-shadow-focus-warm`。
- 辉光仅用于：选中态、主按钮 hover、当前 KPI、DEI 仪表、Hero 光晕；**不要给每个卡片都加辉光**。
- HUD 角标（视频语言）：`--lf-hud-line`，仅在封面/图表卡/空状态边缘使用，线宽 1–2px、长度 14–60px，
  一屏不超过 4 处，**不要**在表格行/按钮上使用。

---

## 7. 动效（v1.1 基线：ui-animation easing defaults）

### 7.1 原则

- 动效只为 4 件事：**反馈、方向/空间连续、状态变化、克制的愉悦**；高频操作不可炫技。
- 只动 `transform` / `opacity`；`color`、`background-color`、`border-color`、`box-shadow` 可做状态反馈。
  **禁止**过渡 `width/height/top/left`（例外：刻意容器尺寸动画，需单独评审），**禁止** `transition: all`。
- 高频/短暂 UI（hover、tooltip、popover、面板开合）：**进入即时（0ms 或 ≤120ms）、退出快速（100–150ms）**。
- 常规交互 ≤ 300ms；时长随距离缩放（全屏滑动可 >300ms，6px 位移 <150ms）。
- 配对元素（modal + overlay、tooltip + arrow、FAB + label）共享同一 easing + duration。
- 不为挂载而自动播放入场动画（首屏一次性编排除外）；hover/transform 动效需 `@media (hover: hover) and (pointer: fine)` 门控。
- `prefers-reduced-motion: reduce`：空间位移归零，**保留颜色/透明度反馈**；循环装饰动画 `animation-play-state: paused`（不是 `display:none`）。

### 7.2 时长 / 缓动基线（token）

| 场景 | Token | 值 | 曲线 |
|---|---|---|---|
| 按钮按压 | `--lf-dur-press` | 120ms | `--lf-ease-press` `(.25,.46,.45,.94)` |
| Tooltip / 小浮层 | `--lf-dur-tooltip` | 150ms（退出 100ms） | `--lf-ease-enter` |
| 下拉 / 选择 | `--lf-dur-dropdown` | 200ms | `--lf-ease-enter` |
| 页签 / 面板 / 抽屉位移 | `--lf-dur-move` | 240ms | `--lf-ease-move` `(.25,1,.5,1)` |
| 卡片 / 面板入场（低频） | `--lf-dur-enter` | 260ms | `--lf-ease-enter` `(.22,1,.36,1)` |
| 退出 / 关闭 | `--lf-dur-exit` | 120ms | `--lf-ease-in` |
| 弹窗 / 抽屉 | `--lf-dur-modal` | 280ms | `--lf-ease-enter`（长距离可用 `--lf-ease-drawer`） |
| 页面 / 层级切换 | `--lf-dur-page` | 320ms | `--lf-ease-move` |
| 列表 stagger | `--lf-stagger` | 45ms（密集 30ms） | —（总时长 <300ms） |
| 图表 draw-in / 文字揭示 | 460–620ms | `--lf-ease-expo` `(.19,1,.22,1)` | 仅首屏一次 |
| 数字 count-up | 600ms | `--lf-ease-out` | 最终必须精确显示 |
| 颜色 / 透明度反馈 | `--lf-dur-feedback` | 160ms | `ease`（reduce 下保留） |
| 品牌 loading / 循环 | 1200–1600ms | `linear`（旋转）/ `ease-in-out`（呼吸） | 离屏 paused |

组合过渡直接引用：`--lf-transition-press / enter / exit / move / tooltip / modal / page / colors`。

### 7.3 六个标准配方（可直接抄）

1. **按钮按压**：`:active { transform: scale(.98) }` + `transition: var(--lf-transition-press)`；0ms 触发，`touch-action: manipulation`；`:focus-visible` 同时显示焦点环。
2. **Tooltip / 术语浮层**：进入 opacity 0→1 + translateY(4px→0)，150ms；退出 100ms；`transform-origin` 在触发元素；同组后续 tooltip 立即打开（不重复动画）；支持 Tab 聚焦、Esc 关闭、焦点不丢失。
3. **页签 / 面板位移（L1–L6 层级切换）**：240ms move 曲线，方向与空间位置一致（前进左→右，返回右→左）；指示器与内容同帧开始；避免"瞬移"。
4. **卡片 / 面板入场**：260ms enter + 30–50ms stagger（≤6 项，总时长 <300ms）；同一容器只做一次入场；**不做滚动揭示营销动画**（首屏以下内容直接可见）。
5. **图表 draw-in**：`transform: scaleX(0→1)` + `transform-origin: left`（不要动 width），expo 曲线 460–620ms，滚动入视口时触发一次；数字与坐标轴同步出现，不逐帧抖动。
6. **数字 pop-in / 原地确认**：KPI 数字 300–600ms count-up，结束值精确；确认类操作在**触发按钮原地**变为"已复制/已加入"1.4s 后回退（不用角落 toast）；错误用抖动（≤3 次、120ms/次）或颜色反馈，不用大位移。

### 7.4 实现与降级

- 优先级：CSS transition > WAAPI > CSS keyframes > JS（`requestAnimationFrame`）；中断时 transition 可重定向，keyframes 会重头开始。
- DOM 进入用 `@starting-style`；不支持时用 `data-mounted` 类兜底。
- `will-change` 只在动画期间挂，结束即移除；循环动画用 `IntersectionObserver` 离屏暂停。
- 实现落地（product-motion，已接入）：`deliverables/product/app/web/css/motion.css` + `js/features/motion.js`（`window.MOTION`，零依赖）；`--m-*` 读取 `--lf-dur-base/--lf-ease-out`，故本文件 token 调整会同步改变产品动效节奏。
- 性能基线（Edge headless / 产品真实后端，详见 `work/product_motion/perf_baseline.md` §2/§3）：
  CLS **0.0013**、滚动 p95 帧间隔 **16.7–16.9ms（≈60fps）**、路由切换 **26–76ms**、
  动效模块未新增长任务、6 页面 0 JS 错误；reduced-motion 下内容全部可见、无动画运行。

### 7.5 自检清单（评审/QA 可 grep）

- [ ] 无 `transition: all`、无 `width/height/top/left` 过渡（grep `transition` 与 `@keyframes`）。
- [ ] 动画属性只有 `transform` / `opacity` / 颜色类；无 `filter` 大模糊（核心交互禁用）。
- [ ] hover 动效有 `@media (hover: hover) and (pointer: fine)` 门控。
- [ ] 同组 tooltip 第二次起立即出现；tooltip 可 Tab 聚焦、Esc 关闭。
- [ ] stagger 30–50ms 且总时长 <300ms；无滚动揭示。
- [ ] `prefers-reduced-motion` 下：无空间位移、内容可见、颜色/焦点反馈保留（用 Edge emulate / `MOTION.setReduced(true)` 验证）。
- [ ] 循环装饰动画离屏 `animation-play-state: paused`；`will-change` 不常驻。

---

## 8. 图标系统

### 8.1 规格

- 24×24 网格；描边 **1.7**；`fill:none`；`stroke-linecap/linejoin: round`；颜色 `currentColor`。
- 显示尺寸：16（紧凑表格/标签）、20（导航/按钮默认）、24（页面区块头）、28（功能入口大图标）。
- 线框风格、圆角端点，与视频里的细线 HUD 语言一致；不使用实心/双色图标（状态点除外）。

### 8.2 图标清单（56 个）

| 分类 | 图标 |
|---|---|
| 导航（8） | `dashboard` `video` `library` `model` `chat` `robot` `skill` `settings` |
| 操作（21） | `upload` `download` `export` `filter` `search` `play` `pause` `check` `close` `plus` `minus` `arrow-right` `arrow-up-right` `chevron-down` `chevron-right` `external-link` `refresh` `copy` `trash` `edit` `eye` |
| 状态（11） | `info` `warning` `error` `success` `clock` `calendar` `user` `lock` `shield` `menu` `link` |
| 模型/数据（16） | `classify` `sparkle` `bolt` `layers` `gauge` `target` `database` `radar` `grid` `list` `sort` `chart-bar` `flow` `file-text` `image` `code` |

### 8.3 页面导航映射（必须一致）

| 页面 | 图标 | 页面 | 图标 |
|---|---|---|---|
| 工作台 | `dashboard` | AI 助手 | `robot`（对话内用 `chat`） |
| 视频分析 | `video` | 技能与评测 | `skill` |
| 案例库 | `library` | 设置 | `settings` |
| 模型与口径 | `model` | 上传视频 | `upload` |

### 8.4 用法

```html
<script src="assets/brand/icons.js"></script>
<svg class="lf-icon" aria-hidden="true"><use href="#i-dashboard"></use></svg>
```

```css
.lf-icon { width:20px; height:20px; color: var(--lf-text-2); flex:none; }
.is-active .lf-icon { color: var(--lf-cyan); }
```

- 纯图标按钮必须加 `aria-label`；装饰性图标 `aria-hidden="true"`。
- 图标与文字基线对齐：`display:inline-flex; align-items:center; gap:8px`。
- 不要给图标加阴影、渐变填充、多色（`currentColor` 单一颜色）；状态用文字/圆点表达。

---

## 9. 组件规范

### 9.1 顶栏（Topbar）

高 56px，`background: var(--lf-bg-topbar)` + `backdrop-filter: blur(12px)`，底边 `1px var(--lf-divider)`。
左侧放 `logo-nav-dark.svg`（高 36px）；中部/左侧 6 个页签（字 14px，间隔 24px，active 青色 + 下方 2px 青线）；
右侧依次：DeepSeek 状态徽标（在线绿点 / 离线灰点 + "离线模式"）、设置图标按钮、帮助图标按钮。

### 9.2 侧边导航

宽 220px；条目高 40px、圆角 8px、左内边距 12px、图标 18px + 文字 14px、条目间距 4px。
默认文字 `--lf-text-2`；hover `--lf-state-hover`；active `--lf-state-selected` + 文字 `--lf-cyan` +
左侧 3px 青色圆角条。分组标题 11px 大写、`--lf-text-3`。

### 9.3 按钮

| 类型 | 样式 | 用法 |
|---|---|---|
| Primary | 青底 + 深色字（`--lf-text-on-cyan`），hover 提亮 + 青辉光 | 每屏 ≤1 个主操作（分析/上传/发送） |
| Secondary | 透明底 + 1px `--lf-border-2` + 白字，hover 青边 | 次操作（导出、重置） |
| Ghost | 无底无框，hover 青字/青底 8% | 图标按钮、表格行内操作 |
| Danger | 红色 12% 底 + 红字红边 | 删除、清空（需二次确认） |

尺寸：sm 28 / md 32 / lg 36 / xl 40；圆角 8px；横向内边距 16px；图标 16px + 文字 8px 间距。
状态：hover 提亮 8%；active 下沉 1px；disabled 40% 不透明度 + `cursor:not-allowed`；focus 3px 青色焦点环。
加载态：左侧 14px 旋转圈 + 文案"分析中…"，禁止重复提交。

### 9.4 卡片与 KPI

- 卡片：`--lf-bg-card` + `--lf-card-border` + 16px 圆角 + 20px 内边距 + `--lf-shadow-card`；
  hover 边框 `--lf-border-3`，不放大（避免抖动）。
- 卡片标题行：左标题 16px/600 + 右侧操作（导出/更多）；副标题 12px `--lf-text-2`。
- KPI 卡：label 12px `--lf-text-2` → value 40–48px/700（tabular-nums，白或青）→ sub 11px `--lf-text-3`；
  顶部 3px 强调条（青；重点 KPI 用橙）；数值变化用 count-up。
- 卡片内图表高度按 160/240/320 token，图表与卡片边缘留 8–12px。

### 9.5 标签 / 徽标 / 状态点

- 分类标签：`K1–K6` 用 `--lf-chart-1/2/3/4/5/6` 的 14% 底 + 实色文字，胶囊型，高 24px，字号 12px；
  同时显示类别名（如 `K1 直给产品`），不要只给编号。
- 意图标签：`A22 / B19 / C13` 用中性 chip（`--lf-bg-3`），C 意图用橙色描边提示"弱进房"。
- DEI 分档徽标：`S/A/B/C/D` + 分值，颜色用 `--lf-tier-*`，深底 16% + 实色字。
- 数据来源标记：`measured`（绿）/ `proxy`（蓝）/ `weak`（灰）小圆点 + 11px 文字；
  "proxy/weak" 必须可 hover 查看口径说明。
- 版本徽标：`v2.0.0-frozen` 用等宽 10–11px + 青色描边胶囊。
- DeepSeek 状态：在线 `--lf-online` 绿点 + "DeepSeek 在线"；离线 `--lf-offline` 灰点 + "离线模式"；
  不允许只显示颜色不显示文字。

### 9.6 表格

表头高 40px、行高 44px；表头 `--lf-text-2` 12px/600，行文字 13px；斑马纹不使用（深色底用分隔线）；
hover `--lf-bg-3`；选中行左侧 3px 青色条；数字右对齐 + tabular-nums；DEI 列显示"色点 + 数值 + 档位"；
可排序列显示 `sort` 图标（当前列青色）；长文本截断 + tooltip；表头 sticky（`top: 0`，背景 `--lf-bg-2`）。

### 9.7 输入 / 上传

- 输入/文本域：`--lf-bg-inset` + 1px `--lf-border-1` + 8px 圆角，高 36px，内边距 12px；
  focus：青边 + 3px 焦点环；placeholder `--lf-text-3`；错误红边 + 12px 红字提示。
- 上传区：虚线 2px `--lf-border-2`、16px 圆角、最小高 180px、图标 `upload` 32px；
  hover/拖入：青边 + `--lf-cyan-soft` 底 + `--lf-glow-cyan`；显示"支持 mp4，单文件 ≤50MB"；
  上传中显示进度条（青）+ 文件名 + 取消按钮。
- 分段控件（Tab 切换上传/粘贴/样例）：胶囊容器 `--lf-bg-inset`，选中项 `--lf-bg-3` + 青字。

### 9.8 抽屉 / 弹窗 / Toast / Tooltip

- 抽屉：右侧宽 480–560px，左圆角 20px，背景 `--lf-bg-2`，`--lf-shadow-drawer`，遮罩 `--lf-bg-overlay`；
  顶部标题 18px + 关闭按钮；内容区可滚动；ESC 关闭。
- 弹窗：最大宽 720px，圆角 20px，`--lf-shadow-modal`，遮罩同抽屉；主操作在右下（Primary）。
- Toast：顶部居中或右下，圆角 12px，左侧状态图标，1 行文案 + 可选操作；3–5s 自动消失；
  成功/警告/错误用 `--lf-success/warning/danger` 的 12% 底 + 实色边框。
- Tooltip：`--lf-bg-3` + 1px 边框 + 6px 圆角 + 12px 文字，最大宽 280px。

### 9.9 图表（内联 SVG/Canvas 自绘）

| 图表 | 规范 |
|---|---|
| DEI 仪表 | 240° 弧（150°→390°），轨道 `#16303A` 18px，进度青渐变 18px + 圆端；中心 DEI 数值（48–56px/700）+ 档位徽标 + 阈值刻度；下方标注 `v2.0.0-frozen` |
| DEI 分布直方图 | 柱宽 12–16px、圆角 3px、青渐变；阈值虚线（橙）标注 S/A/B/C 位置；x 轴 0–100 |
| 4 维雷达 | 4 边形网格（`--lf-chart-grid`）；数据面 `--lf-chart-area` + 青描边 2px；顶点值 11px 等宽；D-A~D-D 标签 12px |
| 类别 × 维度热力图 | 18 行（K1–K6 × A/B/C）；`--lf-heat-0..5`；行/列标签 11–12px；图例见 §3.5；K3–K6 行标注"先验未校准" |
| 阶段时间轴 | S1–S4 横条（高 28px，圆角 6px）；播放头 2px 白/青竖线；阶段名 11px；悬停显示时间与文案摘要 |
| I1–I9 指标条 | 轨道 `--lf-bg-inset`，填充青（缺失用虚线轨道 + "缺失" 灰字）；值右对齐等宽；覆盖数 n 用小字 |
| 权重条 | 横向条 + 数值（3 位小数）；实测权重青、先验权重灰、类别权重蓝；CI 用细横线 + 端点圆 |
| 对话气泡 | 用户右侧青 14% 底 + 白字；助手左侧 `--lf-bg-card`；头像 28px 六边形；时间 10px `--lf-text-3` |
| 工具调用轨迹卡 | `--lf-bg-inset` + 12px 圆角；`bolt` 图标 + 工具名等宽 12px 青；入参摘要 11px 灰（默认折叠）；结果摘要 + 状态点（成功绿/失败红/运行中青脉冲） |

图表通用：坐标轴/网格低对比（`--lf-chart-grid`）；数据标签 11px；悬停十字线 + tooltip；
空数据状态用文字 + `empty-analysis` 小插画；**禁止** 3D、渐变阴影、花哨动画。

### 9.10 空 / 加载 / 错误状态

| 状态 | 插画 | 文案结构 |
|---|---|---|
| 工作台空 | `empty-workbench.svg`（320–420px 宽） | 标题（"还没有数据"）+ 说明（1 行）+ 主操作（加载内置样例 43）+ 次操作（上传视频） |
| 视频分析空 | `empty-analysis.svg` | 标题 + 说明（"上传 mp4 / 粘贴文案 / 选择样例"）+ 三个入口按钮 |
| 错误 | `error-state.svg` | 标题（"分析失败"）+ 原因（脱敏）+ "重试" + "改用离线样例" |

- 插画本身无文字，尺寸建议宽 320–420px，居中，上下留白 24–32px。
- 加载：短等待用 `loading-dots.svg`（内联/`<img>`）；长等待用骨架屏（`--lf-skeleton-base` + shimmer 1200ms）；
  全屏品牌加载用 `loading-flow.svg`（120px）。
- 错误必须给出下一步（重试、切离线、检查网络/API Key），符合后端 `next_steps` 字段。

---

## 10. 截图与演示规范（QA / 文档 / PPT）

### 10.1 截图参数

| 项 | 规范 |
|---|---|
| 分辨率 | **1920×1080**（主）或 **1440×900**（备用），DPR=1，16:9 |
| 浏览器 | Chrome/Edge headless，无浏览器 UI、无标签栏、隐藏滚动条 |
| 主题 | 深色（唯一主题）；页面背景用 `--lf-gradient-page`，不要纯黑 |
| 内容状态 | 数据已加载完成、无 loading、无 toast、无报错；样例统一用**案例 43**（v1 87.04/S、K1×B1、DEI 55.81/A） |
| 敏感信息 | 设置弹窗截图 API Key 必须打码为 `sk-••••••••`；不出现在任何截图/日志 |
| 字体 | 系统 Microsoft YaHei；截图前确认中文无豆腐块 |
| 输出 | PNG 8-bit；单张 < 1.5MB；命名 `01_dashboard_1920x1080.png` … `06_skill_1920x1080.png` |

### 10.2 截图前检查清单

- [ ] 6 个页面均可打开，控制台无 JS 报错（headless 抓 console）。
- [ ] 图表全部渲染（无空白 SVG/Canvas）、KPI 数字与冻结值一致（54 / 17 / 35 / 54 / 85.4%）。
- [ ] 无 "undefined / NaN / [object Object]" 文本。
- [ ] 顶栏 DeepSeek 状态与实际一致（无 Key 时"离线模式"）。
- [ ] 长文本不溢出、表格不横向截断、无横向滚动条。
- [ ] 空状态/错误状态截图另存（如有）。

### 10.3 标注规范（文档/PPT 用）

- 标注框：1.5px `#35E0D0`、圆角 6px、外扩 8px；框外 12% `#05080F` 遮罩压暗（不要模糊）。
- 标注文字：12–13px Microsoft YaHei Bold，深色字 `#06121A` 放在青底标签（高 24px、圆角 6px、内边距 8px）。
- 引线：1.5px 青色直线/折线 + 3px 圆点端点；单图标注 ≤ 3 处。
- 编号：`① ② ③` 与图注一一对应；图注在截图下方 12px `--lf-text-2`。
- 禁止在截图上加夸张箭头、红色手绘圈、荧光笔效果。

### 10.4 PPT / 文档使用

- 深色页：直接把截图放 `#0B1220` 面板，圆角 12px、1px `#22314F` 描边、外留 24px。
- 浅色页：截图外加深色圆角容器（避免白底刺眼）；Logo 用 `logo-lockup-light.svg`。
- 海报：直接用 `poster-1600x900.png`（含 KPI 与产品名）；需要修改文案时改 `work/product_brand/gen/make_scenes.py` 重生成。
- 封面/README：`hero-flow-1920x1080.svg`（无文字）+ 叠加标题；或 `logo-stacked-dark.svg` 居中。

---

## 11. 无障碍（Accessibility）

- 对比度：正文 ≥ 4.5:1，大字/图形 ≥ 3:1（见 §3.4）；`--lf-text-3` 不可用于 12–14px 正文。
- 焦点：所有可交互元素有可见焦点环（3px 青 30% + 1px 青边），**禁止** `outline: none` 无替代。
- 键盘：Tab 顺序符合视觉顺序；ESC 关闭弹窗/抽屉；Tab 键在弹窗内循环（focus trap）；
  分页/分段控件用左右方向键切换；表格支持键盘进入详情。
- 图标：装饰性 `aria-hidden="true"`；图标按钮必须有 `aria-label`；图标 + 文字时文字可被读屏。
- 颜色不是唯一编码：DEI 档位必须带 S/A/B/C/D 字母；在线/离线必须有文字；图表系列超过 4 条时用
  线型（实线/虚线）辅助区分。
- 动效：尊重 `prefers-reduced-motion`；无自动播放音频/视频；加载动画可被读屏播报（`aria-live="polite"`）。
- 字号缩放 200% 不破版：容器用 `min-height` 而非固定高度。
- **触控目标 ≥ 44×44 CSS px**（WCAG 2.5.5）：图标按钮视觉尺寸 16–24px，命中区用 padding 或 `::after` 扩到 44×44；表格行内操作按钮间距 ≥ 8px。
- **非文本对比 ≥ 3:1**（WCAG 1.4.11）：输入框/按钮边界用 `--lf-border-control`（`#4C6B90`，对 `#0B1220` 为 3.4:1），不要用 `--lf-border-1`（1.44:1）作为控件唯一边界；图表线条/焦点环同样 ≥3:1。
- **图表无障碍**：canvas/SVG 图表提供 `aria-label` 摘要 + 表格化 fallback（详情抽屉或导出 CSV），颜色不是唯一编码（分档带字母、系列用线型区分）。
- **错误与标签**：错误信息说明原因 + 修复方式（对应接口 `next_steps`，WCAG 3.3.1）；所有输入有可见 label 与示例（WCAG 3.3.2）；异步结果用 `aria-live="polite"` 播报。
- 完整清单见 `accessibility-review`（WCAG 2.1 AA）：对比度 / 键盘 / 焦点 / touch target / 200% zoom。

---

## 12. Do & Don'ts（总表）

| ✅ Do | ❌ Don't |
|---|---|
| 用 `--lf-*` token 取值 | 手写十六进制/魔法数字（会漂移） |
| 深蓝底 + 青为主 + 橙点缀 | 大面积橙色/紫色/霓虹渐变；纯黑底 |
| 卡片 16px 圆角、1px 描边、轻阴影 | 重投影、玻璃拟态过度、3D 翻转 |
| 数字 `tabular-nums`、单位/口径标清 | 只显示数字不写口径（n、批次、冻结版本） |
| 图表用 `--lf-chart-*`、阈值虚线 | 自己调色/随机色；红绿当唯一区分 |
| 6 页导航固定名称 + 固定图标 | 页面名换成"首页/看板"等别名 |
| 图标 1.7 描边、currentColor | 实心图标混用、多色图标、加阴影 |
| 空状态插画无文字、页面叠文案 | 把文案写进插画（改文案要重画） |
| 截图 1920×1080、案例 43、无 Key | 截到 loading、报错、真实 API Key、半屏滚动条 |
| Logo 用官方 SVG、深/浅分版 | 拉伸/改色/重排字标/在白底用深色版 |
| 保留模型边界声明（12 条 caveats） | 宣称"预测成交/保证爆款" |

---

## 13. 资产清单与用法

### 13.1 目录

```
deliverables/product/app/web/assets/
├── design-tokens.css                 # 设计 token（--lf-*，v1.1）
└── brand/
    ├── README.md                     # 前端接入说明
    ├── manifest.json                 # 机器可读清单 + 用法片段
    ├── logo-mark.svg / logo-mark-light.svg
    ├── logo-lockup-dark.svg / logo-lockup-light.svg
    ├── logo-nav-dark.svg
    ├── logo-wordmark-dark.svg / logo-wordmark-light.svg
    ├── logo-stacked-dark.svg
    ├── favicon.svg / favicon-16.svg
    ├── favicon-16.png / favicon-32.png / favicon-180.png
    ├── icons.svg / icons.js          # 56 图标 sprite
    ├── hero-flow-1920x1080.svg / hero-flow-1600x600.svg
    ├── empty-workbench.svg / empty-analysis.svg / error-state.svg
    ├── loading-flow.svg / loading-dots.svg
    ├── poster-1600x900.svg
    └── preview/
        ├── brand-sheet.png           # Logo 总览（深浅/尺寸/nav/竖排/favicon）
        ├── hero-flow-1920x1080.png   # Hero 预览/文档用
        ├── hero-flow-1600x600.png
        └── poster-1600x900.png       # 海报（可直接进 PPT/文档）
```

### 13.2 精简 HTML 片段

```html
<!-- 1) token + 图标 -->
<link rel="stylesheet" href="assets/design-tokens.css">
<link rel="stylesheet" href="css/app.css">
<script src="assets/brand/icons.js"></script>

<!-- 2) favicon -->
<link rel="icon" type="image/svg+xml" href="assets/brand/favicon.svg">
<link rel="icon" sizes="32x32" type="image/png" href="assets/brand/favicon-32.png">
<link rel="apple-touch-icon" sizes="180x180" href="assets/brand/favicon-180.png">

<!-- 3) 顶栏品牌 -->
<img src="assets/brand/logo-nav-dark.svg" height="36" alt="LIVEFLOW Quant Studio">

<!-- 4) 导航图标 -->
<svg class="lf-icon" aria-hidden="true"><use href="#i-dashboard"></use></svg>

<!-- 5) Hero 背景 -->
<img src="assets/brand/hero-flow-1920x1080.svg" class="hero-art" alt="">

<!-- 6) 空状态 -->
<img src="assets/brand/empty-workbench.svg" width="360" alt="">
```

### 13.3 复现与修改

```bash
python work/product_brand/gen/build.py   # 重新生成/发布全部品牌资产 + 自检
```

- 源文件：`work/product_brand/src/**`（SVG/CSS/README）、`work/product_brand/gen/**`（生成与发布脚本）。
- 生成器：`make_logo.py`（Logo/favicon）、`make_icons.py`（图标）、`make_scenes.py`（Hero/插画/海报）、
  `build.py`（发布 + Chrome headless 转 PNG + 自检）。
- 自检内容：无 `http(s)://` 外链、SVG 不内嵌位图、总大小 < 5 MB、favicon 透明角。
- 本版实测：**30 files / 2.01 MB**（含预览 PNG；品牌资产本体 < 200 KB）。
- 动效：本文件 §7 为规范基线；实现由 product-motion 提供（`css/motion.css` + `js/features/motion.js`，`--m-*` 读取 `--lf-*`），性能基线见 `work/product_motion/perf_baseline.md`。

---

## 14. 与视频 / PPT 的一致性（来源与校验）

| 视觉元素 | 产品规范 | 视频/图表来源 |
|---|---|---|
| 底色渐变 | `#0B1220 → #101A2E → #080D18` | `work/video/lib/design.py` BG_TOP/BG_BOT/BG_DEEP |
| 品牌青/橙/白/灰 | `#35E0D0 / #FF7A45 / #F2F6FF / #8AA0B8` | 同上 CYAN/ORANGE/WHITE/MUTED |
| 网格 | 透视网格 `#1E2E46` + 细点阵 | 视频 `make_background()` |
| HUD 角标 | 52px 边距、62px 长、1–2px 青线 | 视频 `add_hud()` |
| 英文小标签 | 11–12px、字距 0.16–0.24em | 视频 `PROCESS FILM / 2026`、`MODEL v2.0` |
| 六边形 + L | 标志同源 | 视频片尾六边形 logo |
| 口号 | 从流量到导流 / 可量化·可解释·可优化 | 视频片头/片尾 |
| 数字 | 54/17/35/85.4%… | `model_spec_v2.json`（v2.0.0-frozen）→ 视频/PPT 同步 |
| 动效 | 按压 120 / tooltip 150 / 位移 240 / 入场 260 / 弹窗 280ms；enter/move 曲线、stagger 45ms | `ui-animation`（MIT）easing defaults；`work/product_research/samples/motion_gallery.html`；product-motion `motion.css` |
| 反模板化 | 每页 1 个英雄元素、卡片墙禁令、渐变/辉光预算 | `frontend-design`（官方）；`work/product_research/samples/l1_overview_mockup.html` |

校验方法：新页面截图与 `deliverables/figures/v2/f01_audit_flow_dark.png` 并排对比——底色、青/橙明度、
标题字重、HUD 线宽应一致；与 `deliverables/06_模型过程演示.mp4` 片头/片尾抽帧对比 logo 与字号气质。

> 参考技能与证据（product-skills-scout task-9）：`ui-animation`（MIT，动效基线 + transition recipes）、
> `frontend-design`（官方，视觉方向 / 反模板化）、`accessibility-review`（官方，WCAG 2.1 AA 清单）。
> 动效实现与性能证据见 product-motion：`work/product_motion/README.md` §2/§7、
> `work/product_motion/perf_baseline.md` §2/§3（60fps、CLS 0.0013、无新增长任务）。

---

*文档版本 v1.1 · 2026-11-06 · 作者 product-brand · 任何视觉改动请同步更新本文件与 `design-tokens.css`。*
