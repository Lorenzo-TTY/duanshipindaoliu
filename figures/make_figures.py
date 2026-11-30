# -*- coding: utf-8 -*-
"""生成报告用图（matplotlib, dpi=150, 中文字体 msyh）。
输出: deliverables/figures/fig1..fig5.png
运行: python make_figures.py
"""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

ROOT = r'I:\bid\dataanalysis'
DATA = rf'{ROOT}\deliverables\data\master_dataset.csv'
FIG = rf'{ROOT}\deliverables\figures'
os.makedirs(FIG, exist_ok=True)

# ---- 中文字体 ----
FONT = r'C:\Windows\Fonts\msyh.ttc'
fm.fontManager.addfont(FONT)
plt.rcParams['font.family'] = 'Microsoft YaHei'
plt.rcParams['axes.unicode_minus'] = False
plt.rcParams['figure.dpi'] = 150
plt.rcParams['savefig.dpi'] = 150
plt.rcParams['axes.titlesize'] = 12
plt.rcParams['axes.labelsize'] = 10
plt.rcParams['xtick.labelsize'] = 9
plt.rcParams['ytick.labelsize'] = 9
plt.rcParams['legend.fontsize'] = 8.5

BLUE = '#3b6fb6'
ORANGE = '#e07b39'
GREEN = '#4c9a6a'
GREY = '#8a8f98'
RED = '#c0392b'

df = pd.read_csv(DATA, encoding='utf-8-sig')
batch_order = ['A', 'B', 'C', 'D', 'E']
BATCH_LAB = {'A': 'A批 1-12', 'B': 'B批 13-24', 'C': 'C批 25-30',
             'D': 'D批 31-42', 'E': 'E批 43-54\n(金标)'}
L1 = df[df.is_L1 == 1].copy()

# ============================================================ 图1 批次分布与素材覆盖
fig, axes = plt.subplots(1, 2, figsize=(12.6, 4.4), gridspec_kw={'width_ratios': [1.05, 1]})
ax = axes[0]
series = {
    '效果数据(xlsx)': [12, 12, 6, 12, 12],
    '口播文案(txt)': [12, 10, 6, 12, 12],
    '关键帧包(zip)': [12, 12, 0, 12, 12],
    '截图样本(png)': [0, 12, 0, 12, 0],
}
colors = ['#4c72b0', '#dd8452', '#55a868', '#8172b3']
width = 0.2
x = np.arange(len(batch_order))
for i, (k, v) in enumerate(series.items()):
    ax.bar(x + (i - 1.5) * width, v, width, label=k, color=colors[i], edgecolor='white', linewidth=0.6)
for xi, b in zip(x, batch_order):
    ax.text(xi, -1.7, 'n=%d' % (df.batch == b).sum(), ha='center', va='top', fontsize=8.5, color=GREY)
ax.set_xticks(x)
ax.set_xticklabels([BATCH_LAB[b] for b in batch_order])
ax.set_ylim(0, 16.8)
ax.set_ylabel('样本数 / 素材数')
ax.set_title('(a) 五个采集批次与素材覆盖', loc='left', fontweight='bold')
ax.legend(ncol=2, loc='upper center', frameon=False, fontsize=8)
ax.spines[['top', 'right']].set_visible(False)
ax.grid(axis='y', alpha=0.25, linewidth=0.5)

ax = axes[1]
data = [df.loc[df.batch == b, 'xlsx_pen_raw'].dropna().values for b in batch_order]
bp = ax.boxplot(data, patch_artist=True, widths=0.55, showfliers=False,
                medianprops=dict(color='black', linewidth=1.1))
for patch, c in zip(bp['boxes'], ['#a6bcd8', '#f2b48c', '#a9d3b6', '#c2b8de', '#8fb2d9']):
    patch.set_facecolor(c)
    patch.set_alpha(0.85)
    patch.set_edgecolor('#555555')
rng = np.random.default_rng(7)
for i, d in enumerate(data):
    jitter = rng.uniform(-0.14, 0.14, len(d))
    ax.scatter(np.full(len(d), i + 1) + jitter, d, s=12, color='#333333', alpha=0.65, zorder=3, linewidths=0)
ax.axhline(0.15, color=RED, linestyle='--', linewidth=0.9)
ax.text(1.02, 0.158, '行业健康线 15%', color=RED, fontsize=7.5, ha='left', va='bottom')
ax.set_xticks(range(1, 6))
ax.set_xticklabels([BATCH_LAB[b] for b in batch_order])
ax.set_ylabel('xlsx「所关联直播短视频穿透率」原值')
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: '%.0f%%' % (v * 100)))
ax.set_title('(b) 该列原值分布：批间量级与口径不一致', loc='left', fontweight='bold')
ax.annotate('B批=平台穿透率\n(0–13%)', xy=(2, 0.12), xytext=(2.25, 0.30), fontsize=7.5, color=RED,
            arrowprops=dict(arrowstyle='->', color=RED, lw=0.8))
ax.annotate('D批35–42\n=付费/feed占比', xy=(4, 0.45), xytext=(3.05, 0.55), fontsize=7.5, color=RED,
            arrowprops=dict(arrowstyle='->', color=RED, lw=0.8))
ax.spines[['top', 'right']].set_visible(False)
ax.grid(axis='y', alpha=0.25, linewidth=0.5)
fig.tight_layout()
fig.savefig(rf'{FIG}\fig1_batch_coverage.png', dpi=150, bbox_inches='tight')
plt.close(fig)

# ============================================================ 图2 曝光/时长 与 视频占比
fig, axes = plt.subplots(1, 2, figsize=(11.6, 4.3))
from scipy import stats

def rho_p(x, y):
    x = np.asarray(x, float); y = np.asarray(y, float)
    m = np.isfinite(x) & np.isfinite(y)
    return stats.spearmanr(x[m], y[m])

ax = axes[0]
for b, c, mk in [('E', BLUE, 'o'), ('D', ORANGE, 's'), ('B', GREEN, '^')]:
    d = L1[L1.batch == b]
    ax.scatter(d.exposure_xlsx, d.y_share, s=42, color=c, marker=mk, alpha=0.85,
               edgecolor='white', linewidth=0.6, label=f'{b}批 (n={len(d)})', zorder=3)
for _, r in L1.iterrows():
    offset = -8 if r.fid in (32, 45, 48) else 5
    ax.annotate(str(int(r.fid)), (r.exposure_xlsx, r.y_share), textcoords='offset points',
                xytext=(4, 2), fontsize=7, color='#444444')
rho, pv = rho_p(L1.exposure_xlsx, L1.y_share)
ax.set_xscale('log')
ax.set_xlabel('短视频当日曝光量（xlsx，对数轴）')
ax.set_ylabel('视频引流占比 Y（高置信 L1）')
ax.set_title('(a) 曝光 ≠ 导流：rho = %.3f (p=%.2f, n=17)' % (rho, pv), loc='left', fontweight='bold')
ax.legend(frameon=False, loc='upper left')
ax.grid(alpha=0.25, linewidth=0.5)
ax.spines[['top', 'right']].set_visible(False)

ax = axes[1]
for b, c, mk in [('E', BLUE, 'o'), ('D', ORANGE, 's'), ('B', GREEN, '^')]:
    d = L1[L1.batch == b]
    ax.scatter(d.duration_s, d.y_share, s=42, color=c, marker=mk, alpha=0.85,
               edgecolor='white', linewidth=0.6, label=f'{b}批', zorder=3)
for _, r in L1.iterrows():
    ax.annotate(str(int(r.fid)), (r.duration_s, r.y_share), textcoords='offset points',
                xytext=(4, 2), fontsize=7, color='#444444')
rho, pv = rho_p(L1.duration_s, L1.y_share)
ax.set_xlabel('视频时长（秒）')
ax.set_ylabel('视频引流占比 Y')
ax.set_title('(b) 时长与导流无稳定关系：rho = %+.3f (p=%.2f)' % (rho, pv), loc='left', fontweight='bold')
ax.axvline(L1.duration_s.median(), color=GREY, linestyle=':', linewidth=0.9)
ax.text(L1.duration_s.median() + 3, 0.14, '中位 %.0fs' % L1.duration_s.median(), fontsize=7.5, color=GREY)
ax.grid(alpha=0.25, linewidth=0.5)
ax.spines[['top', 'right']].set_visible(False)
fig.tight_layout()
fig.savefig(rf'{FIG}\fig2_exposure_duration_vs_share.png', dpi=150, bbox_inches='tight')
plt.close(fig)

# ============================================================ 图3 E批三档画像
E = df[df.batch == 'E'].copy()
groups = ['高', '中', '低']
gcolors = {'高': '#4c9a6a', '中': '#e6a23c', '低': '#c0504d'}
fig, axes = plt.subplots(2, 2, figsize=(10.6, 7.0))
panels = [
    ('y_share', '视频引流占比 Y', '(a) 三档分组的 Y（分组依据本身）', lambda v: '%.0f%%' % (v * 100)),
    ('platform_pen', '平台穿透率', '(b) 平台穿透率：与分组方向相反', lambda v: '%.0f%%' % (v * 100)),
    ('paid_ratio', '付费占比', '(c) 付费占比：高分组更高（投放混杂）', lambda v: '%.0f%%' % (v * 100)),
    ('rpm_xlsx', 'RPM（分钟产出）', '(d) RPM：与导流分组不同向、不可当 Y', lambda v: '%.0f' % v),
]
rng = np.random.default_rng(11)
for ax, (col, ylab, title, _fmt) in zip(axes.ravel(), panels):
    data = [E.loc[E.e_group == g, col].dropna().values for g in groups]
    bp = ax.boxplot(data, patch_artist=True, widths=0.5, showfliers=False,
                    medianprops=dict(color='black', linewidth=1.2))
    for patch, g in zip(bp['boxes'], groups):
        patch.set_facecolor(gcolors[g]); patch.set_alpha(0.85); patch.set_edgecolor('#555555')
    for i, d in enumerate(data):
        jitter = rng.uniform(-0.12, 0.12, len(d))
        ax.scatter(np.full(len(d), i + 1) + jitter, d, s=26, color='#333333', alpha=0.8, zorder=3, linewidths=0)
    ax.set_xticks(range(1, 4))
    ax.set_xticklabels([f'{g} n={len(E[E.e_group == g])}' for g in groups])
    ax.set_ylabel(ylab)
    if col == 'rpm_xlsx':
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f'{v:.0f}'))
    else:
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f'{v * 100:.0f}%'))
    ax.set_title(title, loc='left', fontweight='bold', fontsize=10.5)
    ax.grid(axis='y', alpha=0.25, linewidth=0.5)
    ax.spines[['top', 'right']].set_visible(False)
fig.tight_layout()
fig.savefig(rf'{FIG}\fig3_e_group_profile.png', dpi=150, bbox_inches='tight')
plt.close(fig)

# ============================================================ 图4 构念差异 + 付费混杂
fig, axes = plt.subplots(1, 2, figsize=(11.6, 4.5))
ax = axes[0]
for g in groups:
    d = E[E.e_group == g]
    ax.scatter(d.platform_pen, d.y_share, s=60, color=gcolors[g], marker='o',
               alpha=0.9, edgecolor='white', linewidth=0.8, label=f'{g}组', zorder=3)
for _, r in E.iterrows():
    ax.annotate(str(int(r.fid)), (r.platform_pen, r.y_share), textcoords='offset points',
                xytext=(5, 2), fontsize=7, color='#444444')
r, pv = stats.pearsonr(E.platform_pen, E.y_share)
rho, pv2 = rho_p(E.platform_pen, E.y_share)
z = np.polyfit(E.platform_pen, E.y_share, 1)
xx = np.linspace(E.platform_pen.min(), E.platform_pen.max(), 50)
ax.plot(xx, np.polyval(z, xx), color=GREY, linestyle='--', linewidth=1.0)
ax.set_xlabel('平台穿透率（直播间承接效率）')
ax.set_ylabel('视频引流占比 Y')
ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: '%.0f%%' % (v * 100)))
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: '%.0f%%' % (v * 100)))
ax.set_title('(a) 两者构念相反：r=%.2f, rho=%.2f (n=12)' % (r, rho), loc='left', fontweight='bold')
ax.legend(frameon=False, loc='upper right')
ax.grid(alpha=0.25, linewidth=0.5)
ax.spines[['top', 'right']].set_visible(False)

ax = axes[1]
for g in groups:
    d = E[E.e_group == g]
    ax.scatter(d.paid_ratio, d.y_share, s=60, color=gcolors[g], marker='o',
               alpha=0.9, edgecolor='white', linewidth=0.8, label=f'{g}组', zorder=3)
for _, r in E.iterrows():
    ax.annotate(str(int(r.fid)), (r.paid_ratio, r.y_share), textcoords='offset points',
                xytext=(5, 2), fontsize=7, color='#444444')
r, pv = stats.pearsonr(E.paid_ratio, E.y_share)
rho, pv2 = rho_p(E.paid_ratio, E.y_share)
z = np.polyfit(E.paid_ratio, E.y_share, 1)
xx = np.linspace(E.paid_ratio.min(), E.paid_ratio.max(), 50)
ax.plot(xx, np.polyval(z, xx), color=GREY, linestyle='--', linewidth=1.0)
ax.set_xlabel('付费占比（直播间流量中付费来源占比）')
ax.set_ylabel('视频引流占比 Y')
ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: '%.0f%%' % (v * 100)))
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: '%.0f%%' % (v * 100)))
ax.set_title('(b) 付费混杂：r=%.2f, rho=%.2f (p<0.01)' % (r, rho), loc='left', fontweight='bold')
ax.legend(frameon=False, loc='upper left')
ax.grid(alpha=0.25, linewidth=0.5)
ax.spines[['top', 'right']].set_visible(False)
fig.tight_layout()
fig.savefig(rf'{FIG}\fig4_construct_divergence.png', dpi=150, bbox_inches='tight')
plt.close(fig)

# ============================================================ 图5 口径审计矩阵
mat = np.array([
    [0, 0, 0, 0, 12, 0],    # A
    [1, 11, 0, 0, 0, 0],    # B
    [0, 0, 0, 0, 5, 1],     # C
    [4, 0, 7, 1, 0, 0],     # D
    [12, 0, 0, 0, 0, 0],    # E
])
cols = ['视频引流占比\n(可用作 Y)', '平台穿透率\n(直播间指标)', '付费占比', 'feed占比',
        '未核实\n(无截图)', '同品牌对标\n(非本视频)']
fig, ax = plt.subplots(figsize=(9.6, 4.3))
im = ax.imshow(mat, cmap='Blues', aspect='auto', vmin=0, vmax=12)
ax.set_xticks(range(len(cols)))
ax.set_xticklabels(cols, fontsize=8.5)
ax.set_yticks(range(5))
ylabels = [f'{b}批\n(n={int((df.batch == b).sum())})' for b in batch_order]
ax.set_yticklabels(ylabels, fontsize=9)
for i in range(5):
    for j in range(len(cols)):
        v = mat[i, j]
        ax.text(j, i, str(v) if v else '·', ha='center', va='center', fontsize=10,
                color='white' if v >= 8 else '#222222', fontweight='bold' if v else 'normal')
ax.set_title('xlsx「所关联直播短视频穿透率」逐条审计：口径归属计数', loc='left', fontweight='bold', fontsize=11)
ax.set_xlabel('注：B批1条（fid15）可由截图视频胶囊补出视频占比；D批32号用截图视频51.6%替代xlsx 0.439；'
              'L1 高置信合计 = E12 + D4 + B1 = 17 条。', fontsize=8, color='#444444', loc='left', labelpad=10)
fig.tight_layout()
fig.savefig(rf'{FIG}\fig5_metric_audit_matrix.png', dpi=150, bbox_inches='tight')
plt.close(fig)

print('figures saved:', sorted(os.listdir(FIG)))
