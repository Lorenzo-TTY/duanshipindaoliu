# -*- coding: utf-8 -*-"""构建 05_汇报PPT v2.1（16:9，27 页：v1 审计 + v2 多因子/分类/拆解/演示视频 + Round3 产品页）运行: python build_ppt.py输出: deliverables/05_汇报PPT.pptx"""
import os
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.oxml.ns import qn
from PIL import Image
ROOT = r'I:\bid\dataanalysis'
FIG = rf'{ROOT}\deliverables\figures'
REPORT_B = rf'{ROOT}\report_B\图片和附件'
OUT = os.environ.get('PPT_OUT') or rf'{ROOT}\deliverables\05_汇报PPT.pptx'
# ---------------- palette ----------------
NAVY = RGBColor(0x1F, 0x3A, 0x5F)
NAVY_DARK = RGBColor(0x14, 0x2A, 0x45)
TEAL = RGBColor(0x2A, 0x9D, 0x8F)
ORANGE = RGBColor(0xE7, 0x6F, 0x51)
LIGHT = RGBColor(0xF4, 0xF7, 0xFA)
LIGHT2 = RGBColor(0xE6, 0xEE, 0xF4)
GRAY = RGBColor(0x5B, 0x67, 0x70)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
DARK = RGBColor(0x1A, 0x1A, 0x1A)
FONT = 'Microsoft YaHei'
prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
_page = {'n': 0}
def set_run(run, size, bold=False, color=DARK, font=FONT):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = font
    rPr = run._r.get_or_add_rPr()
    for tag in ('a:ea', 'a:cs'):
        el = rPr.find(qn(tag))
        if el is None:
            el = rPr.makeelement(qn(tag), {})
            rPr.append(el)
        el.set('typeface', font)
def add_text(slide, l, t, w, h, text, size=14, bold=False, color=DARK,
             align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line_spacing=1.15):
    box = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.02)
    tf.margin_top = tf.margin_bottom = Inches(0.01)
    tf.vertical_anchor = anchor
    lines = text.split('\n')
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        r = p.add_run()
        r.text = line
        set_run(r, size, bold, color)
    return box
def add_bullets(slide, l, t, w, h, items, size=16, color=DARK, gap=6, bullet_color=TEAL):
    box = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.02)
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        p.line_spacing = 1.18
        bullet = p.add_run()
        bullet.text = '▍ '
        set_run(bullet, size, True, bullet_color)
        r = p.add_run()
        r.text = item
        set_run(r, size, False, color)
    return box
def add_footer(slide, page_no, source=None):
    if source:
        add_text(slide, 0.55, 7.12, 8.6, 0.26, source, 12, False, GRAY)
    add_text(slide, 11.9, 7.10, 0.9, 0.28, f'{page_no:02d}', 12, True, GRAY, PP_ALIGN.RIGHT)
def add_header(slide, kicker, title, tag=None):
    # top accent bar
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, Inches(0.10))
    bar.fill.solid(); bar.fill.fore_color.rgb = NAVY
    bar.line.fill.background()
    add_text(slide, 0.55, 0.34, 11.0, 0.32, kicker, 12, True, ORANGE)
    add_text(slide, 0.55, 0.66, 12.2, 0.78, title, 25, True, NAVY)
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.58), Inches(1.47), Inches(1.1), Inches(0.045))
    line.fill.solid(); line.fill.fore_color.rgb = TEAL
    line.line.fill.background()
    if tag:
        badge = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(10.9), Inches(0.42), Inches(1.85), Inches(0.36))
        badge.fill.solid(); badge.fill.fore_color.rgb = ORANGE
        badge.line.fill.background()
        tf = badge.text_frame; tf.word_wrap = False
        tf.margin_left = tf.margin_right = Inches(0.04)
        p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
        r = p.add_run(); r.text = tag; set_run(r, 12, True, WHITE)
def new_slide():
    s = prs.slides.add_slide(prs.slide_layouts[6])
    _page['n'] += 1
    return s
def add_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text
def add_cards(slide, items, top=5.55, height=1.35, left=0.55, total_width=12.23, gap=0.18):
    n = len(items)
    w = (total_width - gap * (n - 1)) / n
    for i, (num, label) in enumerate(items):
        x = left + i * (w + gap)
        card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(top), Inches(w), Inches(height))
        card.fill.solid(); card.fill.fore_color.rgb = LIGHT
        card.line.color.rgb = LIGHT2
        card.line.width = Pt(1.2)
        tb = card.text_frame; tb.word_wrap = True
        tb.margin_top = Inches(0.10); tb.margin_bottom = Inches(0.05)
        p = tb.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
        r = p.add_run(); r.text = num; set_run(r, 26, True, NAVY)
        p2 = tb.add_paragraph(); p2.alignment = PP_ALIGN.CENTER
        r2 = p2.add_run(); r2.text = label; set_run(r2, 12, False, GRAY)
def add_table(slide, rows, left, top, width, col_ratios=None, font_size=12,
              row_height=0.36, header_fill=NAVY, first_col_bold=False):
    nrows, ncols = len(rows), len(rows[0])
    total_h = row_height * nrows
    shape = slide.shapes.add_table(nrows, ncols, Inches(left), Inches(top), Inches(width), Inches(total_h))
    table = shape.table
    if col_ratios:
        s = sum(col_ratios)
        for j, ratio in enumerate(col_ratios):
            table.columns[j].width = Emu(int(Inches(width) * ratio / s))
    for i, row in enumerate(rows):
        table.rows[i].height = Inches(row_height)
        for j, val in enumerate(row):
            cell = table.cell(i, j)
            cell.margin_left = cell.margin_right = Inches(0.06)
            cell.margin_top = cell.margin_bottom = Inches(0.02)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.LEFT
            r = p.add_run(); r.text = str(val)
            if i == 0:
                set_run(r, font_size, True, WHITE)
                cell.fill.solid(); cell.fill.fore_color.rgb = header_fill
            else:
                set_run(r, font_size, bool(first_col_bold and j == 0), DARK)
                cell.fill.solid()
                cell.fill.fore_color.rgb = LIGHT if i % 2 == 1 else WHITE
    return shape
def add_picture_fit(slide, path, left, top, width, height):
    w, h = Image.open(path).size
    scale = min(width / w, height / h)
    dw, dh = w * scale, h * scale
    l = left + (width - dw) / 2
    t = top + (height - dh) / 2
    slide.shapes.add_picture(path, Inches(l), Inches(t), Inches(dw), Inches(dh))
def add_callout(slide, l, t, w, h, text, fill=RGBColor(0xFD, 0xF1, 0xEC), color=DARK, size=14):
    box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(l), Inches(t), Inches(w), Inches(h))
    box.fill.solid(); box.fill.fore_color.rgb = fill
    box.line.color.rgb = ORANGE; box.line.width = Pt(1.2)
    tf = box.text_frame; tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.14)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.LEFT; p.line_spacing = 1.15
    r = p.add_run(); r.text = text; set_run(r, size, False, color)
# =========================================================== S1 封面
s = new_slide()
bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
bg.fill.solid(); bg.fill.fore_color.rgb = NAVY_DARK; bg.line.fill.background()
# decorative bars
for i, (x, y, w, h, c) in enumerate([
        (0.9, 1.55, 0.16, 2.9, TEAL), (1.25, 1.55, 0.06, 2.9, ORANGE),
        (9.8, 4.9, 2.7, 0.06, TEAL), (10.6, 5.15, 1.9, 0.06, ORANGE)]):
    bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    bar.fill.solid(); bar.fill.fore_color.rgb = c; bar.line.fill.background()
add_text(s, 1.65, 1.6, 10.5, 0.4, '抖音导流短视频量化项目 · Round2 模型 + Round3–8 产品演进 + Round8 v3.2', 14, True, TEAL)
add_text(s, 1.62, 2.05, 10.8, 1.0, '从"流量"到"导流"', 48, True, WHITE)
add_text(s, 1.65, 3.12, 10.6, 0.9,
         '数据审计 × 多因子量化模型 × Agent Skill v2.0.0-frozen × 客户版导流短视频工作台', 20, False, LIGHT2)
add_text(s, 1.65, 4.35, 10.2, 0.4, '一次讲清：口径怎么统一 · 多因子怎么测 · 产品怎么落地 · 模型怎么可信', 14, False, RGBColor(0xB8, 0xC7, 0xD8))
add_text(s, 1.65, 5.55, 10.8, 0.4, 'Agent Team  ｜  2026-11-06  ｜  Skill v2.0.0-frozen（18/18 eval、48/48 单测）｜ 产品 LIVEFLOW Quant Studio v3.2.0（本地原型）', 12, False, RGBColor(0x9F, 0xB0, 0xC4))
add_footer(s, 1)
add_notes(s, '开场：本轮汇报四件事——① 数据审计（口径校准）② 多因子导流效果模型（指标→4维→三层权重→DEI）③ 内容分类差异化权重与 Agent Skill v2.0.0-frozen ④ Round3 可视化交互产品（工作台/视频分析/案例库/模型口径/AI 助手/技能评测，内置模型与 skill、DeepSeek 适配与离线降级）。\n本次 28 页，v1 审计结论保留；v2 新增拆解/分类/多因子 DEI 与演示视频；Round3 新增 3 页产品内容。\n诚实前提：DEI 权重已冻结（2.0.0-frozen），但样例含内容代理（calibration_status=provisional），不承诺成交/ROI；产品为本地原型非 SaaS。\n')
# =========================================================== S2 摘要
s = new_slide()
add_header(s, 'EXECUTIVE SUMMARY', '执行摘要：先把尺子校准，再谈规律')
add_bullets(s, 0.55, 1.62, 12.2, 3.9, [
    '口径是最大风险：xlsx 同名列在不同批次实为 3 种指标——平台穿透率 / 视频引流占比 / 付费·feed 占比；主目标 L1=17 条（E12 + D31–34 + B15）。',
    '曝光 ≠ 导流（ρ=−0.025，p=0.93）、时长无关（ρ=+0.114）；平台穿透率与份额"构念相反"（L1 ρ=−0.762，E 批 −0.867），付费投放是未控混杂（r=+0.769）。',
    'v2 多因子模型：I1–I9 → 4 个效果维度（份额/效率/规模承接/流量能力）→ 三层权重 → DEI（2.0.0-frozen）；E 批人工三档 pairwise 85.4%，但去份额后仅 37.5%——一致性主要来自份额成分。',
    'v2 分类差异化：K1 18 / K2 21 / K3 4 / K4 6 / K5 3 / K6 2；双标签实际 24/54（44.4%），K1/K2 双强 21 条（38.9%）触发；类内权重 vs 全局 τ≈0.917–0.926、E 三档 Δ 不显著。',
    'Skill v2.0.0-frozen：拆解 + 分类 + 多因子 DEI；18/18 eval、48/48 单测、v1 54 条对拍 1.00、DEI 对拍 max|Δ|=0.0063。',
    '诚实边界：DEI 是测量非成交预测、跨批需校准（D ρ=0、C ρ=−0.80）、K3–K6 仅先验、样例含内容代理（provisional）。',], size=13.5, gap=6)
add_cards(s, [('54', '样本 / 5 批次'), ('17', 'L1 高置信样本'),
              ('4×9', '效果维度 × 指标'), ('85.4%', 'DEI E 三档 pairwise')], top=5.78, height=1.12)
add_footer(s, 2, '来源：01/02/03 报告 v2；model_spec_v2.json')
add_notes(s, '六条结论：口径混用 3 指标；L1=17；曝光/时长无关；穿透率与份额构念相反、付费混杂；v2 多因子 DEI（85.4% 但含份额成分，去份额 37.5%）；v2 分类差异化（先验主导，不显著）。\n诚实边界必须讲：DEI 是测量非成交预测、样例含代理 provisional、跨批校准、K3–K6 仅先验。\n')
# =========================================================== S3 背景
s = new_slide()
add_header(s, 'BACKGROUND', '业务背景：为什么"有流量"不等于"能导流"')
add_bullets(s, 0.55, 1.72, 7.6, 4.2, [
    '客户已有能力：商品卡出图工具、直播复盘/诊断工具；新产品 LIVEFLOW Beauty 聚焦案例库 / 视频评价 / 脚本生成。',
    '核心难题：内容型短视频看播放、完播、涨粉；导流型短视频看"多少人被送进直播间、人群是否精准"。',
    '前作（B 组汇报 20261024，n=40）建立了四环节分类学，并警告"曝光分布 ≠ 导流效果排名"，但未统一目标口径。',
    '本次三件事：① 数据审计与口径正名；② 量化评分卡（Phase B）；③ Agent Skill 产品化与品类扩展（Phase C）。',], size=15, gap=10)
add_callout(s, 8.45, 1.85, 4.35, 1.75, '"有流量的短视频 ≠ 好的导流短视频。"\n原有评价逻辑回答"能不能被看见"，\n产品要回答"能不能把人送进直播间"。', size=14)
add_callout(s, 8.45, 3.85, 4.35, 1.55, '本报告不承诺成交额：\n内容只解释"流量结构贡献"，\n成交受货品/价格/投放/主播共同影响。', fill=LIGHT, color=NAVY, size=14)
add_footer(s, 3, '来源：选题2.png；report_B/抖音引流短视频-B组汇报20261024.md')
add_notes(s, '背景页讲两点：客户要什么（导流评价），前作做到哪（分类学+警告，但口径未统一）。\n强调"不承诺成交"的产品边界——这是评审最容易挑战的点，先主动说清。\n')
# =========================================================== S4 前作衔接
s = new_slide()
add_header(s, 'FROM PREVIOUS WORK', '前作继承与本次超越')
add_text(s, 0.55, 1.62, 6.0, 0.32, '前作：四环节结构（较好 n=30 / 一般 n=10）', 13, True, GRAY)
add_picture_fit(s, os.path.join(REPORT_B, 'image 4.png'), 0.5, 1.98, 6.15, 4.1)
add_bullets(s, 6.95, 1.7, 5.85, 4.9, [
    '继承：四环节结构（钩子 → 产品介绍 → CTA 机制 → 引导话术）、钩子/介绍/CTA 分类学、"曝光≠导流"警告。',
    '超越①：口径正名——xlsx 同名列表述有误，同一列实为 3 种指标；主目标改为视频引流占比。',
    '超越②：高置信 L1=17、失效样本清单、RPM 口径纠正；前作 n=40 的强度结论不再直接沿用。',
    '超越③：从"描述性分类"升级为"可回测评分卡 + 可交付 Agent Skill"。',], size=15, gap=8)
add_footer(s, 4, '来源：report_B/图片和附件/image 4.png；deliverables/01_数据审计与洞察报告.md §1.2')
add_notes(s, '前作的四阶段结构图直接复用；但要说明前作局限：n=40、目标口径未统一、没控制曝光与投放。\n本次的三点超越：口径正名、L1=17、量化+Skill 化。\n')
# =========================================================== S5 数据资产
s = new_slide()
add_header(s, 'DATA ASSETS', '数据资产：54 条样本、5 个批次，全部可复算')
add_cards(s, [('54', '导流短视频样本'), ('5', '采集批次 A–E'), ('32', '品牌名（底妆 94.4%）'), ('3,360', '统一 1s 抽帧')], top=1.62, height=1.15)
add_table(s, [
    ['素材类型', '覆盖', '说明'],
    ['效果数据（xlsx）', '54 / 54', '主表 + E 批「来源与核验」sheet（分组/账号/付费占比）'],
    ['原视频（mp4）', '54 / 54', '合计 1005.67 MB；统一抽帧与六帧联系表 54/54'],
    ['口播文案（txt）', '52 / 54', '缺 19、21；E 批为人工核过的时间轴文案'],
    ['关键帧包（zip）', '48 / 54', '25–30 无 zip；8 号损坏已用 mp4 1fps 补齐'],
    ['平台数据截图', '24 / 54（51 张）', 'B 批 24 张 + D 批 27 张，含列表/详情/投放页'],
    ['文本 / 画面特征', '54×45 / 54×38', 'Phase A 编码已完成，可进建模与 Skill'],], 0.55, 3.05, 12.25, col_ratios=[2.1, 1.5, 6.0], font_size=12, row_height=0.4)
add_footer(s, 5, '来源：work/dataset/data_quality_report.md；work/coding；deliverables/figures')
add_notes(s, '一页看懂数据家底：54 条全部有 xlsx/mp4/联系表/抽帧；文案 52、关键帧包 48、截图 51 张。\n强调"可复算"：每个数字都能回溯到原始文件与脚本。\n')
# =========================================================== S6 口径审计1
s = new_slide()
add_header(s, 'METRIC AUDIT · 1/2', '口径审计（1）：三个"长得像"的指标，必须分清')
add_table(s, [
    ['维度', '① 平台穿透率', '② 视频引流占比（视频XX%）', '③ 付费 / feed 占比'],
    ['计算式', '直播观看人次 ÷ 直播曝光量', '短视频引流观看 ÷ 直播总观看', '付费·feed 观看 ÷ 直播总观看'],
    ['回答的问题', '直播间能不能接住曝光', '直播间观众里多少来自短视频', '流量结构里付费/推荐占多少'],
    ['主要驱动', '直播间场景/主播/封面/时段/投放', '短视频内容 + 投放 + 节奏', '投放预算 / 推荐算法'],
    ['本项目用途', '直播间承接协变量（非短视频效果）', '主目标 Y（内容导流力）', '必须控制的混杂变量'],], 0.55, 1.75, 12.25, col_ratios=[1.6, 3.3, 3.6, 3.0], font_size=13, row_height=0.52)
add_callout(s, 0.55, 4.98, 12.25, 1.05, '同一列名 ≠ 同一指标：xlsx 列名「所关联直播短视频穿透率」是采集时自造混名列；逐张截图核对后确认——B 批=穿透率、D 35–42=付费/feed 占比、E 批与 D31–34/B15=视频引流占比。', size=14)
add_text(s, 0.55, 6.25, 12.2, 0.4, '量级对照：E 批平台穿透率 3.1%–13.2%，视频引流占比 13.7%–50.5%（约为 3.9 倍）；两者不是同一把尺子。', 13, False, GRAY)
add_footer(s, 6, '来源：work/research/metric_definitions.md §1；蝉妈妈/考古加/抖音电商罗盘公开口径')
add_notes(s, '这一页是全场最关键的"正名"页。三个指标：穿透率=直播观看/直播曝光；视频XX%=短视频引流观看/直播总观看；付费/feed占比=流量结构。\n口播：如果连指标都混了，后面的模型再漂亮也是错的。量级差约 3.9 倍，不可能混用。\n')
# =========================================================== S7 口径审计2
s = new_slide()
add_header(s, 'METRIC AUDIT · 2/2', '口径审计（2）：逐条证据与可用样本')
add_table(s, [
    ['证据', '结论'],
    ['E 批「来源与核验」sheet', '明写"视频43.5%口径=平台短视频引流占比"，另列平台主穿透率'],
    ['D 31 / 33 / 34 截图', '视频 49.4% / 54.2% / 55.7% ↔ xlsx 精确吻合'],
    ['D 32 截图', 'xlsx 0.439 与截图 51.6% 不符 → Y 取截图 51.6%'],
    ['D 35–42 截图', '胶囊为付费/feed 占比（43.6%、43.2%…feed39.7%），与 xlsx 逐一相等'],
    ['B 13 截图', '穿透率 0% ↔ xlsx 0 → B 批该列=平台穿透率'],], 0.55, 1.72, 6.55, col_ratios=[2.1, 4.4], font_size=12, row_height=0.6)
add_picture_fit(s, os.path.join(FIG, 'fig5_metric_audit_matrix.png'), 7.25, 1.66, 5.55, 3.55)
add_bullets(s, 0.55, 5.15, 12.2, 1.6, [
    '修正后主目标 L1 = 17 条；其余 20 条失效：B 批 11 条（口径为穿透率）、D 35–42 共 8 条（付费/feed）、25 号（同品牌对标、面膜非本视频）。',
    '列表页胶囊每行只显示"最大来源"→ 能取到视频胶囊的场次天然视频占比偏高：这是选择偏差，产品取数必须用详情页/罗盘全量流量结构。',], size=14, gap=6)
add_footer(s, 7, '来源：work/coding/visual/screenshots_data_a/b_merged.csv；work/model/target_definition_v0.2.md')
add_notes(s, '证据链逐条过：E 批 sheet 自述口径、D31/33/34 精确吻合、D32 不符用截图、D35-42 是付费/feed、B13 穿透率 0。\n右侧矩阵一眼看到：54 条里只有 17 条可作主目标。\n最后强调选择偏差：胶囊只显示最大来源，这是为什么 D 批视频占比集中在 49%–56%。\n')
# =========================================================== S8 L1=17
s = new_slide()
add_header(s, 'TARGET DEFINITION', '修正后的目标：L1 高置信 17 条')
add_bullets(s, 0.55, 1.7, 5.9, 3.7, [
    '组成：E 批 43–54（12）+ D 批 31/32/33/34（4）+ B 批 15（1）。',
    'Y 范围 13.68%–55.70%，中位 36.98%（n=17）。',
    '修正：D32 用截图视频 51.6%（xlsx 0.439 来源不明）；B15 用截图视频 33.8%（xlsx 7.17% 是穿透率）。',
    '不进主拟合：B 其余 11 条、D 35–42 共 8 条、25 号；A 批 12 条 / C 26–30 5 条只作弱标签一致性检验。',], size=15, gap=10)
# native chart: L1 Y sorted
l1 = [('34 D 百雀羚', .5570), ('33 D VIVIEN', .5420), ('32 D 方里', .5160), ('46 E IORE', .5054),
      ('31 D 花间颂', .4940), ('45 E 卡姿兰', .4746), ('44 E 卡姿兰', .4587), ('43 E 卡姿兰', .4228),
      ('48 E IORE', .3698), ('50 E IORE', .3397), ('15 B IORE', .3380), ('49 E IORE', .3377),
      ('47 E 嘉利玛', .2082), ('52 E IORE', .1894), ('51 E 嘉利玛', .1770), ('54 E IORE', .1690),
      ('53 E IORE', .1368)]
l1_sorted = sorted(l1, key=lambda x: x[1])
cd = CategoryChartData()
cd.categories = [x[0] for x in l1_sorted]
cd.add_series('视频引流占比', [x[1] for x in l1_sorted])
gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(6.75), Inches(1.62), Inches(6.1), Inches(5.25), cd)
chart = gf.chart
chart.has_legend = False
chart.font.size = Pt(12)
chart.font.name = FONT
plot = chart.plots[0]

plot.gap_width = 45
plot.has_data_labels = True
dl = plot.data_labels
dl.number_format = '0.0%'
dl.number_format_is_linked = False
dl.position = XL_LABEL_POSITION.OUTSIDE_END
dl.font.size = Pt(12)

dl.font.name = FONT
ser = plot.series[0]
ser.format.fill.solid()
ser.format.fill.fore_color.rgb = TEAL
chart.category_axis.tick_labels.font.size = Pt(12)
chart.value_axis.tick_labels.font.size = Pt(12)
chart.value_axis.has_major_gridlines = True
chart.value_axis.major_gridlines.format.line.color.rgb = LIGHT2
chart.value_axis.tick_labels.number_format = '0%'
chart.value_axis.tick_labels.number_format_is_linked = False
chart.value_axis.maximum_scale = 0.62
chart.value_axis.minimum_scale = 0
add_text(s, 6.75, 6.93, 6.1, 0.3, 'L1 17 条：按 Y 降序（34 最高 55.7%，53 最低 13.7%）', 12, False, GRAY)
add_footer(s, 8, '数据：work/model/target_v2.csv（primary_fit=1）；图表为本页原生可编辑图表')
add_notes(s, '解释 L1 的构成与修正点：D32 的 xlsx 值站不住，用截图 51.6%；B15 的 xlsx 是穿透率，用截图视频 33.8%。\n注意右侧图是"条件分布"，不是总体分布——用于展示量级与排序，不用于跨场次比较。\nA/C 批只做弱标签一致性检验，不进主拟合。\n')
# =========================================================== S9 洞察1
s = new_slide()
add_header(s, 'INSIGHT 1', '洞察一：曝光 ≠ 导流，方向还不稳定')
add_picture_fit(s, os.path.join(FIG, 'fig2_exposure_duration_vs_share.png'), 0.55, 1.62, 12.2, 3.55)
add_cards(s, [('−0.025', 'ρ（曝光 × Y，L1 n=17，p=0.93）'), ('+0.114', 'ρ（时长 × Y，L1，p=0.66）'),
              ('+0.091', 'ρ（曝光 × Y，E 批 n=12）'), ('+0.040', 'ρ（时长 × Y，全 54 条）')], top=5.35, height=1.2)
add_text(s, 0.55, 6.68, 12.2, 0.35, '结论：曝光只作"流量能力"协变量，不进 Y；时长不作评分维度，只约束信息容量——"短平快才导流"与"越长越讲得清"都不成立。', 13, True, NAVY)
add_footer(s, 9, '来源：02 EDA v2；deliverables/figures/fig2；统计口径见 01 报告 §4.1–4.2')
add_notes(s, '两张图并排：曝光从 462 到 84 万，Y 都在 13.7%–55.7% 随机分布；时长从 27s 到 283s，也没有关系。\n这是对前作"曝光分布≠导流效果排名"的定量证实。\n产品含义：曝光单列为流量能力；时长不进评分，只约束信息容量（阶段分配）。\n')
# =========================================================== S10 洞察2
s = new_slide()
add_header(s, 'INSIGHT 2', '洞察二：平台穿透率与视频占比，构念相反')
add_picture_fit(s, os.path.join(FIG, 'ppt_fig4a.png'), 6.7, 1.66, 6.05, 4.4)
add_bullets(s, 0.55, 1.75, 5.9, 4.6, [
    'L1：ρ = −0.762（p=0.0004，n=17）；E 批：Pearson r = −0.83、ρ = −0.87。',
    '高视频占比的是品牌自播大场（穿透率 3%–5%），低视频占比的是小场（穿透率 10%–13%）。',
    '控制付费占比后，偏相关仍为 −0.639：不是纯投放解释。',
    '结论：平台穿透率单独作为"直播间承接能力"输出；把穿透率当短视频效果，就是"把大场稀释当导流差"。',], size=15, gap=10)
add_footer(s, 10, '来源：work/model/eda_target_v2.md；E 批来源与核验 sheet；deliverables/figures/fig4')
add_notes(s, '这张图解释为什么不能用穿透率评价视频：高视频占比的场次是品牌大场，直播曝光巨大、穿透率被稀释。\n控制付费占比后偏相关仍 −0.639，说明不是投放单因解释。\n结论一句话：两个指标构念相反，产品里必须分开展示、分开命名。\n')
# =========================================================== S11 洞察3
s = new_slide()
add_header(s, 'INSIGHT 3', '洞察三：付费投放是必须声明的混杂')
add_picture_fit(s, os.path.join(FIG, 'ppt_fig4b.png'), 6.7, 1.66, 6.05, 4.4)
add_bullets(s, 0.55, 1.75, 5.9, 4.6, [
    'E 批：付费占比 × 视频占比 Pearson r = +0.769、ρ = +0.762（p=0.004，n=12）。',
    '三档付费占比均值：高 28.9% / 中 26.9% / 低 15.4%（高组为低组 1.87 倍）。',
    '第三方口径的"短视频引流"通常含投放 → 高视频占比有一部分可能是买来的。',
    '处理：Phase B 在 E 批内做控制付费占比的敏感性分析；所有内容结论声明"未控投放，可能高估内容贡献"。',], size=15, gap=10)
add_footer(s, 11, '来源：E 批「来源与核验」sheet 付费占比；deliverables/figures/fig4b')
add_notes(s, '付费占比与视频占比正相关 r=0.77，三档均值从低到高是 15.4%→26.9%→28.9%。\n这意味着"高视频占比"里混着投放买来的流量，内容贡献会被高估。\n产品必须把"未控投放"写进免责声明与 metric_scope。\n')
# =========================================================== S12 洞察4
s = new_slide()
add_header(s, 'INSIGHT 4', '洞察四：E 批三档画像——差异真实，但混杂明显')
add_picture_fit(s, os.path.join(FIG, 'ppt_fig3.png'), 7.05, 1.66, 5.7, 4.75)
add_table(s, [
    ['指标（中位/均值）', '高组 n=4', '中组 n=4', '低组 n=4'],
    ['视频引流占比 Y', '46.67%', '33.87%', '17.30%'],
    ['平台穿透率', '3.51%', '8.77%', '11.12%'],
    ['付费占比（均值）', '28.87%', '26.91%', '15.41%'],
    ['RPM（分钟产出）', '80.02', '245.07', '199.65'],
    ['时长 / 曝光', '36.8s / 2.2万', '43.7s / 1.0万', '37.7s / 2.2万'],], 0.55, 1.72, 6.25, col_ratios=[2.2, 1.3, 1.3, 1.3], font_size=12, row_height=0.46)
add_callout(s, 0.55, 4.95, 6.25, 1.45, '混杂必须点破：高组 3/4 是卡姿兰品牌大场，低组 3/4 来自森巴兔/嘉利玛小场——分组混合了"内容差异"与"品牌/账号/场次差异"，只能作为待验证假设。', size=13)
add_footer(s, 12, '来源：E 批人工分组（来源与核验 sheet）；deliverables/figures/fig3；01 报告 §4.5')
add_notes(s, '三档画像：Y 46.67/33.87/17.30，平台穿透 3.51/8.77/11.12，付费 28.87/26.91/15.41，RPM 80/245/200。\n但注意混杂：高组是卡姿兰大场，低组是森巴兔/嘉利玛小场，分组同时混合了品牌与场次差异。\n所以这张表是"画像"，不是"内容结论"；Phase B 必须控制品牌/账号/付费后重检。\n')
# =========================================================== S13(v2) 多因子 DEI
s = new_slide()
add_header(s, 'MULTI-FACTOR DEI', '多因子导流效果模型：指标 → 维度 → 权重 → DEI', tag='v2 核心')
add_bullets(s, 0.55, 1.66, 7.3, 3.6, [
    '9 指标 → 4 维度：D-A 份额（I1/I9）、D-B 效率（I2/I3）、D-C 规模承接（I4/I5/I6/I8）、D-D 流量能力（I7）；指标缺失自动重归一化并标 measured/proxy。',
    '指标层：AHP 先验 + 熵权-CRITIC 客观赋权（共同覆盖≥8 才用客观）；I2 穿透率与份额构念相反 → 总权重硬约束 ≤0.10（实测 0.096）。',
    '维度层：先验 0.40/0.25/0.25/0.10 → 经验贝叶斯校准 0.402/0.267/0.221/0.110（λ=0.32，n 小强收缩）；给出簇 bootstrap 95%CI。',
    '验证（诚实）：E 批人工三档 pairwise 85.4%（高>低/中>低 100%、高>中 56.25%）、相邻 100%（5→3 映射；严格 91.7%）；去份额后仅 37.5% → 一致性主要来自份额，DEI 价值在多因子显性化。',
    '敏感性：±20% OAT τ∈[0.892,0.950]；16 情景 0.751–1.000（中位 0.916）；维度等权最差（0.751）。',], size=13, gap=6)
add_picture_fit(s, os.path.join(FIG, 'v2', 'f03_indicator_weights_dark.png'), 7.9, 1.62, 4.95, 2.75)
add_text(s, 7.9, 4.4, 4.95, 0.28, '图：指标层权重（viz f03，深色版）', 12, False, GRAY)
add_callout(s, 7.9, 4.75, 4.95, 1.75, '为什么不是"更复杂的份额预测"：\nDEI 与金标的一致性主要来自份额成分（去份额 pairwise 37.5%）；\n多因子 DEI 的增量是把效率/规模/承接/流量能力显性化，\n而不是提高份额预测精度。', size=12)
add_cards(s, [('4×9', '维度 × 指标'), ('0.4025', 'DEI 份额权重'), ('85.4%', 'E 三档 pairwise'), ('0.916', 'τ 中位（敏感性）')], top=5.55, height=1.25, left=0.55, total_width=7.3, gap=0.12)
add_footer(s, 13, '来源：model_results_v2.md §2–7；figures/model_v2_indicator_weights.png')
add_notes(s, 'v2 多因子模型一页讲清：9 指标→4 维度→三层权重→DEI（主口径=类别条件化 DEI_class；全局版仅对照）。\n指标层 AHP+熵权/CRITIC，I2 权重被硬约束 ≤0.10；维度层先验+EB 收缩（0.4025/0.2670/0.2209/0.1096）。\n关键诚实点：DEI_class 三档 pairwise 85.4%（高>中仅 56.25%；全局版 83.3%），去掉份额只剩 37.5%——DEI 不是份额预测。\n敏感性：±20% OAT τ 0.892–0.950；纯客观赋权/等权最敏感。\n')
# =========================================================== S14(v2) 分类权重
s = new_slide()
add_header(s, 'TAXONOMY & CLASS WEIGHTS', '内容分类差异化权重：K1–K6 × A/B/C，框架统一、权重按类偏移', tag='v2 新增')
add_bullets(s, 0.55, 1.66, 7.1, 3.9, [
    '两轴分类：内容形态 K1 利益机制 18 / K2 效果证明 21 / K3 教程演示 4 / K4 剧情情绪 6 / K5 真人种草 3 / K6 无口播 2；意图 A 强进房 22 / B 弱进房 19 / C 无导流 13。',
    '双标签：实际 24/54（44.4%）参与打分（含 K4/K5 secondary）；trigger 规则 K1/K2 双强 21 条（38.9%，机制≥2且证明≥2）→ primary 0.7 + secondary 0.3 加权，不再随机硬分。',
    '类内权重：W = normalize(W_global + γ·(class_prior − W_global) + intent_adj)；γ=n/(n+20) 仅 K1/K2 数据校验、K3–K6 先验；偏移上限 ±0.15。',
    '诚实结论：类内 vs 全局 τ≈0.917–0.926；e_tier(FROZEN)=0.0（CI[0,0]）；e_tier_primary(SENSITIVITY)=+2.08pp（CI 含 0，非冻结）→ K1/K2 数据校验、K3–K6 先验，不做个体级强结论。',
    '小类边界：K5 全在 E 批、K6 全在 B 批且无 I1 → 不校准；K6 不进入 DEI 校准；K3/K4 先验。',], size=12.5, gap=5)
add_picture_fit(s, os.path.join(FIG, 'v2', 'f05_class_weights_dark.png'), 7.9, 1.62, 4.95, 2.75)
add_text(s, 7.9, 4.4, 4.95, 0.28, '图：类别层权重矩阵（viz f05，深色版）', 12, False, GRAY)
add_callout(s, 7.9, 4.75, 4.95, 1.75, '分类规范 v2（taxonomy_v2_spec，已落地 2.0.0-frozen）：\nGate 判定 + mixed 双标签 + UNKNOWN + A/B1/B2/C 意图 + K4 更名叙事/情绪型；\n54 条 replay primary 54/54、intent family 54/54（golden 10/10）。', size=12)
add_footer(s, 14, '来源：taxonomy_validation.md / taxonomy_v2_spec.md；02 报告 §5/§8')
add_notes(s, '分类页讲三件事：分布（K1 18/K2 21 占 72.2%）、双标签（实际 24/54=44.4%；trigger K1/K2 双强 21 条=38.9%）、类内权重（γ 仅 K1/K2 校准）。\n关键诚实：类内 vs 全局 τ≈0.917–0.926；e_tier(FROZEN)=0.0、e_tier_primary(SENSITIVITY)=+2.08pp（后者非冻结）——先验主导，不能宣称"类内权重更好"。\n小类：K5 全在 E、K6 全在 B 且无 I1，不校准。\n')
# =========================================================== S13 量化模型
s = new_slide()
add_header(s, 'V1 SCORECARD · COMPAT', '内容导流力评分卡（v1，兼容模式）：0.80 钩子 + 0.20 画面', tag='v1.0-frozen')
add_bullets(s, 0.55, 1.66, 7.05, 3.6, [
    '总分 = 0.80 × 钩子力 + 0.20 × 画面说服力：0 自由参数、全正方向、rubric 绝对锚点（可移植、可复现）。',
    '8 个维度全部算分，但只有 2 维进总分：痛点/证明/机制/CTA/结构在本样本方向反常或未过证据门槛 → 仅作"诊断分"（权重 0），避免噪声稀释信号。',
    '证据分级门槛：5 个口径中≥4 方向一致 + 至少 1 处 p<0.10 → A_strong / B_moderate 进总分；29 个注册特征全部公开报告（含不显著者）。',
    '分档（E 批金标一次性校准）：S≥80.3 / A≥73.2 / B≥67.4 / C≥64.7 / D<64.7；A/B 与 C/D 边界较可靠，B/C 边界因中/低难分而可靠性低。',], size=13.5, gap=7)
add_picture_fit(s, os.path.join(FIG, 'model_fig4_tier_validation.png'), 7.75, 1.66, 5.05, 3.05)
add_text(s, 7.75, 4.72, 5.05, 0.3, 'E 批 12 条金标 vs 模型分档：pairwise 79.2%（高>中 94%、高>低 88%、中>低 56%）', 12, False, GRAY)
add_callout(s, 0.55, 5.22, 6.95, 1.55, '关键方法学结论：按理论先验 7 维直接加权 → ρ_L1=−0.11、三档 pairwise 47.9%；"证据分层 + 未过门槛维度只做诊断"是模型有效的关键，不是把负系数写成扣分规则。', size=13)
add_callout(s, 7.75, 5.22, 5.05, 1.55, '诚实边界：L1 ρ=0.536（p=0.030，簇 CI[−0.18,+0.86]）；E ρ=0.663（p=0.019）；控制付费后偏ρ=0.41(ns)；跨批 D4 ρ=0、B15 失败 → 仅适用 E 批同口径场次。', fill=LIGHT, color=NAVY, size=13)
add_footer(s, 13, '来源：work/model/modeler/model_results.md §2–4；deliverables/figures/model_fig4_tier_validation.png')
add_notes(s, 'v1 两维评分卡保留为 engine=v1 兼容模式与份额基线：0.80 钩子 + 0.20 画面、0 自由参数；8 维全部算分但 5 维仅诊断。\n验证：L1 ρ=0.536、E 三档 79.2%（中/低 56.2%）、54 条对拍 1.00。\nv2 不是替代它，而是增加多因子效果测量；v1 仍是份额侧最简洁可预测基线（L1 0.536 vs v2 predicted_share 0.494）。\n')
# =========================================================== S14 好视频画像
s = new_slide()
add_header(s, 'PLAYBOOK', '好视频画像与分阶段优化（v1.0 证据分级）', tag='画像 n=4 vs 4')
add_bullets(s, 0.55, 1.66, 7.35, 4.15, [
    '强信号·钩子强度：高组均值 2.50 vs 低组 1.50（Cliff\'s δ=0.75，p=0.086）；E 批 ρ=+0.63、同账号 IORE 内 ρ=+0.78——但控制付费后偏ρ=0.41(ns)，不能声称因果。',
    '画像特征·"进直播间"视觉线索：高组 75% vs 低组 0%（p=0.060，Cliff\'s δ=0.75）——好视频更常在画面里给出直播入口/引导元素。',
    '反常观察（只列事实，不写负向规则）：CTA 强度高组反而更低（1.50 vs 2.00）；证明力/演示不区分高低组；结构完整度在同账号内与 Y 负相关（ρ=−0.80）。',
    '明确 null：时长（L1 ρ=+0.11）、曝光（ρ=−0.03）与导流占比无关；中/低两档在当前特征下几乎不可分。',], size=13.5, gap=7)
add_picture_fit(s, os.path.join(FIG, 'model_fig1_weights.png'), 8.0, 1.66, 4.8, 2.95)
add_text(s, 8.0, 4.66, 4.8, 0.3, '图：理论先验 7 维 vs 证据分级后最终权重（来源 model_results §2）', 12, False, GRAY)
add_callout(s, 8.0, 5.12, 4.8, 1.62, '可执行建议（8–12 条，见 02 报告 §8）：\n① 优先重做前 3 秒钩子（具体人群+痛点/利益）\n② 首帧换成产品特写/效果对比\n③ 画面加入直播间入口与引导元素\n④ C/D 档建议整体重构，不建议直接投放', size=12.5)
add_footer(s, 14, '来源：work/model/modeler/model_results.md §8；deliverables/figures/model_fig1_weights.png')
add_notes(s, '好视频画像三件事：① 钩子强度是唯一跨口径稳健信号（但控制付费后不显著，不能因果化）；② "进直播间"视觉线索在高组 75% vs 低组 0%；③ CTA/证明/结构在本样本反常或无关，只列事实不写负规则。\n明确 null：时长与曝光都无关——不要把它们当质量指标。\n')
# =========================================================== S17 视频拆解能力
s = new_slide()
add_header(s, 'VIDEO DECOMPOSE', '视频拆解能力：从 mp4 到镜头/阶段/视觉统计', tag='v2 新增')
steps_d = ['输入 mp4\n(+时间轴文案)', '抽帧\n1fps / ≤300帧', '场景检测\nffmpeg scene', '四阶段对齐\nS1→S4', 'decomposition.json\n+ 语义模板']
for i, txt in enumerate(steps_d):
    x = 0.55 + i * 2.44
    box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(1.85), Inches(2.2), Inches(1.0))
    box.fill.solid(); box.fill.fore_color.rgb = LIGHT2 if i % 2 == 0 else LIGHT
    box.line.color.rgb = TEAL; box.line.width = Pt(1.2)
    tf = box.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = txt; set_run(r, 12.5, True, NAVY)
    if i < len(steps_d) - 1:
        arr = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + 2.22), Inches(2.28), Inches(0.2), Inches(0.18))
        arr.fill.solid(); arr.fill.fore_color.rgb = ORANGE; arr.line.fill.background()
add_bullets(s, 0.55, 3.15, 6.6, 3.4, [
    '真实验证：fid 43（33.7s）→ 34 帧 / 12 镜头 / 6 分段（四阶段齐）；fid 31（29.05s）→ 29 帧 / 15 镜头 / 5 分段。',
    '输出：shots[]（时间/关键帧/亮度/色彩/清晰度/切换率/肤色/近景代理）、segments/stage_timeline、stage_stats、visual_stats、keyframes[]。',
    '鲁棒性：场景检测无结果自动回退帧差法；无 ffmpeg → FFMPEG_NOT_FOUND + 三候选路径；无文案 → no_transcript=true、语义由 agent 按模板填。',
    '用途：拆解结果作为分类/评分的输入，并为建议提供时间轴证据（阶段级证据帧）。',], size=13, gap=7)
add_callout(s, 7.5, 3.2, 5.3, 3.2, 'decomposition.json 结构\nmeta：时长/分辨率/scene 阈值\nshots[]：镜头 + 画面统计\nsegments[]：四阶段（S1 钩子/S2 产品介绍/S3 CTA/S4 引导）\nstage_timeline / stage_stats：阶段占比\nvisual_stats：overall + per_shot\nkeyframes[]：关键帧路径（≤12）', fill=LIGHT, color=NAVY, size=12)
add_footer(s, 17, '来源：VALIDATION_v2.md §1；scripts/decompose_video.py')
add_notes(s, '拆解能力一页：输入 mp4 → 抽帧 → 场景检测（ffmpeg scene，失败回退帧差）→ 四阶段对齐 → decomposition.json + 语义模板。\n真实验证：43 是 34 帧/12 镜头/6 段；31 是 29 帧/15 镜头/5 段。\n输出含镜头统计/阶段占比/关键帧；这是 v2 "先拆解再分类评分"的入口。\n')
# =========================================================== S18 Skill 框架
s = new_slide()
add_header(s, 'AGENT SKILL', 'Agent Skill 产品化：daoliu-quant v2.0.0-frozen')
add_bullets(s, 0.55, 1.62, 7.7, 4.4, [
    '版本：VERSION=2.0.0-frozen（197 files / 1.988MB）；SKILL.md 255 行；16 脚本（13 功能 + 3 内部）；8 references；15 config；8 schema + 5 真实样例。',
    'v2 三项能力：decompose_video（拆解）、classify_video（先分类 K1–K6 × A/B/C）、score --engine v2（多因子 DEI）；保留 engine=v1 兼容（1.0-frozen）。',
    '设计：渐进披露（description → 正文 → references）+ 确定性外置 + 五层 JSON Schema；三层权重全配置化（indicator/dimension/class_weights），代码不写死。',
    '评测：18/18 eval、48/48 单测、分类 golden 10/10、v1 54 条对拍 1.00、DEI 对拍 max|Δ|=0.0063/ρ=1.0；已接入 model_spec_v2 冻结权重。',
    '品类兼容：category pack（beauty_base.v1 active、非底妆拒答）与内容类别层（K×意图）是两个独立配置层，不可混淆。',], size=12.5, gap=6)
add_cards(s, [('255', '行 SKILL.md'), ('16', '脚本'), ('48/48', '单测通过'), ('18/18', 'eval 通过')], top=5.55, height=1.2, left=0.55, total_width=7.7, gap=0.12)
add_callout(s, 8.35, 1.7, 4.45, 4.95, '目录速览\ndaoliu-quant/  VERSION=2.0.0-frozen\n├ SKILL.md  255 行\n├ scripts/  16（拆解/分类/DEI/报告/对拍）\n├ references/  8 篇（含 taxonomy、model_method_v2）\n├ config/  15（3 权重 + archetypes + 品类包）\n├ assets/  8 schema·5 样例·模板\n├ evals/  18/18 PASS\n└ tests/  48/48 OK', fill=LIGHT, color=NAVY, size=12)
add_footer(s, 18, '来源：03 报告 v2；skills/daoliu-quant（VERSION=2.0.0-frozen）')
add_notes(s, 'Skill v2.0.0-frozen：255 行 SKILL.md、16 脚本、8 references、15 config、8 schema、18/18 eval、48/48 单测。\nv2 三项能力：拆解/分类/多因子 DEI；v1 兼容模式保留。\n诚实：DEI 已冻结（2.0.0-frozen），样例含内容代理 → calibration_status=provisional。\n')
# =========================================================== S19 工作流
s = new_slide()
add_header(s, 'WORKFLOW', '产品工作流：v2 九步 pipeline（拆解 → 分类 → 多因子 DEI → 建议）')
steps2 = ['0 输入体检\nvalidate', '0b 拆解\ndecompose', '1 文本特征\nextract_text', '2 画面特征\nextract_visual',
          '3 合并\nfeature_vector', '4 分类\nclassify_video', '5 多因子 DEI\nscore v2', '6 建议\nadvice_v2', '7 报告\nreport_v2']
row1 = steps2[:5]; row2 = steps2[5:]
for i, txt in enumerate(row1):
    x = 0.55 + i * 2.45
    box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(1.8), Inches(2.25), Inches(1.0))
    box.fill.solid(); box.fill.fore_color.rgb = LIGHT2 if i % 2 == 0 else LIGHT
    box.line.color.rgb = TEAL; box.line.width = Pt(1.2)
    tf = box.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = txt; set_run(r, 12, True, NAVY)
for i, txt in enumerate(row2):
    x = 0.55 + i * 2.45
    box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(3.05), Inches(2.25), Inches(1.0))
    box.fill.solid(); box.fill.fore_color.rgb = LIGHT2 if i % 2 == 0 else LIGHT
    box.line.color.rgb = TEAL; box.line.width = Pt(1.2)
    tf = box.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = txt; set_run(r, 12, True, NAVY)
add_text(s, 0.55, 1.52, 9.5, 0.24, '每步有校验门：失败不进入下一步；降级（text_only/visual_only/proxy）显式记录。', 12, True, ORANGE)
add_bullets(s, 0.55, 4.35, 12.2, 2.3, [
    '三态决策：accept（完整评分）/ degrade（缺一侧模态或指标，降级并声明）/ refuse（无模态、无时长、非底妆、口径混用）。',
    'v2 产物：01_validation → 02/03 特征 → 04_feature_vector → 07_classify → 08_score_v2 → 09_advice_v2 → report_v2 + manifest。',
    '5 条真实样例 v1/v2 均 exit=0；DEI（类别条件化）样例 43=55.81(A)/47=51.62(B)/53=47.23(B)/31=70.25(S)/15=60.78(A)（2.0.0-frozen；含内容代理）。',], size=13, gap=6)
add_footer(s, 19, '来源：skills/daoliu-quant/SKILL.md、pipeline.py、VALIDATION_v2.md')
add_notes(s, 'v2 工作流九步：输入体检→（可选）拆解→文本→画面→合并→分类→多因子 DEI→建议→报告。\n三态决策 accept/degrade/refuse；降级显式记录。\n产物 01–09 + report_v2 + manifest；5 样例均 exit=0。\n')
# =========================================================== S20 评测与品类
s = new_slide()
add_header(s, 'EVAL & CATEGORY', '评测体系与品类扩展：可回归、可复制（v2）')
add_bullets(s, 0.55, 1.62, 6.9, 4.4, [
    '评测三层：trigger（20 条 query）/ quality（18 case：v1 13 + v2 5）/ integration（端到端产物 + schema + 对拍）。',
    '质量门槛与实测：v1 L1 ρ=0.536、E 三档 79.2%；v2 DEI E 三档 85.4%（含份额，去份额 37.5%）、相邻 100%（5→3 映射）；分类 golden 10/10。',
    '回归：48/48 单测、18/18 eval、v1 对拍 max|Δ|=0.03/ρ=1.00；DEI 对拍 max|Δ|=0.0063/ρ=1.00/分档 100%。',
    '品类扩展六步：口径核验 → 20–30 条标定样本 → 特征映射 → 权重先验 → 回测验收 → 发布 pack（不改主代码）。',
    '边界：样例含内容代理须披露（provisional）；非底妆拒答；K3–K6 类内先验未校准；跨批需重新校准（D ρ=0、C ρ=−0.80）。',], size=12.5, gap=6)
add_table(s, [
    ['评测项', '门槛', '实测 / 说明'],
    ['触发召回 / 误触发', '≥0.8 / ≤0.2', 'trigger 集（20 条，待 with/without 实测）'],
    ['schema 合法率', '100%', 'jsonschema 脚本'],
    ['v1 L1 / E 三档', '≥0.5 / ≥0.7', '0.536 / 79.2%'],
    ['v2 DEI E 三档', '参考', '85.4%（含份额；去份额 37.5%）'],
    ['分类 golden', '10/10', '规则设计值，非人工金标'],
    ['回归（单测/eval）', '≥0.9', '48/48 + 18/18'],], 7.55, 1.75, 5.25, col_ratios=[2.0, 1.4, 2.3], font_size=12, row_height=0.5)
add_footer(s, 20, '来源：VALIDATION_v2.md；model_results_v2.md；03 报告 §5–6')
add_notes(s, '评测页给数字：48/48 单测、18/18 eval、v1 对拍 1.00、DEI 对拍 max|Δ|=0.0063、分类 golden 10/10。\n必须讲清："样例含内容代理 provisional、分类 golden 非人工金标、跨批需校准"。\n品类扩展六步法与边界不变。\n')
# =========================================================== P21 v3.2 总览（Round8）
SHOT_DIR = os.path.join(ROOT, 'deliverables', 'product', 'docs', 'screenshots', 'v3_2')


def shot_path(name):
    p = os.path.join(SHOT_DIR, name)
    return p if os.path.isfile(p) else None


s = new_slide()
add_header(s, 'PRODUCT · v3.2 USABILITY · QUALITY · DEEPSEEK', 'v3.2：导入即拆解，逐视频看得清、改得动', tag='Round8 升级')
add_bullets(s, 0.55, 1.62, 7.0, 3.9, [
    '我的视频 3 入口常驻：导入视频 / 导入素材包(.zip) / 导入文件夹；zip 安全解包并识别视频+文案+keyframes/features。',
    '独立拆解页 #/video?video=：播放器 + 索引摘要 + Tabs（时间轴/关键帧/文本/文件）+ [播放][诊断][删除]；删除确认、幂等、列表/总览同步。',
    '量化补全：4 维得分不为 0（缺失实测用内容特征估算并标 estimated）；离线基础评估无 Key 也出分数+4 维+说明，永不空白。',
    '结构化建议：按时间顺序 ≥5 步（示例 10 步），每条含时间/原台词/问题/改写/画面怎么改/为什么/跳到这段；空泛句 7 类扫描=0。',
    'DeepSeek：模型列表+测试连接（deepseek-flash 默认 / deepseek-v4-pro）；视觉 v3.2：居中 1360–1440、正文 17/次要 15/标注 14、热力 4 档。',
], size=12.5, gap=5)
_mv = shot_path('02_my_videos.png')
if _mv:
    add_picture_fit(s, _mv, 7.85, 1.62, 4.9, 2.76)
add_text(s, 7.85, 4.42, 4.9, 0.3, '图：我的视频——3 入口常驻（视频 / 素材包 / 文件夹）', 12, False, GRAY)
add_callout(s, 7.85, 4.82, 4.9, 1.0, '入口常驻：导入视频 · 导入素材包(.zip) · 导入文件夹；\n行状态：拆解中 / 索引完成 / 失败重试 · 每行 [诊断]', size=12)
add_text(s, 0.55, 6.42, 12.2, 0.38,
         'v3.2 硬指标：/api/health v3.2.0 routes=62 · 3 入口 · #/video 拆解页 · 4 维估算 · 离线基础 · 结构化建议 ≥5 步 · 视觉 17/15/14',
         13, True, NAVY)
add_footer(s, 21, '来源：work/product_design/product_v3_2_round8.md；09 产品说明 v3.2 §4.28/§4.29/§4.30')
add_notes(s, ('v3.2 升级总览：\n'
              '① 我的视频 3 入口常驻（视频/zip 素材包/文件夹），zip 安全解包；\n'
              '② 独立拆解页 #/video：播放器+索引摘要+Tabs（时间轴/关键帧/文本/文件）+删除确认；\n'
              '③ 4 维估算不为 0 + 离线基础评估，永不空白；\n'
              '④ 结构化建议 ≥5 步有序，引用本片原台词，禁空泛句；\n'
              '⑤ DeepSeek 模型列表/测试（deepseek-flash 默认）；视觉 v3.2 居中/大字号/热力 4 档。\n'))

# =========================================================== P22 拆解页（Round8）
s = new_slide()
add_header(s, 'VIDEO BREAKDOWN · TABS · DELETE', '独立拆解页：时间轴 / 关键帧 / 文本 / 文件 + 删除', tag='v3.2 P0')
add_bullets(s, 0.55, 1.62, 7.1, 3.95, [
    '行点击进入 #/video?video=<video_id>（导航不新增项）；顶部返回我的视频 + 视频名/时长/索引状态 + [播放][诊断][删除]。',
    '播放器（poster/controls）+ 索引摘要卡（来源 sidecar/asr/unavailable；段数/关键帧数）；关键帧点击跳转对应时间。',
    'Tabs 四类：时间轴（时间/角色/台词/画面/关键帧）、关键帧（网格）、文本（全文+分段）、文件（原始视频/文案/关键帧/索引）。',
    '删除：确认弹窗 → 删除视频文件/分析/索引/诊断记录 → 列表与总览同步、toast；重复删除幂等，重新上传可重建。',
    '素材包（仅 zip 拆解素材、无视频）：允许导入并提示挂载到最近/指定视频；至少显示文本/图片/索引子项。',
], size=12.5, gap=5)
_bd = shot_path('03_video_breakdown.png')
if _bd:
    add_picture_fit(s, _bd, 7.9, 1.62, 4.35, 2.42)
add_text(s, 7.9, 4.0, 4.35, 0.28, '图：拆解页-时间轴（31 段 / 31 关键帧）', 12, False, GRAY)
_kf = shot_path('04_video_keyframes.png')
if _kf:
    add_picture_fit(s, _kf, 7.9, 4.42, 4.35, 2.2)
add_text(s, 7.9, 6.66, 4.35, 0.3, '图：关键帧 Tab（点击跳对应时间）', 12, False, GRAY)
add_footer(s, 22, '截图：v3_2/03 拆解页时间轴 / 04 关键帧；来源 09 §4.28')
add_notes(s, ('独立拆解页：\n'
              '① 行点击 #/video，播放器+索引摘要+顶部操作；\n'
              '② Tabs：时间轴/关键帧/文本/文件，关键帧点击 seek；\n'
              '③ 删除确认+幂等，列表/总览同步；\n'
              '④ 仅素材包（无视频）提示挂载；文件清单含原始与索引文件。\n'))

# =========================================================== P23 量化 + 按步骤修改（Round8）
s = new_slide()
add_header(s, 'QUANTIFIED · ESTIMATED · STEP-BY-STEP ADVICE', '量化补全 + 按步骤修改：4 维不为 0，建议引用本片台词', tag='v3.2 核心')
add_bullets(s, 0.55, 1.62, 7.1, 3.95, [
    '4 维得分（导流份额/引流效率/规模与承接/内容流量能力）均非 0；缺失实测用内容特征+类别先验估算（0–100），图表/指标标 estimated，术语卡说明「估算非实测」。',
    '离线基础评估：无 Key 时从素材索引规则抽取钩子/证明/机制/CTA/时长/关键帧 → 基础分+4 维基础分+一句说明，永不空白；接 Key 后升级深度分析。',
    '结构化建议：≥5 步按时间顺序（示例 10 步），每条含时间/优先级 P0/P1、原台词、问题、改写台词、画面怎么改、为什么这样改、「跳到这段」。',
    '质量约束：禁止 7 类空泛句（为什么能带来直播间流量/给证明/绑定直播间/利益机制型/教程演示型/结论前置/补证明）与逻辑错误；有 Key 用 deepseek-flash 生成并 AI 清洗。',
    '热力 4 档：#F6E8E4→#E9C3BD→#D79A9A→#A85C6B，段名/时间标签 + 图例「弱→强」，点击 seek 联动关键帧/建议。',
], size=12.5, gap=4.5)
_st = shot_path('06_diagnose_steps.png')
if _st:
    add_picture_fit(s, _st, 7.9, 1.62, 4.35, 2.42)
add_text(s, 7.9, 4.0, 4.35, 0.28, '图：按步骤修改（时间/原台词/改写/画面/为什么）', 12, False, GRAY)
_ht = shot_path('09_diagnose_heat.png')
if _ht:
    add_picture_fit(s, _ht, 7.9, 4.42, 4.35, 2.2)
add_text(s, 7.9, 6.66, 4.35, 0.3, '图：时间轴热力 4 档 + 图例 + 关键帧联动', 12, False, GRAY)
add_footer(s, 23, '截图：v3_2/06 按步骤修改 / 09 热力；来源 09 §4.30/§4.32/§4.33')
add_notes(s, ('量化补全与按步骤修改：\n'
              '① 4 维非 0，估算标 estimated，离线基础评估永不空白；\n'
              '② 建议 ≥5 步有序，引用本片原台词/画面，禁空泛句/逻辑错误；\n'
              '③ 热力 4 档+图例+点击联动；\n'
              '④ 有 Key deepseek-flash 升级，无 Key 规则兜底。\n'))

# =========================================================== P24 设置/DeepSeek + 视觉（Round8）
s = new_slide()
add_header(s, 'SETTINGS · DEEPSEEK · VISUAL v3.2', '设置与模型：deepseek-flash 默认；视觉 v3.2 居中大字号', tag='Round8')
add_bullets(s, 0.55, 1.62, 7.1, 3.95, [
    'DeepSeek 模型：deepseek-flash（V4.1-Flash，默认）/ deepseek-v4-pro；兼容 deepseek-chat / deepseek-reasoner；允许自定义模型名。',
    'models/test：GET /api/deepseek/models（有 Key 官方列表，无 Key 推荐 2 个）；POST /api/deepseek/test → ok/model/latency/reply/error/next_steps；错误映射 401/402/429/超时/模型不存在。',
    'Key 仅浏览器 localStorage + 请求头，不落盘/不写日志；无 Key 自动离线基础评估；失败明确提示不空白。',
    '视觉 v3.2：主内容居中 max 1360–1440；正文 17/次要 15/标注 14（<14px=0）；页面标题 34–40、数字 56–64；柔和分层背景/插画细节/弱边框+柔和阴影。',
    '移动端 390 单列无横向溢出；动效 180–220ms、尊重 reduced-motion；5 导航/可选量表/客户黑箱回归。',
], size=12.5, gap=5)
_se = shot_path('07_settings.png')
if _se:
    add_picture_fit(s, _se, 7.9, 1.62, 4.35, 2.42)
add_text(s, 7.9, 4.0, 4.35, 0.28, '图：设置-DeepSeek 模型列表/测试连接', 12, False, GRAY)
_mo = shot_path('08_mobile_video.png')
if _mo:
    add_picture_fit(s, _mo, 9.0, 4.45, 2.2, 2.2)
add_text(s, 7.9, 6.66, 4.35, 0.3, '图：移动端拆解页（390×844 单列无溢出）', 12, False, GRAY)
add_footer(s, 24, '截图：v3_2/07 设置模型 / 08 移动端；来源 09 §4.31/§4.33')
add_notes(s, ('设置与视觉：\n'
              '① DeepSeek deepseek-flash 默认/deepseek-v4-pro，models+test，错误友好；\n'
              '② Key 仅本地 localStorage+请求头，不落盘；无 Key 离线基础；\n'
              '③ 设置里可清空本地数据/维护品牌品类；\n'
              '④ 视觉 v3.2 居中 1360–1440、17/15/14 字号、热力 4 档、移动端无溢出。\n'))

# =========================================================== S21 路线图
s = new_slide()
add_header(s, 'ROADMAP', '落地路线图：从 v1 兼容到多因子冻结')
nodes = [
    ('v1.0 已发布', '2 维评分卡 0.80/0.20\n54 条对拍 1.00\n兼容模式保留', TEAL),
    ('v2.0.0 已冻结', '拆解+分类+多因子 DEI\nVERSION=2.0.0-frozen\nDEI 权重/阈值已冻结\nvalid n=35/54', NAVY),
    ('v2.1', '类内校准与扩样\nK6/切片/K3/K5 补采\n外部锚点验证', NAVY),
    ('v2.2', '扩样与品类\nK6/直播切片补采\n类内校准', NAVY),
    ('v2.3 展望', '数据平台/投放拆分\n生成-评价闭环\n多品类规模化', ORANGE),]
n = len(nodes)
w = 2.35
gap = (12.2 - n * w) / (n - 1)
for i, (tag, desc, color) in enumerate(nodes):
    x = 0.55 + i * (w + gap)
    box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(1.95), Inches(w), Inches(3.35))
    box.fill.solid(); box.fill.fore_color.rgb = LIGHT
    box.line.color.rgb = color; box.line.width = Pt(2)
    tb = box.text_frame; tb.word_wrap = True
    tb.margin_left = tb.margin_right = Inches(0.1); tb.margin_top = Inches(0.14)
    p = tb.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = tag; set_run(r, 15, True, color)
    p2 = tb.add_paragraph(); p2.alignment = PP_ALIGN.LEFT; p2.space_before = Pt(10)
    r2 = p2.add_run(); r2.text = desc; set_run(r2, 12, False, DARK)
    p2.line_spacing = 1.3
add_text(s, 0.55, 5.72, 12.2, 0.7, '验收节奏：v2.0.0-frozen 已通过"18/18 eval + 48/48 单测 + v1 对拍 1.00 + DEI 对拍 max|Δ|≤0.0063/ρ=1.0/分档 100%"；v2.1 以"类内 Δ 的 bootstrap CI 不含 0"为对外宣称门槛。', 12.5, True, NAVY)
add_footer(s, 25, '来源：03 报告 §9；02 报告 v2 §9；model_spec_v2.json')
add_notes(s, '路线图：v1.0 已发布（兼容）；v2.0.0-frozen 已冻结（拆解/分类/DEI，冻结权重）；v2.1 类内校准与扩样；v2.2 第二品类/外部锚点；v2.3 数据平台与生成-评价闭环。\n每个阶段验收指标写死，避免"做完了但不可验证"。\n')
# =========================================================== S22 演示视频
s = new_slide()
add_header(s, 'DEMO VIDEO', '模型过程演示视频：60–120 秒讲清"文本 × 画面 × 多因子加权"', tag='演示片')
add_bullets(s, 0.55, 1.66, 6.7, 4.3, [
    '分镜 7 段：片头 → 痛点（有流量≠好导流）→ 数据审计（3 指标混用→L1=17）→ 文本评价（四阶段+特征抽取）→ 画面评价（抽帧/场景/画面语义+自动指标）→ 多因子加权（I1–I9→4 维→权重→DEI）→ 验证与产品（ρ/三档/边界 + Skill v2 工作流）。',
    '技术规格：1920×1080、30fps、H.264、60–120s、中文旁白 + 字幕 + 氛围音乐；全部本地渲染（Pillow/matplotlib + ffmpeg），无网络素材。',
    '真实数据：L1=17、E 三档 85.4%（含份额）/79.2%（v1）、指标池、三层权重、类别矩阵、真实文案/关键帧（已脱敏）。',
    '复现：work/video/ 参数化脚本 + 分镜脚本 06_模型过程演示_分镜与脚本.md；数字更新后重渲染即可。',
    '交付状态（已交付）：06_模型过程演示.mp4 —— 112.16 秒、1920×1080、30fps、10.9MB、H.264 + AAC 音轨（中文旁白/字幕/氛围音乐）。',], size=12.5, gap=6)
cover = os.path.join(FIG, 'v2', 'video_cover.png')
if os.path.exists(cover):
    add_picture_fit(s, cover, 7.45, 1.75, 5.35, 3.0)
    add_text(s, 7.45, 4.85, 5.35, 0.3, '封面：视频 4s 帧（1920×1080）', 12, False, GRAY)
add_callout(s, 7.45, 5.25, 5.35, 1.25, '交付文件：deliverables/06_模型过程演示.mp4（112.16s，1920×1080，30fps，10.9MB）。\n分镜脚本：06_模型过程演示_分镜与脚本.md；源脚本与中间帧在 work/video/。', fill=LIGHT, color=NAVY, size=12)
add_footer(s, 26, '来源：06_模型过程演示_分镜与脚本.md；work/video/')
add_notes(s, '演示视频已交付：06_模型过程演示.mp4，112.16 秒、1920×1080、30fps、10.9MB、含 AAC 音轨。\n7 段分镜（片头/痛点/审计/文本/画面/多因子/验证产品），全部本地渲染；封面取视频 4s 帧。\n视频用于汇报暖场与"模型怎么搭"的直观讲解；数字更新后可用 work/video 参数化脚本重渲染。\n')
# =========================================================== S23 局限
s = new_slide()
add_header(s, 'LIMITATIONS', '局限与下一步：先把风险说清')
add_bullets(s, 0.55, 1.66, 6.9, 4.9, [
    'n=54（L1=17，9 素材簇）：CI 很宽，不给点预测；v1/v2 都只做排序/诊断。',
    'DEI 已冻结但样例含代理：2.0.0-frozen 权重已接入；样例 calibration_status=provisional，须披露，不得宣称可预测成交。',
    'DEI ≠ 份额预测：E 三档 85.4% 含份额成分，去份额后 37.5%；DEI 的增量在多因子显性化，不在预测份额。',
    '跨批/小类：D ρ=0、C ρ=−0.80 → 跨批需校准；K3/K5/K6 仅 4/3/2 条，K5 全 E、K6 无 I1 → 类内权重仅先验。',
    '付费混杂未解（钩子力×自然份额 ρ=−0.63）；DEI 不声称因果。单品类/单平台/时点限制不变。',], size=12.5, gap=6)
add_table(s, [
    ['补采优先级', '字段/动作', '用途'],
    ['P0', 'K6 补 8–10 条（含 I1）', '让 K6 进入可校准范围'],
    ['P0', '直播切片样本 ≥10 条', '新增 K7/切片类与权重'],
    ['P1', 'I5/I8 独立外部锚点', '验证承接/成交维度增量效度'],
    ['P1', '第二品类 20–30 条标定', 'category pack 扩展'],], 7.55, 1.8, 5.25, col_ratios=[1.1, 2.4, 1.9], font_size=12, row_height=0.52)
add_callout(s, 7.55, 4.9, 5.25, 1.5, '下一步：v2.1 类内校准与扩样（K6/切片/K3/K5）；v2.2 第二品类/外部锚点；v2.3 数据平台与投放拆分。', size=12)
add_footer(s, 27, '来源：02 报告 v2 §9；03 报告 §7/§9；model_results_v2.md §11')
add_notes(s, '局限页五条 + 补采清单：n 小、样例含代理 provisional、DEI≠份额预测、跨批/K3–K6 先验、付费混杂。\n下一步 v2.1 类内校准与扩样，v2.2 第二品类/外部锚点，v2.3 平台与投放拆分。\n')
# =========================================================== S24 结尾
s = new_slide()
bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
bg.fill.solid(); bg.fill.fore_color.rgb = NAVY_DARK; bg.line.fill.background()
bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.95), Inches(2.15), Inches(0.14), Inches(2.1))
bar.fill.solid(); bar.fill.fore_color.rgb = TEAL; bar.line.fill.background()
add_text(s, 1.4, 2.1, 10.8, 0.8, '让每条视频的导流效果可量化、可解释、可优化。', 34, True, WHITE)
add_text(s, 1.4, 3.05, 10.8, 0.55, '感谢聆听  ·  欢迎评审与挑战', 22, False, LIGHT2)
add_text(s, 1.4, 4.05, 10.8, 1.3,
         '下一步：v2.1 类内校准与扩样；v2.2 第二品类 pack；v2.3 数据平台/投放拆分\n交付：01–06 文档 + skill v2.0.0-frozen + 06 演示视频 + 09 产品说明\n产品：LIVEFLOW Quant Studio v3.2.0（3 入口→拆解页→量化/按步骤修改→DeepSeek · 浅色 · 服务商模式）· 内置模型/Skill · DeepSeek+离线）',
         13.5, False, RGBColor(0xB8, 0xC7, 0xD8))
add_text(s, 1.4, 6.2, 10.8, 0.4, 'Agent Team  ｜  2026-11-06  ｜  daoliu-quant v2.0.0-frozen（DEI 已冻结/样例含代理）｜ 产品本地原型非 SaaS', 12, False, RGBColor(0x9F, 0xB0, 0xC4))
add_footer(s, 28)
add_notes(s, '结尾：一句话主张"让每条视频的导流效果可量化、可解释、可优化"。\n交付清单：01–06 文档 + skill v2.0.0-frozen + 演示视频 + 09 产品说明；产品 LIVEFLOW Quant Studio v3.0.0（本地原型，5 导航→上传即诊断→版本对比→帮我看看，极简浅色 + 服务商模式，DeepSeek/离线双模式）。\n下一步与交付清单；重申 v2.0.0-frozen 已冻结、DEI 对拍 PASS（max|Δ|=0.0063），但样例含代理 provisional；产品为本地原型非 SaaS。\n')
prs.save(OUT)
print('saved:', OUT, '| slides:', len(prs.slides))