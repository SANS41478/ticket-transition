# 机票转场复刻（黄色吉祥物版）

用代码复刻一条竖屏「登机牌转场」短视频：开场是黄色吉祥物，随后四张登机牌（曼谷 → 首尔 → 巴黎 → 东京）依次从下方飞入、叠在一起，每次换票都卡在 108 BPM 的鼓点上，人物动作做了慢放处理。

画面由 Python（Pillow + NumPy）逐帧合成；配乐脚本会从你自己提供的歌曲里截取一段，变速对齐画面节拍，并叠加转场音效。

- 分辨率 1080×1920，30 fps，共 400 帧，时长约 13.33 秒。
- 画面节奏 108 BPM（一拍约 0.556 秒）。
- 四次换票时间：**4.444 s、6.667 s、8.889 s、11.111 s**（第 8、12、16、20 拍）。
- 开场约 **1.111 s** 和 **2.222 s** 画面四周变暗，配乐在这两处有轻微重音。

## 目录结构

~~~text
.
├── README.md
├── requirements.txt
├── .gitignore
├── ticket_art.py          # 登机牌绘制（纸张、横幅、城市名、条码等）
├── render_v2.py           # 画面渲染：合成 400 帧并编码成视频
├── make_soundtrack.py     # 配乐：截取歌曲片段、变速对齐、转场音效、混音并合入视频
├── fonts/                 # 随仓库附带的字体（SIL OFL 1.1，见 fonts/OFL.txt）
│   ├── NotoSansCJK-Bold.ttc
│   ├── BarlowCondensed-Bold.ttf
│   ├── BarlowCondensed-Medium.ttf
│   └── OFL.txt
├── assets/
│   ├── frames/            # 已抠好背景的角色透明 PNG 序列（渲染时读取）
│   │   ├── k4_intro/      # 开场
│   │   ├── k4_bangkok/
│   │   ├── k4_seoul/
│   │   ├── k4_paris/
│   │   └── k4_tokyo/
│   ├── clips/             # 生成角色动画的原始片段（仅供参考，渲染不需要）
│   └── song.mp3           # 你自己的歌曲放这里（仓库不包含）
└── out/                   # 所有输出（运行后生成）
~~~

## 安装依赖

需要 Python 3.9 或更新版本，以及带 **rubberband** 滤镜的 ffmpeg。

~~~bash
pip install -r requirements.txt
~~~

安装 ffmpeg：

- Ubuntu / Debian：`sudo apt install ffmpeg`
- macOS（Homebrew）：`brew install ffmpeg`
- Windows：从 ffmpeg 官网下载，并把 `ffmpeg`、`ffprobe` 加入 PATH

检查 rubberband 是否可用（制作歌曲配乐时需要）：

~~~bash
ffmpeg -filters | grep rubberband
~~~

如果没有输出，说明当前 ffmpeg 没有编译 librubberband，请换用带 rubberband 的版本。

### 字体

仓库已附带所需字体（Noto Sans CJK Bold 和 Barlow Condensed Bold/Medium，均为 SIL Open Font License 1.1，许可证见 `fonts/OFL.txt`），克隆后无需另外安装。

如果删除了 `fonts/`，程序会依次在系统字体目录中查找同名文件，例如：

- Linux：`/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc`，以及 `/usr/share/fonts` 下任意子目录中的 `BarlowCondensed-Bold.ttf`
- macOS：`~/Library/Fonts`、`/Library/Fonts`
- Windows：`C:\Windows\Fonts`

安装方式示例：Ubuntu / Debian 用 `sudo apt install fonts-noto-cjk`；Barlow Condensed 可从 Google Fonts 下载后放进 `fonts/`。也可以用环境变量直接指定字体文件：`TICKET_FONT_CJK`、`TICKET_FONT_COND_BOLD`、`TICKET_FONT_COND_MEDIUM`。

## 第一步：渲染画面

在仓库根目录运行：

~~~bash
python render_v2.py
~~~

输出：

- `out/frames/f_0000.jpg … f_0399.jpg`：逐帧画面
- `out/beat.wav`：程序合成的 108 BPM 节拍
- `out/ticket_transition_v2.mp4`：画面 + 合成节拍的视频

在本机上完整渲染大约需要 1～2 分钟。

快速检查（只渲染少量帧，不生成视频）：

~~~bash
python render_v2.py --frames 0 30
python render_v2.py --stills 40 133 200 266 360   # 导出几张 PNG 静帧到 out/
~~~

## 第二步：加入歌曲并混入转场音效

**仓库不包含任何歌曲。** 请使用你有权使用的音频文件（例如已获授权的 *If We Ever Broke Up*）。

把歌曲放到 `assets/song.mp3`（也支持 `.wav`、`.m4a`、`.flac` 等 ffmpeg 能读取的格式），然后运行：

~~~bash
python make_soundtrack.py
~~~

或者直接指定路径：

~~~bash
python make_soundtrack.py --song /path/to/your_song.mp3
~~~

输出：

- `out/ticket_transition_song.mp4`：最终成片（画面不变，音轨为歌曲 + 转场音效）
- `out/audio/soundtrack.wav`：混好的音轨
- `out/audio/mix_meta.json`：截取位置、变速比例、响度等信息

### 配乐是怎样对齐的

默认参数是按 *If We Ever Broke Up* 调好的：

1. 歌曲约 116 BPM，画面是 108 BPM。
2. 截取原曲约 **37.757 s ～ 50.171 s**：从副歌前的推进接到第一段副歌。
3. 用 ffmpeg 的 `rubberband` 滤镜把这段放慢到原来的 108/116（约慢 6.9%），**音高保持不变**。
4. 对齐后，第一张机票（4.444 s）正好落在副歌的重拍上（原曲约 **41.895 s**），后面三次换票也落在鼓点上。
5. 叠加转场音效：开场两处轻 accent；第一张机票前有一段上推的呼啸；每次换票前有呼啸声，落地时加重鼓和拍手，随后跟一点纸张摩擦声。音效压在歌曲下面。
6. 整体响度调整到约 -13.5 LUFS，音频编码为 **AAC 320k** 立体声（192k 曾在第一次换票处出现真峰值超标）。

### 使用其他歌曲

默认的截取位置只适用于上面这首歌。换成别的歌时，需要告诉脚本这首歌的速度，以及哪个重拍要对上第一张机票：

~~~bash
# 歌曲 120 BPM，原曲 30.5 秒处的重拍对齐第一张机票（4.444 s）
python make_soundtrack.py --song assets/song.mp3 --song-bpm 120 --downbeat 30.5

# 或者直接指定原曲中对应视频 0 秒的位置
python make_soundtrack.py --song assets/song.mp3 --song-bpm 120 --song-start 26.3

# 歌曲本身就是 108 BPM 时，不做变速
python make_soundtrack.py --song assets/song.mp3 --song-bpm 108 --downbeat 30.5
~~~

其他选项：`--tempo` 直接指定变速倍率（1.0 表示不变速），`--sfx-gain` 调整转场音效音量，`--no-sfx` 不加音效，`--out` 指定输出文件，`--keep-work` 保留中间 wav 文件便于检查。运行 `python make_soundtrack.py --help` 查看全部选项。

### 没有歌曲时

如果没有提供歌曲（没有 `--song`，`assets/` 下也没有 `song.*`），脚本会自动改用 `render_v2.py` 里程序合成的 108 BPM 节拍，并同样叠加转场音效，输出 `out/ticket_transition_synth.mp4`。也可以用 `--no-song` 强制使用合成节拍。

合成节拍本身比较轻，峰值又比较突出，为了避免爆音，这一版的整体响度会低于歌曲版，这是正常的。

## 输出文件位置

| 文件 | 说明 |
| --- | --- |
| `out/ticket_transition_v2.mp4` | 画面 + 合成节拍 |
| `out/ticket_transition_song.mp4` | 画面 + 你的歌曲 + 转场音效（最终成片） |
| `out/ticket_transition_synth.mp4` | 画面 + 合成节拍 + 转场音效（没有歌曲时） |
| `out/audio/soundtrack.wav` | 最近一次混好的音轨 |

## 版权说明

- 本仓库**不包含歌曲**。请自行提供你有权使用的音频，并自行确认使用和发布时的授权。
- 本仓库**不包含原始参考视频**及其截帧，也不包含原视频中人物的造型图。角色画面是另外生成的黄色吉祥物动画，`assets/frames/` 是这些动画抠除背景后的透明帧。
- `fonts/` 中的字体遵循 SIL Open Font License 1.1，许可证全文见 `fonts/OFL.txt`。
