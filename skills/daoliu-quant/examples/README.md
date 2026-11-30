# 端到端样例（真实样本 43 / 47 / 53 / 31 / 15）

> 输入：`../assets/examples/example_input_{fid}.json`（真实文案 + 人工 rubric 编码特征）；
> 输出：每个 fid 一个目录（report.md / report.html / 01-06 中间产物 / manifest / pipeline_log）。
> 预测分档 vs 真实档位：真实档位来自样本人工分组（E 批高/中/低）或 L1 口径推断；
> **中/低档不可分、跨批外推失败**是模型的已知边界，见 VALIDATION.md。

| fid | Y（视频引流占比） | 真实档位 | modeler 分 | modeler 分档 | 本 skill 分 | 本 skill 分档 | 分档→真实 | 置信度 | 建议数 | 输出 |
|---|---:|---|---:|---|---:|---|---|---|---:|---|
| 43 | 42.3% | 高 | 87.05 | S | **87.04** | **S** | ✓ | high | 8 | [examples\outputs\43](outputs/43/report.html) |
| 47 | 20.8% | 中 | 62.7 | D | **62.7** | **D** | ✗ | high | 3 | [examples\outputs\47](outputs/47/report.html) |
| 53 | 13.7% | 低 | 55.62 | D | **55.62** | **D** | ✓ | high | 8 | [examples\outputs\53](outputs/53/report.html) |
| 31 | 49.4% | — | 74.35 | A | **74.36** | **A** | — | high | 8 | [examples\outputs\31](outputs/31/report.html) |
| 15 | 33.8% | — | 82.37 | S | **82.36** | **S** | — | high | 5 | [examples\outputs\15](outputs/15/report.html) |

## 结论（诚实版）

- 43（E 批高，Y=42.3%）→ S-标杆，与人工高组一致；钩子力 89、画面说服力 79.25。
- 47（E 批中，Y=20.8%）→ D-待优化；53（E 批低，Y=13.7%）→ D。中/低档都被压到 D：模型对中/低档**不可分**。
- 31（D 批，Y=49.4%）→ A；15（B 批，Y=33.8%，口径为截图视频胶囊）→ S。跨批（D/B）分数与 truth 方向不一致（15 高分但 Y 中位），
  说明模型**只在 E 批同口径内校准**，跨批外推未通过（与 modeler HANDOFF 一致）。
- 所有样例 `calibration_status=provisional`，分数用于内部排序/诊断，不对外承诺预测精度。

## 运行命令
```bash
python scripts/pipeline.py --input assets/examples/example_input_43.json --outdir examples/outputs/43
python scripts/pipeline.py --input assets/examples/example_input_47.json --outdir examples/outputs/47
python scripts/pipeline.py --input assets/examples/example_input_53.json --outdir examples/outputs/53
python scripts/pipeline.py --input assets/examples/example_input_31.json --outdir examples/outputs/31
python scripts/pipeline.py --input assets/examples/example_input_15.json --outdir examples/outputs/15
```
