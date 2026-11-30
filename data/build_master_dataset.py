# -*- coding: utf-8 -*-
"""报告统计与主数据表构建（report-writer）。
输入: work/dataset/*.csv, work/model/target_v2.csv, data/ 目录
输出: deliverables/data/master_dataset.csv, deliverables/data/statistics_snapshot.txt
"""
import os, glob, json
import numpy as np
import pandas as pd
from scipy import stats

ROOT = r'I:\bid\dataanalysis'
DATA = rf'{ROOT}\work\dataset'
MODEL = rf'{ROOT}\work\model'
RAW = rf'{ROOT}\data'
OUTDIR = rf'{ROOT}\deliverables\data'
os.makedirs(OUTDIR, exist_ok=True)
OUT = open(rf'{OUTDIR}\statistics_snapshot.txt', 'w', encoding='utf-8')


def p(*a):
    print(*a, file=OUT)


def sp(x, y):
    x = np.asarray(x, float); y = np.asarray(y, float)
    m = np.isfinite(x) & np.isfinite(y)
    if m.sum() < 3:
        return np.nan, np.nan, int(m.sum())
    rho, pv = stats.spearmanr(x[m], y[m])
    return rho, pv, int(m.sum())


def pe(x, y):
    x = np.asarray(x, float); y = np.asarray(y, float)
    m = np.isfinite(x) & np.isfinite(y)
    if m.sum() < 3:
        return np.nan, np.nan, int(m.sum())
    r, pv = stats.pearsonr(x[m], y[m])
    return r, pv, int(m.sum())


def boot_sp(x, y, n=2000, seed=42):
    x = np.asarray(x, float); y = np.asarray(y, float)
    m = np.isfinite(x) & np.isfinite(y)
    x, y = x[m], y[m]
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        idx = rng.integers(0, len(x), len(x))
        if len(set(idx)) < 3:
            continue
        r = stats.spearmanr(x[idx], y[idx])[0]
        if np.isfinite(r):
            vals.append(r)
    return np.percentile(vals, [2.5, 97.5])


def desc(s):
    s = pd.Series(s).dropna().astype(float)
    if len(s) == 0:
        return '-'
    return (f'n={len(s)} min={s.min():.4g} P25={s.quantile(.25):.4g} '
            f'med={s.median():.4g} P75={s.quantile(.75):.4g} max={s.max():.4g} '
            f'mean={s.mean():.4g}')


# ---------------------------------------------------------------- load
mv = pd.read_csv(rf'{DATA}\master_videos.csv', encoding='utf-8-sig')
tv = pd.read_csv(rf'{MODEL}\target_v2.csv', encoding='utf-8-sig')
tt = pd.read_csv(rf'{MODEL}\target_table.csv', encoding='utf-8-sig')
mm = pd.read_csv(rf'{DATA}\media_meta.csv', encoding='utf-8-sig')
si = pd.read_csv(rf'{DATA}\screenshots_index.csv', encoding='utf-8-sig')
avm = pd.read_csv(rf'{DATA}\auto_visual_metrics.csv', encoding='utf-8-sig')

# E 批附加字段（分组/平台主穿透率/付费占比/直播账号）来源：target_table.csv（E 批来源与核验 sheet 解析）
e_extra = tt[['fid', '分组_E', '平台主穿透率_E', '付费占比_E', '直播账号_E', 'traffic_proxy', 'sales_attrib']].rename(columns={
    '分组_E': 'e_group', '平台主穿透率_E': 'e_platform_pen', '付费占比_E': 'paid_ratio',
    '直播账号_E': 'e_live_account2', 'traffic_proxy': 'traffic_proxy_t', 'sales_attrib': 'sales_attrib_t'})

# E 批直播日期：直接读原始 xlsx 来源与核验 sheet
import openpyxl
edate = {}
for fid in range(43, 55):
    fs = [f for f in glob.glob(os.path.join(RAW, str(fid), '*.xlsx')) if not os.path.basename(f).startswith('~$')]
    if not fs:
        continue
    wb = openpyxl.load_workbook(fs[0], data_only=True)
    if '来源与核验' in wb.sheetnames:
        ws = wb['来源与核验']
        v = ws.cell(row=2, column=3).value
        grp = ws.cell(row=2, column=2).value
        edate[fid] = (str(v)[:10], grp)
p('E批直播日期(来源与核验):', edate)

# ---------------------------------------------------------------- S1 overview
p('=' * 70); p('S1 总览'); p('=' * 70)
p('n samples =', len(mv))
p('batch counts:\n', mv.groupby('batch').size())
p('\n品牌计数:\n', mv.brand.value_counts().to_string())
p('\n原始品类计数:\n', mv.category.value_counts().to_string())
p('\n时长 desc:', desc(mm.duration_s))
_mm_b = mm.merge(mv[['fid', 'batch']], on='fid', how='left', suffixes=('', '_mv'))
p('时长 by batch:\n', _mm_b.groupby('batch').duration_s.apply(desc).to_string())
p('\n价格 mid desc:', desc(mv.price_mid))
p('\nE批直播日期范围:', sorted({v[0] for v in edate.values()}))
ed = mv.loc[mv.batch == 'E', ['fid', 'brand', 'e_sku_price_raw', 'e_avg_price_tier']]
ed = ed.merge(e_extra, on='fid', how='left')
ed['live_date'] = ed.fid.map(lambda f: edate.get(f, ('', ''))[0])
p(ed[['fid', 'brand', 'live_date', 'e_group', 'e_platform_pen', 'paid_ratio', 'e_live_account2']].to_string(index=False))
p('\nE批采集日期:', mv.loc[mv.batch == 'E', 'e_collect_date'].dropna().unique())
p('E批直播账号计数:\n', pd.Series([v for v in ed.e_live_account2]).value_counts().to_string())

# ---------------------------------------------------------------- S2 coverage
p('\n' + '=' * 70); p('S2 素材覆盖'); p('=' * 70)
cov = []
for fid in range(1, 55):
    folder = os.path.join(RAW, str(fid))
    files = glob.glob(os.path.join(folder, '**', '*'), recursive=True)
    files = [f for f in files if os.path.isfile(f)]
    exts = [os.path.splitext(f)[1].lower() for f in files]
    cov.append(dict(fid=fid,
                    txt=int('.txt' in exts),
                    zip=int('.zip' in exts),
                    png=sum(1 for e in exts if e == '.png'),
                    jpg=sum(1 for e in exts if e == '.jpg'),
                    xlsx=sum(1 for e in exts if e == '.xlsx'),
                    mp4=int('.mp4' in exts),
                    n_files=len(files)))
cov = pd.DataFrame(cov)
cov['batch'] = mv.set_index('fid').loc[cov.fid, 'batch'].values
p(cov.groupby('batch')[['txt', 'zip', 'png', 'jpg', 'xlsx', 'mp4', 'n_files']].sum().to_string())
p('\n无txt:', cov[cov.txt == 0].fid.tolist())
p('无zip:', cov[cov.zip == 0].fid.tolist())
p('png>0:', cov[cov.png > 0].fid.tolist())
p('\nmedia_meta 帧来源计数:\n', mm.frame_source.value_counts().to_string())
p('media_meta 统一帧数 desc:', desc(mm.n_frames_unified), ' 合计', mm.n_frames_unified.sum())
p('zip_ok 计数:\n', mm.zip_ok.value_counts().to_string())
p('mp4 总大小 MB: %.2f' % mm.mp4_size_mb.sum())
p('\ncontact_sheets 文件数:', len(glob.glob(rf'{DATA}\contact_sheets\*.jpg')))
p('frames 子目录数:', len([d for d in glob.glob(rf'{DATA}\frames\*') if os.path.isdir(d)]))
p('transcripts json 数:', len(glob.glob(rf'{DATA}\transcripts\*.json')) - 1)
p('screenshots_index 行数:', len(si), ' 页面类型:\n', si.page_type.value_counts().to_string())
p('auto_visual_metrics 行数:', len(avm), ' windows:', avm.window.unique().tolist())

# ---------------------------------------------------------------- S3 xlsx pen per batch
p('\n' + '=' * 70); p('S3 xlsx「所关联直播短视频穿透率」原值按批次'); p('=' * 70)
for b, g in mv.groupby('batch'):
    p(f'{b} (n={len(g)}):', desc(g.penetration_num))
p('\nmetric_type 计数:\n', mv.metric_type.value_counts().to_string())
p('\nmetric_confidence / target_valid 交叉:\n', pd.crosstab(mv.metric_confidence, mv.target_valid).to_string())
p('\nusability_grade 计数:\n', mv.usability_grade.value_counts().to_string())
p('\ndata_flags 出现样本:\n', mv.loc[mv.data_flags.notna(), ['fid', 'data_flags']].to_string())
p('\npercent_str 样本:', mv[mv.data_flags.fillna('').str.contains('percent_str')].fid.tolist())
p('dei 非空行数:', mv.dei.notna().sum(), ' dei_rank 非空:', mv.dei_rank.notna().sum())

# ---------------------------------------------------------------- merge L1 flag
df = mv.merge(tv[['fid', 'y_share', 'y_share_source', 'y_share_conf', 'primary_fit',
                  'weak_label', 'exclude_reason', 'platform_pen_shot', 'badge', 'badge_value',
                  'live_sales', 'live_units', 'live_exp', 'baseline_views', 'live_duration_s',
                  'followers', 'avg_online', 'peak_online', 'avg_stay_s', 'new_fans',
                  'follow_rate', 'interaction_rate', 'product_count', 'uv_value',
                  'conversion_rate', 'rpm_shot', 'video_share_shot', 'video_sales_inc',
                  'video_sales_amt_inc', 'plan_info']],
            on='fid', how='left')
df = df.rename(columns={'y_share': 'y_share_v2', 'primary_fit': 'is_L1', 'weak_label': 'is_weak'})
df = df.drop(columns=['e_group', 'paid_ratio', 'e_platform_penetration', 'e_live_account'], errors='ignore')
df = df.merge(e_extra, on='fid', how='left')
df['duration_s'] = df.fid.map(mm.set_index('fid')['duration_s'])
df['rpm_xlsx'] = df['rpm_num']

L1 = df[df.is_L1 == 1].copy()
E = df[df.batch == 'E'].copy()
A = df[(df.batch == 'A')].copy()
C = df[(df.batch == 'C')].copy()

p('\n' + '=' * 70); p('S4 L1 高置信子集 (n=%d)' % len(L1)); p('=' * 70)
p('fid:', L1.fid.tolist())
p('批次分布:\n', L1.batch.value_counts().to_string())
p('y_share desc:', desc(L1.y_share_v2))
p('platform_pen_shot 非空:', L1.platform_pen_shot.notna().sum())
l1tab = L1[['fid', 'batch', 'brand', 'category', 'duration_s', 'exposure_num', 'live_views_num',
            'y_share_v2', 'platform_pen_shot', 'price_mid', 'rpm_xlsx', 'sales_mid', 'y_share_source']].copy()
l1tab['duration_s'] = mm.set_index('fid').loc[l1tab.fid, 'duration_s'].values
p(l1tab.sort_values('y_share_v2', ascending=False).to_string(index=False))

p('\n-- L1 Spearman (y_share vs) --')
for col, lab in [('exposure_num', '曝光量(xlsx短视频曝光)'), ('duration_s', '时长s'),
                 ('platform_pen_shot', '平台穿透率(截图/核验sheet)'), ('price_mid', '价格中值'),
                 ('rpm_xlsx', 'RPM'), ('live_views_num', '直播观看人次'),
                 ('sales_mid', '销量中值'), ('paid_ratio', '付费占比(E批内)')]:
    rho, pv, n = sp(L1.y_share_v2, L1[col])
    ci = boot_sp(L1.y_share_v2, L1[col]) if np.isfinite(rho) and n >= 5 else [np.nan, np.nan]
    p(f'  {lab:24s} rho={rho:+.3f} p={pv:.4f} n={n}  95%CI[{ci[0]:+.2f},{ci[1]:+.2f}]')
p('-- L1 Pearson --')
for col, lab in [('exposure_num', '曝光量'), ('duration_s', '时长s'),
                 ('platform_pen_shot', '平台穿透率'), ('price_mid', '价格中值'), ('rpm_xlsx', 'RPM')]:
    r, pv, n = pe(L1.y_share_v2, L1[col])
    p(f'  {lab:22s} r={r:+.3f} p={pv:.4f} n={n}')
p('-- L1 log exposure spearman --')
r, pv, n = sp(L1.y_share_v2, np.log10(L1.exposure_num.clip(lower=1)))
p(f'  log10曝光 rho={r:+.3f} p={pv:.4f} n={n}')
p('-- L1 平台穿透率 vs 曝光 --')
r, pv, n = sp(L1.platform_pen_shot, L1.exposure_num.clip(lower=1))
p(f'  rho={r:+.3f} p={pv:.4f} n={n}')

# ---------------------------------------------------------------- S5 E batch
p('\n' + '=' * 70); p('S5 E 批 (n=12) 内部'); p('=' * 70)
for col in ['y_share_v2', 'platform_pen_shot', 'paid_ratio', 'exposure_num', 'duration_s',
            'rpm_xlsx', 'price_mid', 'sales_mid', 'live_views_num']:
    p(f'  {col:22s}', desc(E[col]))
E['ratio_pen_over_share'] = E.platform_pen_shot / E.y_share_v2
p('  平台穿透率/视频占比 比值 desc:', desc(E.ratio_pen_over_share))
p('\n-- E批 Pearson / Spearman (y_share vs) --')
for col, lab in [('platform_pen_shot', '平台穿透率'), ('paid_ratio', '付费占比'),
                 ('exposure_num', '曝光量'), ('duration_s', '时长s'), ('rpm_xlsx', 'RPM'),
                 ('price_mid', '价格中值'), ('sales_mid', '销量中值')]:
    r, pv, n = pe(E.y_share_v2, E[col]); rho, pv2, _ = sp(E.y_share_v2, E[col])
    p(f'  {lab:10s} pearson r={r:+.3f} p={pv:.4f} | spearman rho={rho:+.3f} p={pv2:.4f} n={n}')
p('\n-- E批 平台穿透率 vs 付费占比 --')
r, pv, n = pe(E.platform_pen_shot, E.paid_ratio); rho, pv2, _ = sp(E.platform_pen_shot, E.paid_ratio)
p(f'  pearson r={r:+.3f} p={pv:.4f} | spearman rho={rho:+.3f} p={pv2:.4f} n={n}')

p('\n-- E批 分组画像 (n=4 each) --')
E['grp'] = E.e_group
gcols = ['y_share_v2', 'platform_pen_shot', 'paid_ratio', 'exposure_num', 'duration_s',
         'rpm_xlsx', 'price_mid', 'sales_mid', 'live_views_num']
prof = E.groupby('grp')[gcols].agg(['median', 'mean', 'min', 'max'])
p(prof.to_string())
p('\n按分组中文排序: 高>中>低')
for gname in ['高', '中', '低']:
    g = E[E.grp == gname]
    p(f'  {gname}组 fids={g.fid.tolist()} brands={g.brand.tolist()}')
    p('    y_share:', [round(v, 4) for v in g.y_share_v2.tolist()])
    p('    platform_pen:', [round(v, 4) for v in g.platform_pen_shot.tolist()])
    p('    paid_ratio:', [round(v, 4) for v in g.paid_ratio.tolist()])

p('\n-- 部分相关: y_share × platform_pen 控制 paid_ratio (E批) --')
rk = (E[['y_share_v2', 'platform_pen_shot', 'paid_ratio']]
      .rank().values)
rho_yx = np.corrcoef(rk[:, 0], rk[:, 1])[0, 1]
rho_yz = np.corrcoef(rk[:, 0], rk[:, 2])[0, 1]
rho_xz = np.corrcoef(rk[:, 1], rk[:, 2])[0, 1]
partial = (rho_yx - rho_yz * rho_xz) / np.sqrt((1 - rho_yz ** 2) * (1 - rho_xz ** 2))
p(f'  r(y,x)={rho_yx:+.3f} r(y,z)={rho_yz:+.3f} r(x,z)={rho_xz:+.3f} -> partial={partial:+.3f}')

# ---------------------------------------------------------------- S6 weak labels
p('\n' + '=' * 70); p('S6 A/C 弱标签 & 排除样本'); p('=' * 70)
p('A批 y_share(原列):', desc(A.y_share_v2))
p('A批 曝光:', desc(A.exposure_num), ' 时长:', desc(mm.set_index('fid').loc[A.fid, 'duration_s']))
p('C批26-30 y_share(原列):', desc(C[C.fid != 25].y_share_v2))
p('25号原值:', tv.loc[tv.fid == 25, ['xlsx_pen_raw', 'y_share']].to_dict('records'))
B = df[df.batch == 'B']
p('B批原列(平台穿透率):', desc(B.penetration_num))
p('B15 截图视频值:', tv.loc[tv.fid == 15, 'y_share'].tolist(), ' xlsx:', tv.loc[tv.fid == 15, 'xlsx_pen_raw'].tolist())
D = df[df.batch == 'D']
p('D31-34 原列/Y:', tv.loc[tv.fid.isin([31, 32, 33, 34]), ['fid', 'xlsx_pen_raw', 'y_share', 'y_share_source']].to_string(index=False))
p('D35-42 原列(badge):', tv.loc[tv.fid.isin(range(35, 43)), ['fid', 'xlsx_pen_raw', 'badge', 'badge_value']].to_string(index=False))
p('\ny_share 非空总数:', df.y_share_v2.notna().sum(), ' 主拟合:', L1.shape[0],
  ' 弱标签:', int(df.is_weak.sum()))

# ---------------------------------------------------------------- S7 RPM audit
p('\n' + '=' * 70); p('S7 RPM 口径审计 (E批)'); p('=' * 70)
E2 = E.fillna({'sales_mid': np.nan})
E2['gmv_units_price'] = E2.sales_mid * E2.price_mid
E2['gmv_if_gpm'] = E2.rpm_xlsx * E2.live_views_num / 1000
E2['ratio'] = E2.gmv_units_price / E2.gmv_if_gpm
E2['implied_live_hours'] = E2.gmv_units_price / E2.rpm_xlsx / 60
p(E2[['fid', 'sales_mid', 'price_mid', 'gmv_units_price', 'rpm_xlsx', 'live_views_num',
      'gmv_if_gpm', 'ratio', 'implied_live_hours']].round(2).to_string(index=False))
p('比值 desc:', desc(E2.ratio), ' 隐含直播时长h desc:', desc(E2.implied_live_hours))
p('全样本 RPM desc:', desc(mv.rpm_num))

# ---------------------------------------------------------------- S8 anomalies
p('\n' + '=' * 70); p('S8 异常清单'); p('=' * 70)
p('曝光<1000 样本:')
p(mv.loc[mv.exposure_num < 1000, ['fid', 'batch', 'exposure_num', 'penetration_num', 'target_valid']].to_string(index=False))
p('\n曝光<500 数:', int((mv.exposure_num < 500).sum()), ' <1000 数:', int((mv.exposure_num < 1000).sum()))
p('\nB批 sales 单位(应为销售额):', mv.loc[mv.batch == 'B', ['fid', 'sales_raw', 'sales_unit']].head(12).to_string(index=False))
p('\n销售区间宽度全样本:')
mv['sales_width'] = mv.sales_high - mv.sales_low
p('  区间宽度>0 样本数:', int((mv.sales_width > 0).sum()), '/54')
p('\n价格区间字符串异常:', mv.loc[mv.price_range_raw.astype(str).str.contains('--', regex=False), ['fid', 'price_range_raw']].to_string(index=False))
p('\nD32 xlsx vs 截图:', tv.loc[tv.fid == 32, ['xlsx_pen_raw', 'y_share', 'platform_pen_shot', 'video_share_shot']].to_dict('records'))

# ---------------------------------------------------------------- S9 correlations all/A-D for context
p('\n' + '=' * 70); p('S9 全样本/批次内辅助相关'); p('=' * 70)
AD = df[df.batch.isin(['A', 'B', 'C', 'D'])].copy()
AD['dur'] = mm.set_index('fid').loc[AD.fid, 'duration_s'].values
p('A-D n=%d 时长 vs 原列:' % len(AD), sp(AD.dur, AD.penetration_num))
p('A-D 曝光 vs 原列:', sp(np.log10(AD.exposure_num.clip(lower=1)), AD.penetration_num))
p('全54 时长 vs 原列:', sp(mm.duration_s, mv.penetration_num))
p('E批 时长 vs y_share:', sp(mm.set_index('fid').loc[E.fid, 'duration_s'], E.y_share_v2))
p('E批 时长 vs platform_pen:', sp(mm.set_index('fid').loc[E.fid, 'duration_s'], E.platform_pen_shot))
p('L1 时长 vs y_share (D+B only):', sp(mm.set_index('fid').loc[L1[L1.batch != 'E'].fid, 'duration_s'], L1[L1.batch != 'E'].y_share_v2))

# ---------------------------------------------------------------- S9b brand/account concentration & sensitivity
p('\n' + '=' * 70); p('S9b 品牌/账号集中度、弱标签、敏感性'); p('=' * 70)
p('L1 品牌计数:\n', L1.brand.value_counts().to_string())
p('\nE批 品牌计数:\n', E.brand.value_counts().to_string())
p('\nA批 品牌计数:\n', A.brand.value_counts().to_string())
p('\nL1 traffic_proxy=观看人次×y_share desc:', desc(L1.baseline_views * L1.y_share_v2))
tp = L1[['fid', 'batch', 'brand', 'baseline_views', 'y_share_v2']].copy()
tp['traffic_proxy'] = tp.baseline_views * tp.y_share_v2
p(tp.sort_values('traffic_proxy', ascending=False).head(8).to_string(index=False))
p('\nD批 视频引导销量/销售额增量:')
p(df.loc[df.fid.isin([31, 32, 33, 34]), ['fid', 'video_sales_inc', 'video_sales_amt_inc', 'plan_info']].to_string(index=False))
p('\nA批 y_share vs 曝光:', sp(A.y_share_v2, A.exposure_num), ' vs 时长:', sp(A.y_share_v2, mm.set_index('fid').loc[A.fid, 'duration_s']))
C5 = C[C.fid != 25]
p('C批(26-30) y_share vs 曝光:', sp(C5.y_share_v2, C5.exposure_num), ' vs 时长:', sp(C5.y_share_v2, mm.set_index('fid').loc[C5.fid, 'duration_s']))
p('弱标签合并(A+C n=17) y vs 曝光:', sp(df[df.is_weak == 1].y_share_v2, df[df.is_weak == 1].exposure_num))
# sensitivity: exclude exposure<1000 in L1
L1ok = L1[L1.exposure_num >= 1000]
p('\nL1 剔除曝光<1000(47,51) 后 n=%d:' % len(L1ok))
for col, lab in [('exposure_num', '曝光'), ('duration_s', '时长'), ('platform_pen_shot', '平台穿透率'), ('price_mid', '价格')]:
    p(f'  {lab}: ', sp(L1ok.y_share_v2, L1ok[col]))
p('L1 仅 E (n=12) y vs price:', sp(E.y_share_v2, E.price_mid))
p('L1 仅 E (n=12) y vs exposure:', sp(E.y_share_v2, E.exposure_num))
p('L1 仅 D+B (n=5) y vs exposure:', sp(L1[L1.batch != 'E'].y_share_v2, L1[L1.batch != 'E'].exposure_num))
p('L1 仅 D+B (n=5) y vs 时长:', sp(L1[L1.batch != 'E'].y_share_v2, mm.set_index('fid').loc[L1[L1.batch != 'E'].fid, 'duration_s']))
# E group paid ratio / platform pen means
p('\nE组均值: y_share / platform_pen / paid_ratio / rpm / exposure / duration')
gp = E.groupby('e_group').agg(
    y=('y_share_v2', 'mean'), pen=('platform_pen_shot', 'mean'), paid=('paid_ratio', 'mean'),
    rpm=('rpm_xlsx', 'mean'), exp=('exposure_num', 'mean'), dur=('duration_s', 'mean'), n=('fid', 'size'))
p(gp.to_string())
p('\nE paid_ratio desc:', desc(E.paid_ratio))
p('E paid vs y:', pe(E.paid_ratio, E.y_share_v2), sp(E.paid_ratio, E.y_share_v2))
p('E paid vs platform_pen:', pe(E.paid_ratio, E.platform_pen_shot), sp(E.paid_ratio, E.platform_pen_shot))
p('E paid vs price:', pe(E.paid_ratio, E.price_mid), sp(E.paid_ratio, E.price_mid))
p('L1 内 E12 y vs paid:', sp(E.y_share_v2, E.paid_ratio))

# ---------------------------------------------------------------- S10 build master_dataset.csv
p('\n' + '=' * 70); p('S10 构建 master_dataset'); p('=' * 70)
dur_map = mm.set_index('fid')['duration_s']
cat_fix = {25: '面膜(非底妆)', 31: '气垫', 34: '唇蜜', 36: '粉饼', 37: '粉饼', 41: '水乳', 42: '遮瑕膏'}


def status(row):
    if row['is_L1'] == 1:
        return 'L1_主目标'
    if row['is_weak'] == 1 and row['batch'] == 'A':
        return 'L2_弱标签(A)'
    if row['is_weak'] == 1 and row['batch'] == 'C':
        return 'L3_弱标签(C)'
    return 'EXCLUDED'


df['duration_meta_s'] = df.fid.map(dur_map)
df['category_checked'] = [cat_fix.get(f, c) for f, c in zip(df.fid, df.category)]
df['target_status'] = df.apply(status, axis=1)
df['has_txt'] = df.fid.isin(cov.loc[cov.txt == 1, 'fid']).astype(int)
df['has_frame_zip'] = df.fid.isin(cov.loc[cov.zip == 1, 'fid']).astype(int)
df['n_png'] = df.fid.map(cov.set_index('fid').png)
df['n_jpg'] = df.fid.map(cov.set_index('fid').jpg)
df['live_date'] = df.fid.map(lambda f: edate.get(f, ('', ''))[0])
df['traffic_proxy'] = df.baseline_views * df.y_share_v2


def row_note(r):
    notes = []
    if r['target_status'] == 'EXCLUDED':
        er = str(r['exclude_reason'])
        if '平台穿透率' in er:
            notes.append('xlsx=平台穿透率(直播间指标)')
        elif '付费/feed' in er:
            notes.append('xlsx=付费/feed来源占比')
        elif '对标' in er:
            notes.append('xlsx为同品牌对标且为面膜')
        else:
            notes.append(er)
    if r['fid'] == 32:
        notes.append('xlsx 0.439与截图不符，Y取截图视频51.6%')
    if pd.notna(r['exposure_num']) and r['exposure_num'] < 1000:
        notes.append('短视频曝光<1000异常')
    if r['category_checked'] != r['category']:
        notes.append('品类已修正')
    if r['usability_grade'] == 'C':
        notes.append('可用性C')
    return '；'.join(notes)


df['row_note'] = df.apply(row_note, axis=1)

out = pd.DataFrame({
    'fid': df.fid, 'batch': df.batch, 'brand': df.brand,
    'category_raw': df.category, 'category_checked': df.category_checked,
    'duration_s': df.duration_meta_s,
    'price_band': df.price_band, 'price_mid': df.price_mid,
    'exposure_xlsx': df.exposure_num, 'live_views_xlsx': df.live_views_num,
    'sales_xlsx_mid': df.sales_mid, 'sales_xlsx_unit': df.sales_unit,
    'rpm_xlsx': df.rpm_num,
    'xlsx_pen_raw': df.penetration_num,
    'metric_type': df.metric_type, 'metric_confidence': df.metric_confidence,
    'y_share': df.y_share_v2, 'y_share_source': df.y_share_source,
    'y_share_conf': df.y_share_conf,
    'target_status': df.target_status,
    'is_L1': df.is_L1, 'is_weak_label': df.is_weak,
    'exclude_reason': df.exclude_reason,
    'platform_pen': df.platform_pen_shot,
    'paid_ratio': df.paid_ratio,
    'baseline_views': df.baseline_views,
    'traffic_proxy': df.traffic_proxy,
    'live_sales_shot': df.live_sales, 'live_units_shot': df.live_units,
    'live_exp_shot': df.live_exp,
    'badge': df.badge, 'badge_value': df.badge_value,
    'video_share_shot': df.video_share_shot,
    'video_sales_inc': df.video_sales_inc, 'video_sales_amt_inc': df.video_sales_amt_inc,
    'e_group': df.e_group, 'e_live_account': df.e_live_account2, 'live_date': df.live_date,
    'usability_grade': df.usability_grade,
    'has_txt': df.has_txt, 'has_frame_zip': df.has_frame_zip,
    'n_png': df.n_png, 'n_jpg': df.n_jpg,
    'data_flags': df.data_flags, 'row_note': df.row_note,
})
out.to_csv(rf'{OUTDIR}\master_dataset.csv', index=False, encoding='utf-8-sig')
p('master_dataset.csv 写入:', out.shape)
p('列非空率:')
p((out.notna().mean().round(4) * 100).to_string())

# ---------------------------------------------------------------- S11 appendix text
p('\n' + '=' * 70); p('S11 附录总表行'); p('=' * 70)
def fmt_status(fid):
    r = df[df.fid == fid].iloc[0]
    return r.target_status


app = []
for _, r in out.iterrows():
    app.append(
        f"{int(r.fid)}|{r.batch}|{r.brand}|{r.category_checked}|"
        f"{'' if pd.isna(r.duration_s) else format(r.duration_s, '.0f')}|"
        f"{'' if pd.isna(r.exposure_xlsx) else format(r.exposure_xlsx, '.0f')}|"
        f"{'' if pd.isna(r.xlsx_pen_raw) else format(r.xlsx_pen_raw, '.4f')}|"
        f"{'' if pd.isna(r.y_share) else format(r.y_share, '.4f')}|"
        f"{r.target_status}|"
        f"{'' if pd.isna(r.platform_pen) else format(r.platform_pen, '.4f')}|"
        f"{'' if pd.isna(r.price_mid) else format(r.price_mid, '.1f')}|"
        f"{r.usability_grade}|{r.row_note}"
    )
p('fid|batch|brand|category|dur_s|exposure|xlsx_pen|y_share|status|platform_pen|price_mid|grade|note')
for line in app:
    p(line)

OUT.close()
print('DONE ->', rf'{OUTDIR}\statistics_snapshot.txt')
