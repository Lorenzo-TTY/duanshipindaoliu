# 54 样本主数据字段字典（feature_dictionary v1.0）

> 对应交付物：`deliverables/data/master_dataset.csv`（54 行 × 45 列，UTF-8-BOM）。
> 上游来源：`work/dataset/master_videos.csv`（58 列，data-eng 解析 xlsx 主表）、`work/model/target_v2.csv`（44 列，目标变量定案版）、`work/model/target_table.csv`（E 批附加字段）、`work/dataset/media_meta.csv`（时长/帧）、`work/dataset/screenshots_index.csv`（截图清单）。
> 更新日期：2026-11-06。字段口径以 `work/rubrics/target_definition_v0.2.md` 与 `work/research/metric_definitions.md` 为准。

## 0. 用法与三条硬规则

1. **不得把 `xlsx_pen_raw` 当作「短视频引流占比」直接使用**：该列是采集时混名的列，跨批次口径不同（见 §2）。可用目标只认 `y_share`（含 `target_status=L1/L2/L3` 分级）。
2. **不得把 `rpm_xlsx` 当 GPM 或成交效率 Y**：RPM 为考古加「分钟带货产出」，是直播场次级指标，依赖直播时长与账号体量（证据见 §5）。
3. **不得把 `exposure_xlsx` 与截图「直播曝光量」混用**：前者是短视频当日曝光，后者是直播间曝光，两者量级与口径均不同（B/D 批截图逐条核对，12/12 不同）。

## 1. 字段总览（按业务分组）

类型：num=数值，int=整数，cat=类别，date=日期，text=文本。
非空率为 `master_dataset.csv` 实测（n=54）。

| 字段 | 中文定义 | 类型 | 来源 | 口径/取值 | 非空率 | 可用性 |
|---|---|---|---|---|---|---|
| `fid` | 样本编号 | int | 文件夹编号 | 1–54 | 100% | ✅ 主键 |
| `batch` | 采集批次 | cat | 文件夹分组 | A(1-12)/B(13-24)/C(25-30)/D(31-42)/E(43-54) | 100% | ✅ 分层变量 |
| `brand` | 品牌名 | cat | xlsx「品牌名」 | 32 个品牌；IORE/ IORE瑷亦 为同一品牌不同写法 | 100% | ⚠️ 使用前合并同义 |
| `category_raw` | xlsx 原始品类 | cat | xlsx「品类」 | 粉底液 50/气垫 2/遮瑕液 1/遮瑕膏 1 | 100% | ❌ 不可靠（人工复核见下） |
| `category_checked` | 复核后品类 | cat | 视觉组逐条核对 | 粉底液 44/气垫 3/粉饼 2/遮瑕液 1/遮瑕膏 1/唇蜜 1/水乳 1/面膜 1 | 100% | ✅ 优先用此列 |
| `duration_s` | 视频时长（秒） | num | `media_meta.csv`（ffmpeg 解析 mp4） | 10.6–283.3，中位 46.7 | 100% | ✅ 视频基础协变量 |
| `price_band` | 价格带 | cat | xlsx「产品价格区间」清洗 | 21 档，如 `89-119`、`149` | 100% | ⚠️ 仅描述用 |
| `price_mid` | 价格区间中值（元） | num | 由 `price_band` 取中值 | 75–200，中位 140.5 | 100% | ✅ E 批为独立 SKU 价 |
| `exposure_xlsx` | 短视频当日曝光量 | num | xlsx「短视频当日曝光量」 | 1–994.9 万；6 条 <1000（异常） | 100% | ⚠️ 流量能力协变量，非直播曝光 |
| `live_views_xlsx` | 所关联直播观看人次 | num | xlsx「所关联直播观看人次」 | 6630–298.6 万；B15 与截图串行 | 100% | ⚠️ 规模协变量 |
| `sales_xlsx_mid` | 直播销量区间中值 | num | xlsx「直播销量」取中值 | A/C/D/E 为件数；**B 批实为销售额** | 100% | ⚠️ B 批不可当件数用 |
| `sales_xlsx_unit` | 销量列原始单位 | cat | xlsx 原始值 | 万/千/件 | 77.8% | ⚠️ 清洗参考 |
| `rpm_xlsx` | RPM | num | xlsx「RPM」 | 0–22000；E 批 30.5–464.5 | 100% | ❌ 非 GPM，不作 Y（见 §5） |
| `xlsx_pen_raw` | xlsx「所关联直播短视频穿透率」原值 | num | xlsx 主表 | 0–0.557；**跨批口径混用** | 100% | ❌ 不可直接作 Y |
| `metric_type` | 原列口径审计标签 | cat | data-eng + 视觉复核 | 视频占比/平台穿透率/付费占比/feed占比/未知(各分支) | 100% | ✅ 口径解释 |
| `metric_confidence` | 原列口径置信度 | cat | data-eng | high/med/low | 100% | ✅ 口径解释 |
| `y_share` | **主目标：短视频引流占比** | num | 见 `y_share_source` | 0.1368–0.557（L1 17 条）/0.041–0.492（A 弱标签） | 63.0% | ✅ 目标变量（分级使用） |
| `y_share_source` | Y 取值来源 | cat | 定案表 | `xlsx_E_verified`/`screenshot_video_badge`/`xlsx_unverified` | 63.0% | ✅ 溯源 |
| `y_share_conf` | Y 置信度 | cat | 定案表 | high/medium/low | 63.0% | ✅ 分级 |
| `target_status` | 目标变量分级 | cat | 定案规则 | `L1_主目标`(17)/`L2_弱标签(A)`(12)/`L3_弱标签(C)`(5)/`EXCLUDED`(20) | 100% | ✅ 建模分层 |
| `is_L1` | 主拟合样本标记 | int | 定案 | 1=进入主拟合；0=否 | 100% | ✅ |
| `is_weak_label` | 弱标签标记 | int | 定案 | 1=A/C 弱标签；0=否 | 100% | ✅ |
| `exclude_reason` | 剔除/降级原因 | text | 定案 | B=平台穿透率；D35-42=付费/feed；25=对标错配 | 37.0% | ✅ |
| `platform_pen` | 平台穿透率（直播间承接效率） | num | 截图/核验 sheet | 0–0.1544；E 批 3.1%–13.2% | 66.7% | ✅ 辅助协变量（非 Y） |
| `paid_ratio` | 付费占比 | num | E 批来源与核验 sheet | 6.7%–33.7%，均值 23.7% | 22.2% | ⚠️ 仅 E 批，混杂协变量 |
| `baseline_views` | 直播观看人次基线 | num | 截图优先、缺失回退 xlsx | 6630–298.6 万 | 100% | ⚠️ 规模协变量 |
| `traffic_proxy` | 引流观看 proxy = `baseline_views × y_share` | num | 派生 | 2655–112488（L1 17 条） | 63.0% | ⚠️ 规模输出用，非训练 Y |
| `live_sales_shot` | 截图直播销售额 | num | B/D 截图 | 区间中值 | 44.4% | ⚠️ 成交参考 |
| `live_units_shot` | 截图直播销量 | num | B/D 截图 | 区间中值 | 44.4% | ⚠️ 成交参考 |
| `live_exp_shot` | 截图直播间曝光量 | num | B/D 截图 | 3.7 万–223 万 | 66.7% | ⚠️ 与 `exposure_xlsx` 不同指标 |
| `badge` | 列表页流量来源胶囊标签 | cat | B/D 截图 | 视频/付费/feed | 38.9% | ✅ 口径证据 |
| `badge_value` | 胶囊百分比 | num | B/D 截图 | 0.264–0.516 | 16.7% | ✅ 口径证据 |
| `video_share_shot` | 截图视频胶囊占比 | num | B/D 截图 | 0.338–0.557 | 31.5% | ✅ Y 的原始证据 |
| `video_sales_inc` | 视频引导直播销量增量 | num | D 列表页 | 55–1938 | 22.2% | ⚠️ 仅 D 4 条 |
| `video_sales_amt_inc` | 视频引导直播销售额增量 | num | D 列表页 | 3268–189340 | 22.2% | ⚠️ 仅 D 4 条 |
| `e_group` | E 批人工分组 | cat | E 批来源与核验 | 高/中/低（各 n=4，按视频占比分层） | 22.2% | ✅ 金标 |
| `e_live_account` | E 批直播账号 | cat | E 批来源与核验 | 5 个账号（见 §4 集中度） | 22.2% | ✅ 混杂维度 |
| `live_date` | 直播日期 | date | E 批 xlsx | 2026-10-04 至 2026-10-30 | 22.2% | ✅ 时效参考 |
| `usability_grade` | 样本可用性分级 | cat | data-eng `master_videos.csv` | A(26)/B(26)/C(2)；建议权重 1.0/0.4/0.0 | 100% | ✅ 采样权重/稳健性参考 |
| `has_txt` | 是否有所用口播文案 | int | 文件盘点 | 1=有（19、21 无原文） | 100% | ✅ 文本编码覆盖 |
| `has_frame_zip` | 是否有关键帧 zip | int | 文件盘点 | 1=有；25–30 无 zip | 100% | ✅ 画面编码覆盖 |
| `n_png` | 数据截图数 | int | 文件盘点 | B 批 2 张/条；D 批 2–3 张/条 | 100% | ✅ |
| `n_jpg` | 关键帧 jpg 数 | int | 文件盘点 | 仅 25 号 17 张（视频拆解） | 100% | ✅ |
| `data_flags` | 数据问题标记 | text | data-eng | 分号分隔，如 `sales_col_is_live_gmv` | 59.3% | ✅ 质控 |
| `row_note` | 行级备注 | text | 本表生成 | 口径/异常/品类修正说明 | 46.3% | ✅ 阅读辅助 |

## 2. `metric_type` 口径枚举（重要）

| 枚举值 | n | 含义 | 处理 |
|---|---|---|---|
| `视频占比` | 15 | 原列=视频引流占比（E12 + D31/33/34） | ✅ 可用作 Y（E 批 `high`，D 批 `high`） |
| `未知(疑视频占比)` | 12 | A 批，无截图，量级与视频占比相符 | ⚠️ L2 弱标签，仅一致性检验 |
| `平台穿透率` | 12 | B 批，直播间承接指标 | ❌ 改作辅助 `platform_pen`；B15 例外（截图视频胶囊 33.8%） |
| `付费占比` | 7 | D35–38、40–42，胶囊为付费来源占比 | ❌ 剔除出 Y，可作投放协变量（仅 8 条） |
| `feed占比` | 1 | D39，胶囊为 feed 来源占比 | ❌ 剔除（feed 是否≈视频推荐引流待核） |
| `未知` | 6 | C26–30 + D32 | ⚠️ C 为 L3 弱标签；D32 用截图 51.6% 覆盖后进 L1 |
| `未知(同品牌对标参考)` | 1 | 25 号（面膜，对标参考非本视频） | ❌ 剔除 |

## 3. 目标变量分级（与 `target_definition_v0.2.md` 对齐）

| 级别 | 定义 | n | 样本 | 用途 |
|---|---|---|---|---|
| **L1 高置信** | 平台「短视频引流占比」，有截图/文档直证 | **17** | E 43–54；D 31、32、33、34；B 15 | **主拟合 + LOOCV + 金标校验** |
| L2 中置信 | 同一列但无截图直证，量级支持 | 12 | A 1–12 | 弱标签外部一致性检验（预期 rho>0.3 才支持其口径） |
| L3 低置信 | 同一列但无截图，两种口径都可能 | 5 | C 26–30 | 仅作敏感性，不进主拟合 |
| EXCLUDED | 口径失效/标的错配 | 20 | B 13、14、16–24（11）；D 35–42（8）；25（1） | 不参与 Y；B 其余可作 `platform_pen` 分析 |

> D32 说明：xlsx 0.439 与截图视频胶囊 51.6%、平台穿透率 8.37% 均不符，按「有可见视频口径证据优先」原则采用 51.6%。
> 选择偏差提示：列表胶囊每行只显示一个「最大来源」，L1 中 D/B 5 条天然是视频占比偏高的场次（条件分布，非总体均值）。

## 4. 数据质量与已知冲突（使用前必读）

| # | 问题 | 影响字段 | 处理 |
|---|---|---|---|
| 1 | xlsx 目标列跨批混名 | `xlsx_pen_raw` / `y_share` | 只用 `y_share` + `target_status` 分级 |
| 2 | B 批「直播销量」实为「直播销售额」 | `sales_xlsx_mid`（B 批） | B 批该列不参与建模（12/12 截图核对） |
| 3 | B15 观看人次串行（xlsx 22.2 万 vs 截图 9.1 万） | `live_views_xlsx` / `baseline_views` | `baseline_views` 用截图 9.1 万 |
| 4 | 40 号直播销量差 10 倍 | `live_units_shot` | 标记人工复核，不参与统计 |
| 5 | xlsx 曝光≠直播曝光 | `exposure_xlsx` vs `live_exp_shot` | 严禁互换；建模只用 `exposure_xlsx`（视频曝光） |
| 6 | 6 条短视频曝光 <1000（16、17、24、39、47、51） | `exposure_xlsx` | 标 `data_flags`；敏感性分析时剔除 |
| 7 | RPM 非 GPM | `rpm_xlsx` | 不作 Y；仅描述直播场次效率 |
| 8 | 品类字段不可靠（34 唇蜜、31 气垫、36/37 粉饼、41 水乳、42 遮瑕膏、25 面膜） | `category_raw` | 用 `category_checked` |
| 9 | `master_videos.csv` 的 E 批附加列（`e_group`/`e_platform_penetration`/`e_paid_ratio`）未回填，全为 NaN | 上游表 | 本表已从 `target_table.csv` / 原 xlsx `来源与核验` 补全；以本表为准 |
| 10 | `master_videos.csv` 对 D32 `target_valid=0`，与 `target_v2.csv` 的 L1 定案冲突 | 上游表 | 以 `target_v2.csv`/本表 `is_L1=1` 为准（采用截图 51.6%） |
| 11 | 价格带字符串异常（33 号 `100--150`） | `price_band` | 已按区间解析为 100–150 |
| 12 | 品牌写法不统一（IORE vs IORE瑷亦；蜜思婷 vs 蜜丝婷；珀澜 vs 珀兰娜） | `brand` | 聚合前需合并 |
| 13 | E 批 `e_group` 与 Y 同源（分组依据=视频占比），存在标签泄漏风险 | `e_group` | 只可作标签/校验，禁止进特征 |
| 14 | data-eng `data_quality_report.md` v1.0 的目标口径章节（`target_valid=1` 共 32 条、严格档 15 条）写于 Lead 定稿前，与本表 L1=17 条（含 D32 截图 51.6%、B15 截图 33.8%）不一致 | 上游报告 | 以 Lead 定稿 `target_definition_v0.2` 与本表 `target_status` 为准；建议 Lead 统一上游表述 |

## 5. RPM 口径证据（为何不作为 Y）

E 批（n=12，销量为件数区间、价格为独立 SKU 价）：
- 若按 **GPM** 理解：隐含 GMV = RPM × 观看人次/1000 = 0.05–4.2 万元；
- 按 **销量中值 × 价格中值** 估算 GMV = 5.1–55.9 万元，两者相差 **5–111 倍（中位约 36 倍）**；
- 若按考古加「**分钟产出**」理解：反推直播时长 4.2–32.0 小时（中位 19.5 小时），与品牌自播/达人专场时长量级吻合。
→ 结论：`rpm_xlsx` 是直播场次级「分钟产出」，不是千次观看成交额，不能当导购短视频 Y；E 批分组中高视频占比组的 RPM 反而最低（中位 80 vs 中组 245 vs 低组 200），因其场次规模/账号体量更大。

## 6. 字段白名单（Phase B 建模建议）

- **允许进入特征矩阵**：`duration_s`、`category_checked`、`price_mid`、`batch`（分层/固定效应）、以及 Phase A 的文本/画面编码特征（`work/coding/text/`、`work/coding/visual/`）。
- **只作协变量/敏感性**：`exposure_xlsx`、`baseline_views`、`platform_pen`、`paid_ratio`（仅 E 批）、`rpm_xlsx`。
- **禁止作为特征**：`y_share`、`xlsx_pen_raw`、`metric_type`、`badge*`、`video_share_shot`（标签泄漏）；`live_sales*`、`video_sales_*`（结果变量）。
- **仅作分层/校验**：`e_group`（金标）、`usability_grade`（采样权重参考）。

## 7. 复现与版本

- 生成脚本：`deliverables/data/build_master_dataset.py`（读 master_videos + target_v2 + target_table + media_meta + 原始 xlsx；输出 `master_dataset.csv` 与统计快照 `statistics_snapshot.txt`）。
- 图表脚本：`deliverables/figures/make_figures.py`（图 1–5，读 `master_dataset.csv`）。
- 版本：v1.0（2026-11-06，report-writer）。上游变更（如文本/画面编码落地、data-eng 报告修订）后需同步更新本字典。
- **Phase A 特征资产（已落盘，字段说明待 Phase B 建模时并入本字典）**：`work/coding/text/text_features.csv`（54×45，四阶段切分+语义字段）、`work/coding/visual/visual_features_a.csv`（1–27）+ `visual_features_b.csv`（28–54）（合计 54×38，画面语义+证据帧）；自动画面指标 `work/dataset/auto_visual_metrics.csv`（54×6 窗口）与宽表 54×71。
- 上游质量报告：`work/dataset/data_quality_report.md`（覆盖矩阵 54/54、76 条异常/52 样本、分级与权重、批次口径差异表）。
