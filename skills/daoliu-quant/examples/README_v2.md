# v2 多因子端到端样例（43 / 47 / 53 / 31 / 15）

> 命令：`python scripts/pipeline.py --engine v2 --input assets/examples/example_input_{fid}.json --outdir examples/outputs_v2/{fid}`
> 输出：07_classify.json / 08_score_v2.json / 09_advice_v2.json / report.md / report.html / manifest / log。
> DEI = Σ W_d|k × Z_d（4 效果维度）；权重为占位版（TODO model_spec_v2），仅框架演示/内部排序。

| fid | Y | 真实档位 | 内容形态 | 导流意图 | DEI | 分档 | coverage | ±20% 区间 | 建议数 | 报告 |
|---|---:|---|---|---|---:|---|---:|---|---:|---|
| 43 | 42.3% | 高 | K1 利益机制型 | B1 | **55.81** | A A-优秀 | 1.0 | [54.47, 56.96] | 5 | [HTML](outputs_v2/43/report.html) |
| 47 | 20.8% | 中 | K2 效果证明型 | A | **51.62** | B B-合格 | 1.0 | [50.01, 53.07] | 5 | [HTML](outputs_v2/47/report.html) |
| 53 | 13.7% | 低 | K5 真人种草型 | A | **47.23** | B B-合格 | 1.0 | [46.43, 48.16] | 6 | [HTML](outputs_v2/53/report.html) |
| 31 | 49.4% | — | K2 效果证明型 | A | **70.25** | S S-标杆 | 1.0 | [69.69, 70.73] | 4 | [HTML](outputs_v2/31/report.html) |
| 15 | 33.8% | — | K1 利益机制型 | A | **60.78** | A A-优秀 | 1.0 | [59.75, 61.9] | 5 | [HTML](outputs_v2/15/report.html) |

## 与 v1 的差异

- v1：2 维评分卡（0.80×钩子力 + 0.20×画面说服力）→ 87.04/62.70/55.62/74.36/82.36（S/D/D/A/S）。
- v2：先分类（K×意图）→ 4 效果维度（份额/效率/规模承接/流量能力）→ 类别条件化权重 → DEI。
- 无实测指标时 v2 的 4 维度由内容因子代理（source=proxy/blend），本样例只有付费占比/曝光/穿透率等上下文可算部分实测；
  因此 v2 DEI 与 v1 分数不可直接比较，二者回答的问题不同（v1 内容导流力排序；v2 多因子框架下 DEI 综合展示）。
- 类别与意图由规则法判定；K1-K6 与 A/B/C 的置信度/证据在 07_classify.json 中可审计。

