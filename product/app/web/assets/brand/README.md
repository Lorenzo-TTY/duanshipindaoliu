# LIVEFLOW Quant Studio · 品牌资产使用说明（给前端/文档）

> 全部资源为本地文件、零 CDN、零外部字体；品牌色与 `deliverables/06_模型过程演示.mp4`
> 片头/片尾一致（底 `#0B1220/#101A2E`、青 `#35E0D0`、橙 `#FF7A45`、白字 `#F2F6FF`）。
> 完整设计规范见 `deliverables/product/docs/brand/brand_guide.md`；机器可读清单见 `manifest.json`。

## 1. 接入顺序

```html
<link rel="stylesheet" href="assets/design-tokens.css">   <!-- 1) 设计 token（--lf-*） -->
<link rel="stylesheet" href="css/app.css">                <!-- 2) 业务样式（用 var(--lf-...)） -->
<link rel="icon" type="image/svg+xml" href="assets/brand/favicon.svg">
<link rel="icon" sizes="32x32" type="image/png" href="assets/brand/favicon-32.png">
<link rel="apple-touch-icon" sizes="180x180" href="assets/brand/favicon-180.png">
...
<script src="assets/brand/icons.js"></script>             <!-- 3) 图标 sprite（自注入） -->
```

## 2. 顶栏品牌区

```html
<img src="assets/brand/logo-nav-dark.svg" height="36"
     alt="LIVEFLOW Quant Studio · 导流短视频量化工作台">
```

- 顶栏 56px 高时用 `logo-nav-dark.svg`（高 36px）；
- 登录/启动遮罩/海报用 `logo-stacked-dark.svg` 或 `logo-lockup-dark.svg`；
- **深色底用 `-dark` 版，浅色底用 `-light` 版**，不要混用；
- 纯标志（无文字）：`logo-mark.svg` / `logo-mark-light.svg`，最小 16px。

## 3. 图标（56 个，24×24，1.7 描边，currentColor）

```html
<svg class="lf-icon" aria-hidden="true"><use href="#i-dashboard"></use></svg>
<!-- 或 JS：el.innerHTML = LFIcon('video', 20, 'nav-icon'); -->
```

```css
.lf-icon { width:20px; height:20px; color: var(--lf-text-2); flex:none; }
.nav-item.is-active .lf-icon { color: var(--lf-cyan); }
```

6 个页面导航映射：工作台 `dashboard` · 视频分析 `video` · 案例库 `library` · 模型与口径 `model`
· AI 助手 `robot` · 技能与评测 `skill`；另有 `upload / export / filter / search / play /
settings / warning / check / close / chart-bar / gauge / target / database / flow / sparkle`
等（全量见 `manifest.json` 的 `icons` 字段）。

> `icons.js` 会在 DOMContentLoaded 时把 sprite 注入到 `<body>` 顶部（id=`lf-icon-sprite`），
> 因此 `file://` 直接打开页面也能用；`icons.svg` 是同一份 sprite 文件，可自行内联到 index.html。

## 4. 视觉素材

| 文件 | 尺寸 | 用途 |
|---|---|---|
| `hero-flow-1920x1080.svg` | 1920×1080 | 首页/落地页 Hero 背景（无文字，可叠标题），也可作 README/PPT 封面 |
| `hero-flow-1600x600.svg` | 1600×600 | 宽幅 banner / 页头横图 |
| `poster-1600x900.png` | 1600×900 | 产品宣传海报（含 KPI 与产品名，文档/PPT 直接用） |
| `empty-workbench.svg` | 480×320 | 工作台空状态（无数据/加载失败重试入口） |
| `empty-analysis.svg` | 480×320 | 视频分析空状态（未上传/未选择样例） |
| `error-state.svg` | 480×320 | 错误/失败状态（接口异常、上传失败） |
| `loading-flow.svg` | 120×120 | 品牌化加载动画（SMIL，可直接 `<img>`） |
| `loading-dots.svg` | 72×24 | 轻量三点加载 |

空状态插画本身**不含文案**，请由页面叠加标题/说明/按钮：

```html
<div class="empty-state">
  <img src="assets/brand/empty-analysis.svg" width="360" alt="">
  <h3>还没有分析结果</h3>
  <p>上传 mp4，或直接选择内置样例（推荐样例 43）开始。</p>
  <button class="btn btn-primary">上传视频</button>
</div>
```

## 5. 设计 token 速查

所有变量均为 `--lf-*` 前缀，不覆盖业务样式：

- 底色：`--lf-bg-1`(页面) `--lf-bg-2`(抬升) `--lf-bg-card`(卡片) `--lf-bg-inset`(输入/图表内衬)
- 文字：`--lf-text-1/2/3/4`（主/次/辅助/禁用）
- 品牌：`--lf-cyan` `--lf-orange`（强调 ≤10% 面积）；语义：`--lf-success/warning/danger/info`
- DEI 分档：`--lf-tier-s/a/b/c/d` + `-soft`（S≥67.04 / A≥54.90 / B≥46.02 / C≥38.52 / D<38.52）
- 图表：`--lf-chart-1..8`、`--lf-chart-grid`、`--lf-chart-threshold`、热力图 `--lf-heat-0..5`
- 字号：`--lf-fs-2xs..8xl`；行高 `--lf-lh-tight/snug/normal`；字距 `--lf-ls-wider/widest`
- 间距：`--lf-space-1..24`（4px 基准）；圆角：`--lf-radius-xs..3xl/pill`
- 阴影/光：`--lf-shadow-card`、`--lf-glow-cyan`、`--lf-shadow-focus`
- 动效：`--lf-dur-press/tooltip/move/enter/exit/modal/page/feedback`、`--lf-ease-enter/move/press`、`--lf-stagger`、`--lf-transition-press/enter/move/tooltip/modal`（基线 ui-animation，product-motion 的 `--m-*` 已读取 `--lf-*`）
- 布局：`--lf-topbar-h`(56) `--lf-sidebar-w`(220) `--lf-content-max`(1440) `--lf-page-pad`(32)
- 组件：`--lf-control-h-*` `--lf-card-radius`(16) `--lf-card-pad`(20) `--lf-table-row-h`(44)

常用示例：

```css
.card { background: var(--lf-bg-card); border: var(--lf-card-border);
        border-radius: var(--lf-card-radius); padding: var(--lf-card-pad);
        box-shadow: var(--lf-shadow-card); }
.kpi-value { font-size: var(--lf-fs-5xl); font-weight: var(--lf-fw-bold);
             color: var(--lf-text-1); font-variant-numeric: var(--lf-font-feature-num); }
.btn-primary { background: var(--lf-cyan); color: var(--lf-text-on-cyan);
               border-radius: var(--lf-btn-radius); height: var(--lf-control-h-lg); }
```

## 6. 注意

- 不要改 `assets/brand/**` 与 `design-tokens.css` 的颜色/结构；需要新图标或新 token 找 product-brand。
- 不允许引入 CDN、外部字体、外链图片；`assets/cases/**` 是产品数据，不属于品牌资产。
- 截图规范见 `docs/brand/brand_guide.md` §10（1920×1080、隐藏滚动条、无 API Key、样例 43 状态）。

## 7. 浅色版 v2（客户模式 / 美妆浅色，Round4）

客户版默认浅色；**服务商（provider）模式继续使用深色 v1.1 资产**。所有新文件带 `-light-v2` 后缀，不覆盖深色版。
全站色 token 以 `assets/design-tokens-v2.css`（product-beauty-ui）为唯一事实源；`light-v2-palette.css` 只有 `--lb-*` 品牌层。

```html
<!-- 客户模式：顶栏 logo（高 36px；≤1100px 用 32px） -->
<img src="assets/brand/logo-nav-light-v2.svg" height="36" alt="LIVEFLOW Quant Studio">
<!-- 侧栏：nav 版高 44px；三行完整 lockup 最小 64px；或 mark 38×38 + wordmark -->
<img src="assets/brand/logo-lockup-light-v2.svg" height="64" alt="LIVEFLOW Quant Studio · 导流短视频量化工作台">

<!-- favicon（客户模式浅色；provider 用深色 favicon.svg / favicon-32.png） -->
<link rel="icon" type="image/svg+xml" href="assets/brand/favicon-light-v2.svg">
<link rel="icon" sizes="32x32" type="image/png" href="assets/brand/favicon-light-v2-32.png">
<link rel="apple-touch-icon" sizes="180x180" href="assets/brand/favicon-light-v2-180.png">

<!-- Hero：banner 右侧 ≥38% 为留白，可叠真实视频封面；1920×1080 为完整艺术构图 -->
<img src="assets/brand/hero-light-v2-1600x600.svg" alt="">
<img src="assets/brand/hero-light-v2-1920x1080.svg" alt="">

<!-- 空状态 / 加载 -->
<img src="assets/brand/empty-workbench-light-v2.svg" width="360" alt="">
<img src="assets/brand/empty-analysis-light-v2.svg" width="360" alt="">
<img src="assets/brand/error-state-light-v2.svg" width="360" alt="">
<img src="assets/brand/loading-flow-light-v2.svg" width="120" alt="">
```

- 品牌层色板：`light-v2-palette.css`（`--lb-*`，色值 mirror `design-tokens-v2.css`，不覆盖 `--lf-*`）。
- 海报：`poster-light-v2-1600x900.svg` + 预览 `preview/light-v2-poster-1600x900.jpg`。
- Logo 规则：装饰玫瑰/香槟金只做色块与线条；文字/图标用 ink（玫瑰深 `#96505F`、金墨 `#8A6A22`、深莓 `#3E2B33`）。浅色 logo 不可放深底，深色 logo 不可放浅底。
- Hero 与插画为纯矢量、无文字，页面自行叠标题；空状态插画 480×320（显示宽 320–420px）。
- 完整规范：`work/product_brand/light_brand_guide.md`（色彩/对比度/logo 用法/截图规范）；深色规范见 `docs/brand/brand_guide.md` v1.1。
