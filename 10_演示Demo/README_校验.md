# 成片校验报告（自动生成）

对象：`I:\bid\dataanalysis\deliverables\10_演示Demo\LIVEFLOW_产品演示.mp4`

| 校验项 | 结果 | 实测 |
|---|---|---|
| 时长 100–120s | **PASS** | 110.02s |
| 分辨率 1920×1080 | **PASS** | 1920x1080 |
| 帧率 30fps | **PASS** | 30.0fps |
| 视频编码 H.264 High | **PASS** | h264 / High |
| 音轨 AAC 44.1k stereo | **PASS** | aac / 44100Hz / 2ch |
| 体积 ≤60MB | **PASS** | 33.79 MB |
| 总响度约 -19 LUFS | **PASS** | -19.4 LUFS |
| 真峰值 ≤ -1.5 dBTP | **PASS** | -1.5 dBTP |
| 无黑帧 | **PASS** | 0 段 |
| 无长时间静帧 | **PASS** | 0 段 |
| BGM 低于旁白 12–22dB | **PASS** | 旁白段 -23.7 dBFS / 场景间隙(BGM) -36.9 dBFS，差 13.2 dB |

## ffmpeg 探测（完整输出）

```
Input #0, mov,mp4,m4a,3gp,3g2,mj2, from 'I:\bid\dataanalysis\deliverables\10_婕旂ずDemo\LIVEFLOW_浜у搧婕旂ず.mp4':
  Metadata:
    major_brand     : isom
    minor_version   : 512
    compatible_brands: isomiso2avc1mp41
    encoder         : Lavf58.45.100
  Duration: 00:01:50.02, start: 0.000000, bitrate: 2456 kb/s
    Stream #0:0(und): Video: h264 (High) (avc1 / 0x31637661), yuv420p(tv, bt709), 1920x1080, 2256 kb/s, 30 fps, 30 tbr, 15360 tbn, 60 tbc (default)
    Metadata:
      handler_name    : VideoHandler
    Stream #0:1(und): Audio: aac (LC) (mp4a / 0x6134706D), 44100 Hz, stereo, fltp, 192 kb/s (default)
    Metadata:
      handler_name    : SoundHandler
At least one output file must be specified
```

## EBU R128（loudnorm 分析）

```json
{
 "I": -19.45,
 "LRA": 10.8,
 "TP": -1.5,
 "thresh": -31.16,
 "target_offset": 0.57
}
```

## 段落电平抽样（astats RMS）

| 区间 | 内容 | RMS |
|---|---|---|
| 33.0s 起 2s | 旁白段 | -25.3 dBFS |
| 40.0s 起 2s | 旁白段 | -26.8 dBFS |
| 56.0s 起 2s | 旁白段 | -23.8 dBFS |
| 70.0s 起 2s | 旁白段 | -23.4 dBFS |
| 85.0s 起 2s | 旁白段 | -21.0 dBFS |
| 96.0s 起 2s | 旁白段 | -21.6 dBFS |
| 30.40s 起 1.00s | 场景间隙（仅 BGM，duck 复位） | -41.2 dBFS |
| 53.00s 起 0.50s | 场景间隙（仅 BGM，duck 复位） | -38.6 dBFS |
| 63.45s 起 0.45s | 场景间隙（仅 BGM，duck 复位） | -30.8 dBFS |

## 混音参数

- 旁白逐句 TTS，句内峰值归一 0.90；BGM 程序合成，增益 −23dB；旁白处 duck **−7.5dB**（包络触发）；
- 混音后 EBU R128 归一：目标 −19 LUFS / −1.5 dBTP / LRA 11；AAC 192kbps 44.1kHz 立体声；
- 无黑帧/静帧（blackdetect d=0.15 pix_th=0.08；freezedetect n=0.0008 d=1.2）。

## 文件指纹

| 项 | 值 |
|---|---|
| 文件 | `LIVEFLOW_产品演示.mp4` |
| 大小 | 33789660 字节（33.79 MB） |
| 时长 | 110.02 秒 |
| SHA256 | `b8834078062865e68894ee3c9f9125e3f22d5585ee897ffd9ca41aaac3a53d24` |
| 生成时间 | 2026-11-06 21:00:40 |

