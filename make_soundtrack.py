#!/usr/bin/env python3
"""Soundtrack for the boarding-pass transition (v4 logic).

Cuts a segment from a song you supply, time-stretches it (pitch preserved) from the
song tempo (default 116 BPM) to the picture tempo (108 BPM), aligns the first ticket
cut with a chosen downbeat, adds transition sound effects, levels to about -13.5 LUFS
and muxes AAC 320k audio onto the rendered picture.

If no song is given, the synthesized 108 BPM beat from render_v2.py is used instead.

Usage (from the repository root):
    python make_soundtrack.py --song assets/song.mp3
    python make_soundtrack.py                 # uses assets/song.* if present, else synthesized beat
    python make_soundtrack.py --no-song       # force synthesized beat
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

SR = 44100
PIC_BPM = 108.0
FPS = 30
N_FRAMES = 400
DUR = N_FRAMES / FPS  # 13.3333... s, exact video duration
N = int(round(DUR * SR))
BEAT = 60.0 / PIC_BPM
CUTS = [8 * BEAT, 12 * BEAT, 16 * BEAT, 20 * BEAT]        # 4.444, 6.667, 8.889, 11.111
INTRO_ACCENTS = [2 * BEAT, 4 * BEAT]                     # 1.111, 2.222

# Defaults tuned for "If We Ever Broke Up" (116 BPM)
DEFAULT_SONG_BPM = 116.0
DEFAULT_GRID_T0 = 0.5160          # first beat of the song's beat grid (s)
DEFAULT_DOWNBEAT = DEFAULT_GRID_T0 + 80 * (60.0 / DEFAULT_SONG_BPM)  # 41.895 s, first-chorus downbeat

TARGET_LUFS = -13.5
CEILING_DB = -1.0
TP_LIMIT_DB = -1.5  # true-peak ceiling for the WAV, leaves headroom for AAC encoding
AAC_BITRATE = "320k"
SONG_EXTS = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus")

rng = np.random.default_rng(11)


# ---------------------------------------------------------------- audio io
def decode_audio(src, dst):
    """Decode any ffmpeg-readable audio (mp3, wav, m4a, ...) to 44.1 kHz stereo s16 WAV."""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vn",
                    "-ac", "2", "-ar", str(SR), "-c:a", "pcm_s16le", str(dst)], check=True)


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        assert w.getframerate() == SR, f"unexpected sample rate in {path}"
        ch = w.getnchannels()
        raw = w.readframes(w.getnframes())
    data = np.frombuffer(raw, dtype=np.int16).astype(np.float64).reshape(-1, ch) / 32768.0
    if ch == 1:
        data = np.repeat(data, 2, axis=1)
    return data


def write_wav(path, stereo_float):
    pcm = (np.clip(stereo_float, -1, 1) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def ebur128(path):
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
                          "-af", "ebur128=peak=true", "-f", "null", "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode()
    info = {}
    for line in out.splitlines():
        if "I:" in line and "LUFS" in line and "TARGET" not in line:
            try:
                info["I"] = float(line.split("I:")[1].split("LUFS")[0].strip())
            except ValueError:
                pass
        if "Peak:" in line and "dBFS" in line:
            try:
                info["TP"] = float(line.split("Peak:")[1].split("dBFS")[0].strip())
            except ValueError:
                pass
    return info


def fit_length(x, n=N):
    if len(x) < n:
        x = np.vstack([x, np.zeros((n - len(x), 2))])
    return x[:n].copy()


# ---------------------------------------------------------------- sound effects
def band_noise(n, lo, hi):
    x = rng.normal(0, 1, n)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    mask = np.ones_like(f)
    mask *= 1 / (1 + (lo / np.maximum(f, 1)) ** 4)
    mask *= 1 / (1 + (f / hi) ** 4)
    y = np.fft.irfft(X * mask, n=n)
    y /= np.max(np.abs(y)) + 1e-9
    return y


def whoosh(dur=0.34):
    n = int(dur * SR)
    t = np.arange(n) / SR
    noise = band_noise(n, 700, 4800)
    sweep_f = 420 + 1400 * (t / dur)
    phase = 2 * np.pi * np.cumsum(sweep_f) / SR
    tone = np.sin(phase) * 0.35
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.4
    return (noise * 0.8 + tone) * env


def impact():
    n = int(0.42 * SR)
    t = np.arange(n) / SR
    f = 55 + 90 * np.exp(-t * 18)
    phase = 2 * np.pi * np.cumsum(f) / SR
    boom = np.sin(phase) * np.exp(-t * 7)
    noise = band_noise(n, 200, 2500) * np.exp(-t * 28) * 0.22
    return boom + noise


def paper():
    n = int(0.16 * SR)
    t = np.arange(n) / SR
    noise = band_noise(n, 1500, 6000)
    env = np.exp(-t * 26) * (0.4 + 0.6 * np.sin(np.pi * t / max(t[-1], 1e-9)))
    return noise * env


def clap():
    n = int(0.18 * SR)
    t = np.arange(n) / SR
    noise = band_noise(n, 900, 4500)
    env = np.exp(-t * 22)
    burst = np.zeros(n)
    for off, g in ((0.0, 0.7), (0.012, 0.9), (0.024, 1.0)):
        s = int(off * SR)
        burst[s:] += g * np.exp(-np.arange(n - s) / SR * 55)
    tone = np.sin(2 * np.pi * 1800 * t) * np.exp(-t * 40) * 0.12
    return noise * env * burst * 0.7 + tone


def place(bus, sig, at, gain=1.0, pan=0.0):
    s = int(round(at * SR))
    if s >= len(bus):
        return
    if s < 0:
        sig = sig[-s:]
        s = 0
    e = min(len(bus), s + len(sig))
    chunk = sig[: e - s] * gain
    lg = np.cos((pan + 1) * np.pi / 4)
    rg = np.sin((pan + 1) * np.pi / 4)
    bus[s:e, 0] += chunk * lg
    bus[s:e, 1] += chunk * rg


def build_sfx():
    sfx = np.zeros((N, 2))
    for c, g in zip(INTRO_ACCENTS, (0.22, 0.16)):
        place(sfx, impact(), c, g * 0.35)
        place(sfx, whoosh(0.26), max(0, c - 0.16), 0.06, pan=-0.35)
    # riser into first cut
    place(sfx, whoosh(0.85), CUTS[0] - 0.85, 0.10)
    for i, c in enumerate(CUTS):
        place(sfx, whoosh(0.34), c - 0.24, 0.16, pan=-0.5 + 0.3 * i)
        place(sfx, impact(), c, 0.38)
        place(sfx, clap(), c, 0.18, pan=0.1)
        place(sfx, paper(), c + 0.09, 0.10, pan=0.25)
    return sfx


# ---------------------------------------------------------------- music beds
def song_bed(song_path, work, song_bpm, downbeat, tempo_ratio=None):
    """Segment of the user's song, stretched to 108 BPM, aligned to the first cut."""
    tempo = tempo_ratio if tempo_ratio else PIC_BPM / song_bpm
    # rubberband tempo < 1 slows the song down: output length = input length / tempo.
    # So one picture second corresponds to (tempo) seconds of the original song.
    orig_per_pic = tempo
    in_point = downbeat - CUTS[0] * orig_per_pic  # so the downbeat lands on CUTS[0]
    need_orig = DUR * orig_per_pic
    if in_point < 0:
        raise SystemExit(f"Segment would start before the song ({in_point:.3f}s). "
                         "Choose a later --downbeat.")
    src_wav = work / "source_song.wav"
    decode_audio(song_path, src_wav)
    song = read_wav(src_wav)
    song_dur = len(song) / SR
    if in_point + need_orig > song_dur + 0.05:
        raise SystemExit(f"Song is too short: need audio up to {in_point + need_orig:.2f}s, "
                         f"file is {song_dur:.2f}s.")
    a = int(round(in_point * SR))
    b = int(round((in_point + need_orig + 0.15) * SR))   # small pad for the stretch edge
    seg_wav = work / "segment_orig.wav"
    write_wav(seg_wav, song[a:b])

    stretched_wav = work / "segment_108.wav"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(seg_wav),
           "-af", f"rubberband=tempo={tempo:.8f}:pitch=1.0:channels=together",
           "-c:a", "pcm_s16le", str(stretched_wav)]
    print("RUN", " ".join(cmd))
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError:
        raise SystemExit("ffmpeg rubberband filter failed. Your ffmpeg build needs librubberband "
                         "(check with: ffmpeg -filters | grep rubberband).")
    music = fit_length(read_wav(stretched_wav))
    meta = {
        "mode": "song",
        "song_file": Path(song_path).name,
        "song_bpm": song_bpm,
        "downbeat_orig_sec": round(downbeat, 3),
        "segment_in_sec": round(in_point, 3),
        "segment_out_sec": round(in_point + need_orig, 3),
        "rubberband_tempo": round(tempo, 6),
    }
    return music, meta


def synth_bed(work):
    """Fallback: synthesized 108 BPM beat from render_v2.py."""
    import render_v2
    beat_wav = work / "beat_mono.wav"
    render_v2.music(str(beat_wav))
    stereo_wav = work / "beat.wav"
    decode_audio(beat_wav, stereo_wav)
    return fit_length(read_wav(stereo_wav)), {"mode": "synth", "source": "render_v2.music()"}


# ---------------------------------------------------------------- levelling
def level(mix, work):
    """Linear gain to ~TARGET_LUFS, then peak-normalize if the sample peak exceeds the ceiling."""
    ceiling = 10 ** (CEILING_DB / 20)
    pre = work / "mix_pregain.wav"
    write_wav(pre, mix)
    info = ebur128(pre)
    I = info.get("I", -14.0)
    out = mix * 10 ** ((TARGET_LUFS - I) / 20.0)
    for _ in range(3):
        peak = np.max(np.abs(out))
        if peak > ceiling:
            out = out * (ceiling / peak)
        tmp = work / "mix_level.wav"
        write_wav(tmp, out)
        info = ebur128(tmp)
        if abs(info.get("I", TARGET_LUFS) - TARGET_LUFS) <= 0.4:
            break
        out = out * 10 ** ((TARGET_LUFS - info["I"]) / 20.0)
    # final guard: never leave the loop with a boost that was not peak-checked
    peak = np.max(np.abs(out))
    if peak > ceiling:
        out = out * (ceiling / peak)
    # true-peak guard (inter-sample peaks measured by ebur128), keep some headroom for AAC
    tmp = work / "mix_level.wav"
    write_wav(tmp, out)
    tp = ebur128(tmp).get("TP")
    if tp is not None and tp > TP_LIMIT_DB:
        out = out * 10 ** ((TP_LIMIT_DB - tp) / 20.0)
        write_wav(tmp, out)
    return out


# ---------------------------------------------------------------- main
def find_default_song():
    for ext in SONG_EXTS:
        p = ROOT / "assets" / f"song{ext}"
        if p.is_file():
            return p
    return None


def check_tools():
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise SystemExit(f"{tool} not found. Please install ffmpeg (with librubberband).")


def main():
    ap = argparse.ArgumentParser(description="Build the soundtrack and mux it onto the picture.")
    ap.add_argument("--song", type=Path, help="your song file (mp3/wav/m4a/...). "
                    "Default: assets/song.mp3 (or .wav/.m4a/...) if it exists.")
    ap.add_argument("--no-song", action="store_true",
                    help="ignore any song and use the synthesized beat from render_v2.py")
    ap.add_argument("--video", type=Path, default=ROOT / "out" / "ticket_transition_v2.mp4",
                    help="picture to mux onto (default: out/ticket_transition_v2.mp4)")
    ap.add_argument("--out", type=Path, default=None,
                    help="output mp4 (default: out/ticket_transition_song.mp4, or "
                         "out/ticket_transition_synth.mp4 without a song)")
    ap.add_argument("--song-bpm", type=float, default=DEFAULT_SONG_BPM)
    ap.add_argument("--downbeat", type=float, default=None,
                    help="song time (s) of the downbeat that the first ticket (4.444 s) lands on "
                         f"(default {DEFAULT_DOWNBEAT:.3f} for the 116 BPM reference song)")
    ap.add_argument("--song-start", type=float, default=None,
                    help="alternative to --downbeat: song time (s) that maps to video time 0")
    ap.add_argument("--tempo", type=float, default=None,
                    help="rubberband tempo multiplier (default: 108 / --song-bpm; 1.0 = no stretch)")
    ap.add_argument("--sfx-gain", type=float, default=0.70, help="transition SFX level (default 0.70)")
    ap.add_argument("--no-sfx", action="store_true", help="do not add transition sound effects")
    ap.add_argument("--keep-work", action="store_true",
                    help="keep intermediate wavs (decoded song, segment, sfx, mix) in out/audio/")
    args = ap.parse_args()

    check_tools()
    video = args.video if args.video.is_absolute() else Path.cwd() / args.video
    if not video.is_file():
        raise SystemExit(f"Picture not found: {video}\nRun python render_v2.py first.")

    song = None
    if not args.no_song:
        song = args.song if args.song else find_default_song()
        if song is not None:
            song = song if song.is_absolute() else Path.cwd() / song
            if not song.is_file():
                raise SystemExit(f"Song not found: {song}")
        elif args.song is None:
            print("No song given and assets/song.* not found -> using synthesized beat.")

    workdir = ROOT / "out" / "audio"
    workdir.mkdir(parents=True, exist_ok=True)
    tmp = None
    if args.keep_work:
        work = workdir
    else:
        tmp = tempfile.TemporaryDirectory(prefix="soundtrack_", dir=workdir)
        work = Path(tmp.name)

    try:
        if song is not None:
            downbeat = args.downbeat
            if args.song_start is not None:
                orig_per_pic = args.tempo if args.tempo else PIC_BPM / args.song_bpm
                downbeat = args.song_start + CUTS[0] * orig_per_pic
            if downbeat is None:
                downbeat = DEFAULT_DOWNBEAT
            music, meta = song_bed(song, work, args.song_bpm, downbeat, args.tempo)
        else:
            music, meta = synth_bed(work)

        fade_in = int(0.04 * SR)
        fade_out = int(0.18 * SR)
        music[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
        music[-fade_out:] *= np.linspace(1, 0, fade_out)[:, None]

        sfx = build_sfx()
        write_wav(work / "sfx.wav", sfx)
        mix = music + (0.0 if args.no_sfx else args.sfx_gain) * sfx
        final = level(mix, work)
        soundtrack = workdir / "soundtrack.wav"
        write_wav(soundtrack, final)
        loud = ebur128(soundtrack)

        out_mp4 = args.out
        if out_mp4 is None:
            out_mp4 = ROOT / "out" / ("ticket_transition_song.mp4" if song else "ticket_transition_synth.mp4")
        elif not out_mp4.is_absolute():
            out_mp4 = Path.cwd() / out_mp4
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(soundtrack),
               "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
               "-c:a", "aac", "-b:a", AAC_BITRATE, "-ac", "2", "-ar", str(SR),
               "-t", f"{DUR:.6f}", "-movflags", "+faststart", str(out_mp4)]
        subprocess.run(cmd, check=True)
        muxed = ebur128(out_mp4)

        meta.update({
            "picture_bpm": PIC_BPM,
            "cuts_sec": [round(c, 3) for c in CUTS],
            "intro_accents_sec": [round(c, 3) for c in INTRO_ACCENTS],
            "sfx": not args.no_sfx,
            "sfx_gain": 0.0 if args.no_sfx else args.sfx_gain,
            "soundtrack_wav": str(soundtrack),
            "loudness_wav": loud,
            "loudness_mp4": muxed,
            "aac_bitrate": AAC_BITRATE,
            "output": str(out_mp4),
        })
        (workdir / "mix_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
        print(json.dumps(meta, indent=2, ensure_ascii=False))
        if muxed.get("TP", -99) > CEILING_DB:
            print(f"WARNING: encoded true peak {muxed['TP']} dBTP exceeds {CEILING_DB} dBTP")
        print("DONE", out_mp4)
    finally:
        if tmp is not None:
            tmp.cleanup()


if __name__ == "__main__":
    main()
