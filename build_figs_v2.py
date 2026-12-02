# -*- coding: utf-8 -*-
"""生成 Round2 v2 图表（模型层），输出 deliverables/figures/model_v2_*.png
数据源：work/model/round2/model_spec_v2.json / indicator_scores.csv / per_video_scores_v2.csv /
        weight_sensitivity.csv / feature_importance_v2.csv
"""
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

ROOT = r'I:\bid\dataanalysis'
R2 = rf'{ROOT}\work\model\round2'
FIG = rf'{ROOT}\deliverables\figures'
import os
os.makedirs(FIG, exist_ok=True)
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

NAVY = '#1F3A5F'; TEAL = '#2A9D8F'; ORANGE = '#E76F51'; GRAY = '#8A8F98'; LIGHT = '#E6EEF4'
DIMS = ['share', 'efficiency', 'scale_capacity', 'traffic_ability']
DIM_LAB = {'share': 'D-A 导流份额', 'efficiency': 'D-B 引流效率',
           'scale_capacity': 'D-C 规模与承接', 'traffic_ability': 'D-D 流量能力'}
DIM_COLOR = {'share': NAVY, 'efficiency': TEAL, 'scale_capacity': '#5B8DB8', 'traffic_ability': ORANGE}

spec = json.load(open(rf'{R2}\model_spec_v2.json', encoding='utf-8'))
ind = pd.read_csv(rf'{R2}\indicator_scores.csv', encoding='utf-8-sig')
pv = pd.read_csv(rf'{R2}\per_video_scores_v2.csv', encoding='utf-8-sig')
ws = pd.read_csv(rf'{R2}\weight_sensitivity.csv', encoding='utf-8-sig')

# ============================================ 图1 指标层权重 + 维度层权重
fig, axes = plt.subplots(1, 2, figsize=(12.8, 4.5), gridspec_kw={'width_ratios': [1.25, 1]})
ax = axes[0]
names, vals, cols = [], [], []
for d in spec['dimensions']:
    for it in d['indicators']:
        names.append(f"{it['id']} {it.get('name', '')}")
        vals.append(it['weight'])
        cols.append(DIM_COLOR[d['id']])
y = np.arange(len(names))[::-1]
ax.barh(y, vals, color=cols, edgecolor='white', height=0.62)
for yi, v in zip(y, vals):
    ax.text(v + 0.01, yi, f'{v:.3f}', va='center', fontsize=8)
ax.set_yticks(y); ax.set_yticklabels(names, fontsize=8.5)
ax.set_xlim(0, 1.0); ax.set_xlabel('指标权重（维度内归一化）')
ax.set_title('(a) 指标层：I1–I9 最终权重（AHP+熵权/CRITIC）', loc='left', fontweight='bold')
ax.spines[['top', 'right']].set_visible(False)
ax.grid(axis='x', alpha=0.25, linewidth=0.5)

ax = axes[1]
dw = {d['id']: d for d in spec['dimensions']}
xs = np.arange(4)
prior = [dw[k]['prior_weight'] for k in DIMS]
final = [dw[k]['weight'] for k in DIMS]
lo = [dw[k]['weight_ci95']['lo'] for k in DIMS]
hi = [dw[k]['weight_ci95']['hi'] for k in DIMS]
ax.bar(xs - 0.18, prior, 0.34, label='先验', color=LIGHT, edgecolor=GRAY, linewidth=0.8)
ax.bar(xs + 0.18, final, 0.34, label='EB 校准', color=[DIM_COLOR[k] for k in DIMS], edgecolor='white')
ax.errorbar(xs + 0.18, final, yerr=[np.array(final) - np.array(lo), np.array(hi) - np.array(final)],
            fmt='none', ecolor='#333', capsize=3, linewidth=1)
for x, v in zip(xs + 0.18, final):
    ax.text(x, v + 0.012, f'{v:.3f}', ha='center', fontsize=8)
ax.set_xticks(xs); ax.set_xticklabels(['D-A 份额', 'D-B 效率', 'D-C 规模承接', 'D-D 流量能力'], fontsize=8.5)
ax.set_ylabel('维度权重'); ax.set_ylim(0, 0.52)
ax.set_title('(b) 维度层：先验 vs EB 校准（95%CI）', loc='left', fontweight='bold')
ax.legend(frameon=False, loc='upper right')
ax.spines[['top', 'right']].set_visible(False)
ax.grid(axis='y', alpha=0.25, linewidth=0.5)
fig.tight_layout()
fig.savefig(rf'{FIG}\model_v2_indicator_weights.png', dpi=150, bbox_inches='tight')
plt.close(fig)

# ============================================ 图2 E 批 DEI vs 金标三档
e = pv[pv.batch == 'E'].copy()
groups = ['高', '中', '低']
gcol = {'高': TEAL, '中': '#E6A23C', '低': '#C0504D'}
fig, ax = plt.subplots(figsize=(8.6, 4.6))
data = [e[e.e_group == g]['obs_DEI'].dropna().values for g in groups]
bp = ax.boxplot(data, patch_artist=True, widths=0.5, showfliers=False,
                medianprops=dict(color='black', linewidth=1.2))
for patch, g in zip(bp['boxes'], groups):
    patch.set_facecolor(gcol[g]); patch.set_alpha(0.85); patch.set_edgecolor('#555')
rng = np.random.default_rng(7)
for i, d in enumerate(data):
    ax.scatter(np.full(len(d), i + 1) + rng.uniform(-0.1, 0.1, len(d)), d, s=32, color='#333', zorder=3)
for th, lab in [(50.7, 'S≥50.7'), (49.4, 'A≥49.4'), (44.9, 'B≥44.9'), (40.6, 'C≥40.6')]:
    ax.axhline(th, color=GRAY, linestyle='--', linewidth=0.7)
    ax.text(3.42, th + 0.4, lab, fontsize=7, color=GRAY, ha='right')
for i, g in enumerate(groups):
    ax.text(i + 1, max(data[i]) + 1.2, f'均值 {np.mean(data[i]):.1f}', ha='center', fontsize=8)
ax.set_xticks([1, 2, 3]); ax.set_xticklabels([f'金标高 (n=4)', '金标中 (n=4)', '金标低 (n=4)'])
ax.set_ylabel('观测 DEI（0–100）')
ax.set_title('E 批 12 条：DEI 与人工三档（pairwise 83.3%；高>中仅 50%）', loc='left', fontweight='bold')
ax.grid(axis='y', alpha=0.25, linewidth=0.5)
ax.spines[['top', 'right']].set_visible(False)
fig.tight_layout()
fig.savefig(rf'{FIG}\model_v2_dei_validation.png', dpi=150, bbox_inches='tight')
plt.close(fig)

# ============================================ 图3 类别权重热力图（intent B 中性行）
classes = ['K1 利益机制型', 'K2 效果证明型', 'K3 教程演示型', 'K4 剧情情绪型', 'K5 真人种草型', 'K6 无口播型']
mat = np.zeros((6, 4))
cf = spec['class_framework']['class_weight_matrix']
for row in cf:
    if row['intent'] != 'B':
        continue
    k = int(row['cls'][1]) - 1
    for j, d in enumerate(DIMS):
        mat[k, j] = row['weights'][d]
fig, ax = plt.subplots(figsize=(9.2, 4.4))
im = ax.imshow(mat, cmap='YlGnBu', aspect='auto', vmin=0.05, vmax=0.45)
ax.set_xticks(range(4)); ax.set_xticklabels([DIM_LAB[d] for d in DIMS], fontsize=9)
ax.set_yticks(range(6)); ax.set_yticklabels(classes, fontsize=9)
for i in range(6):
    for j in range(4):
        v = mat[i, j]
        ax.text(j, i, f'{v:.3f}', ha='center', va='center', fontsize=10,
                color='white' if v > 0.34 else '#222', fontweight='bold' if v > 0.34 else 'normal')
ax.set_title('内容类别 × 效果维度 权重矩阵（中性意图 B；框架统一、权重按类偏移）', loc='left', fontweight='bold')
fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02).ax.tick_params(labelsize=8)
fig.tight_layout()
fig.savefig(rf'{FIG}\class_weight_matrix.png', dpi=150, bbox_inches='tight')
plt.close(fig)

# ============================================ 图4 可预测性（维度 + 关键指标）
sm = spec['validation']['structural_model']
dims_pred = {d['dimension']: d for d in sm['dimension_predictability']}
labels, rhos, ps = [], [], []
for d in DIMS:
    x = dims_pred.get(d)
    if x:
        labels.append(DIM_LAB[d]); rhos.append(x['oof_rho']); ps.append(x['p'])
for iid in ['I1', 'I2']:
    x = next((q for q in sm['indicator_predictability'] if q['indicator'] == iid), None)
    if x:
        labels.append(f'{iid} 指标'); rhos.append(x['oof_rho']); ps.append(x['p'])
fig, ax = plt.subplots(figsize=(9.0, 4.2))
y = np.arange(len(labels))[::-1]
cols = [TEAL if r > 0.25 and p < 0.05 else (GRAY if r > 0 else '#B0B7C3') for r, p in zip(rhos, ps)]
ax.barh(y, rhos, color=cols, height=0.6)
for yi, r, p in zip(y, rhos, ps):
    ax.text(r + (0.01 if r >= 0 else -0.01), yi, f'{r:+.2f} (p={p:.2f})',
            va='center', ha='left' if r >= 0 else 'right', fontsize=8)
ax.axvline(0, color='#333', linewidth=0.8)
ax.set_yticks(y); ax.set_yticklabels(labels, fontsize=9)
ax.set_xlabel('OOF Spearman ρ（内容特征 → 目标，留素材簇 CV）')
ax.set_xlim(-0.25, 0.58)
ax.set_title('内容侧可预测性：只有份额/效率可弱预测，规模承接/流量能力不可预测', loc='left', fontweight='bold')
ax.spines[['top', 'right']].set_visible(False)
ax.grid(axis='x', alpha=0.25, linewidth=0.5)
fig.tight_layout()
fig.savefig(rf'{FIG}\model_v2_predictability.png', dpi=150, bbox_inches='tight')
plt.close(fig)

# ============================================ 图5 DEI vs Y 散点（L1 + 全部观测）
fig, ax = plt.subplots(figsize=(8.8, 4.6))
sub = pv[pv.obs_DEI.notna()].copy()
colors = {'E': TEAL, 'D': ORANGE, 'B': NAVY, 'A': '#8A8F98', 'C': '#B58DB6'}
for b in ['E', 'D', 'B', 'A', 'C']:
    q = sub[sub.batch == b]
    if len(q) == 0:
        continue
    ax.scatter(q.obs_DEI, q.y_share * 100, s=46, color=colors.get(b, GRAY), alpha=0.85,
               edgecolor='white', linewidth=0.5, label=f'{b} 批 (n={len(q)})')
for _, r in sub[sub.role.str.startswith('L1')].iterrows():
    ax.annotate(str(int(r.fid)), (r.obs_DEI, r.y_share * 100), textcoords='offset points',
                xytext=(4, 2), fontsize=7, color='#333')
ax.set_xlabel('观测 DEI（多因子综合，0–100）')
ax.set_ylabel('真实 Y = 短视频引流占比（%）')
ax.set_title('DEI 不是份额预测：L1 内相关弱，DEI 用于多因子诊断与排序', loc='left', fontweight='bold')
ax.legend(frameon=False, loc='upper left', fontsize=8)
ax.grid(alpha=0.25, linewidth=0.5)
ax.spines[['top', 'right']].set_visible(False)
fig.tight_layout()
fig.savefig(rf'{FIG}\model_v2_dei_scatter.png', dpi=150, bbox_inches='tight')
plt.close(fig)

# ============================================ 图6 权重敏感性
ws2 = ws.copy()
fig, ax = plt.subplots(figsize=(11.2, 4.2))
x = np.arange(len(ws2))
cols = [ORANGE if 'entropy' in s or 'equal' in s else (TEAL if 'class' in s else NAVY) for s in ws2.scenario]
ax.bar(x, ws2.kendall_tau, color=cols, width=0.7)
for xi, v in zip(x, ws2.kendall_tau):
    ax.text(xi, v + 0.008, f'{v:.2f}', ha='center', fontsize=7.5)
ax.set_xticks(x); ax.set_xticklabels([s.replace('_', '\n') for s in ws2.scenario], fontsize=7)
ax.set_ylim(0.6, 1.05); ax.set_ylabel('Kendall τ（vs 主 DEI）')
ax.set_title('权重敏感性：±20% 扰动 τ∈[0.73,1.00]；纯客观赋权（橙色）不可靠', loc='left', fontweight='bold')
ax.axhline(0.95, color=GRAY, linestyle=':', linewidth=0.9)
ax.spines[['top', 'right']].set_visible(False)
ax.grid(axis='y', alpha=0.25, linewidth=0.5)
fig.tight_layout()
fig.savefig(rf'{FIG}\model_v2_sensitivity.png', dpi=150, bbox_inches='tight')
plt.close(fig)

print('generated:', sorted(os.path.basename(f) for f in os.listdir(FIG) if f.startswith(('model_v2_', 'class_weight'))))
