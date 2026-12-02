# LIVEFLOW 客户版 · 产品演示视频（Demo）

本目录是 **Round5 客户版产品演示视频** 的完整交付：成片 + 分镜旁白 + 素材清单 + 复现说明 + 高光图。

## 交付内容

| 文件 | 说明 |
|---|---|
| `LIVEFLOW_产品演示.mp4` | 成片：1920×1080 / 30fps / H.264 High / AAC 44.1k stereo / 110.0s |
| `分镜与旁白.md` | 8 个场景（9 个时间块）的时间/画面/旁白/字幕/出处截图 + 逐句字幕时间轴 |
| `素材清单.md` | 随机抽样 fid（seed 20261106）、数据集来源、3 条原素材分析结果、截图映射 |
| `README.md` | 本文件：怎么来的、怎么复现、怎么改 |
| `assets/` | 1–2 张高光图（成片帧，可作宣传复用） |

## 1. 这条 Demo 讲什么

按客户版产品真实流程走一遍：**填写推广信息 → 生成可照拍脚本 → 拍完/导入素材 → 我的视频批量诊断 → 分层诊断（L1 总览 / L4 改法）→ AI 助手问诊 → 服务商模式对照**，片头片尾品牌字标。

旁白全部为产品能力陈述，**不含成交/ROI 承诺**；量表答案、AI 对话为用户预设的演示输入，界面与数字均为产品真实渲染结果。

## 2. 素材与真实性

- **画面**：全部为产品真实截图，由 `demo-capture` 于 2026-11-06 20:39–20:40 从本机 `http://127.0.0.1:8801` 演示实例采集（`work/product_demo/shot_manifest.json` 记录每张的 URL/状态/SHA256）；未伪造界面、未 PS 数字。
- **随机原素材**：固定种子 `20261106` 从 `data/<fid>/视频.mp4` 抽 3 条（**47 / 49 / 50**），经产品 API 上传 → 批量分析，见 `素材清单.md`。
- **片头/片尾**：品牌字标由脚本程序绘制（六边形 L 标 + LIVEFLOW QUANT STUDIO 字标），背景使用产品自有品牌资产 `deliverables/product/app/web/assets/brand/preview/light-v2-hero-1920x1080.jpg`。
- **BGM**：程序合成（Am–F–C–G 缓慢进行 + 低频 + 空气声），**无第三方音乐素材**，无版权/授权问题；合成方法沿用 Round2 视频音频管线（`work/video/lib/audio.py`）的思路并独立重写。
- **字体**：Windows 系统字体 `Microsoft YaHei`（字幕/中文）、`Segoe UI`（英文），均在 Windows 系统中自带，渲染用 PIL/FreeType 读取，不随交付分发。
- **旁白**：Microsoft Edge `edge-tts` 在线语音合成 `zh-CN-YunxiNeural`（语速 +8%），已转为本地 WAV 混音。

## 3. 复现命令

环境：Windows；bundled Python（含 `Pillow` `numpy` `edge-tts`）；ffmpeg 4.3+。

```powershell
$py = 'C:\Users\TT\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
$ff = 'C:\Program Files\Tecplot\Tecplot 360 EX 2024 R1\bin\ffmpeg.exe'
cd I:\bid\dataanalysis\work\product_demo\edit

# 0) 采集截图（可选；需先启动产品实例 8801，见 work/product_demo/README.md）
#    node ..\capture_shots.mjs

# 1) 生成旁白 TTS（逐句，缓存到 edit/tts/，打印场景时间轴）
& $py audio.py --mode tts

# 2) 混音：旁白 + 合成 BGM（duck −7.5dB）+ EBU R128 归一（-19 LUFS / TP -1.5dBTP）
& $py audio.py --mode mix

# 3) 抽检关键帧（PNG，确认字幕/字幕安全区/品牌卡）
& $py render.py --mode stills --times 2,8,16,38,60,76,90,107

# 4) 渲染成片（3300 帧 @30fps，6 进程，约 2–4 分钟）
& $py render.py --mode full --workers 6 --crf 20 --out ..\..\..\deliverables\10_演示Demo\LIVEFLOW_产品演示.mp4

# 5) 生成配套文档 + 高光图
& $py make_docs.py

# 6) 校验（时长/分辨率/帧率/音轨/大小/响度）
& $ff -hide_banner -i ..\..\..\deliverables\10_演示Demo\LIVEFLOW_产品演示.mp4
& $ff -hide_banner -nostats -i ..\..\..\deliverables\10_演示Demo\LIVEFLOW_产品演示.mp4 -af ebur128=peak=true -f null -
```

## 4. 可改参数

| 想改什么 | 改哪里 | 说明 |
|---|---|---|
| 旁白文案 / 字幕 / 高亮词 | `edit/content.py` 的 `SCENES[].cues`（`C(text, sub, hl)`） | `text`=TTS 文本，`sub`=屏幕字幕，`hl`=金色高亮关键词 |
| 场景顺序 / 每个镜头用哪张截图 | `edit/content.py` 的 `SCENES[].shots`（`img=[候选文件名…]`） | 优先取 `work/product_demo/shots/`，缺失自动降级 `deliverables/product/docs/screenshots/round4/` |
| 总时长（100–120s） | `edit/content.py` 的 `TARGET_TOTAL`（默认 110s） | 时长按 TTS 实测自动回填空白/停留 |
| 语速 / 音色 | `edit/audio.py` 的 `RATE`（默认 `+8%`）/ `VOICE`（默认 `zh-CN-YunxiNeural`） | 改后加 `--force` 重生成 TTS |
| BGM 音量 / duck 深度 / 响度 | `edit/audio.py`：`build_mix(bgm_db=-23, duck_db=-7.5)`、`loudnorm(I=-19, TP=-1.5)` | 当前旁白处 BGM 压 −7.5dB，峰值 ≤−1.5dBTP |
| 镜头运动幅度 | `edit/design.py` 的 `_kb()`（`zoom_in` 1.000→1.030 等） | 幅度越大裁切越多，UI 截图建议 ≤1.04 |
| 字幕字号 / 行宽 / 安全区 | `edit/design.py` 的 `SUB_FONT_SIZE / SUB_MAX_W / SUB_BOTTOM` | 每行 ≤18 字由 `wrap_sub(max_chars=18)` 保证 |
| 片头片尾文案 | `edit/design.py` 的 `intro_card()/outro_card()` | 品牌色取自 `design-tokens-v2.css` |
| 编码质量/体积 | `render.py --crf`（默认 20）、`--preset` | crf 越大体积越小；成片需 ≤60MB |

## 5. 校验结果（本次成片）

见 `README_校验.md`（由 `edit/verify.py` 自动生成：ffmpeg 探测、EBU R128 响度、SHA256、8 项 PASS/FAIL）。

## 6. 已知限制

- 演示实例的「DeepSeek 未配置」为真实状态（无 API Key 时离线规则兜底），全片如实呈现；
- 量表答案、AI 对话为 storyboard §2/§3 的**预设输入**，界面渲染与交互为产品真实行为；
- L1/L4 诊断取随机素材 47 的真实分析结果，分档/建议为产品实际计算值，不承诺投放效果；
- 服务商模式画面为产品内部视角（`?provider=1`），客户版默认不可见，片中已明确标注。

