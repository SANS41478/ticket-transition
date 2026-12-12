"""Boarding-pass transition (v2 picture): outfits, actions, beat hits, slow motion.

Usage (from the repository root):
    python render_v2.py                 # full render -> out/ticket_transition_v2.mp4
    python render_v2.py --frames 0 30   # only frames 0..30 (smoke test, no video)
    python render_v2.py --stills 40 133 200 266 360
"""
import argparse, math, os, subprocess, wave, sys
import numpy as np
from PIL import Image, ImageFilter, ImageDraw

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from ticket_art import draw_layers, check_fonts

FRAMES_DIR = os.path.join(ROOT, "assets", "frames")
W, H, FPS = 1080, 1920, 30
DUR = 13.35
N = int(round(DUR * FPS))
TW, TH = 880, 1780
TX, TY = (W - TW) // 2, (H - TH) // 2

BPM = 108.0
BEAT = 60.0 / BPM
# ticket changes land on beats 8, 12, 16, 20
STARTS = [8 * BEAT, 12 * BEAT, 16 * BEAT, 20 * BEAT]

COMMON = dict(airline="REDCAO AIRLINES", name="Redcao/Mascot", flt="NX1042",
              gate="42", time="0042", seat="42A", ink=(52, 52, 56), small=(125, 122, 122))
TICKETS = [
    dict(look="bangkok", cn="曼谷", en="Bangkok", paper=(241, 239, 237), city=(208, 204, 202),
         banner=(224, 198, 200), banner_bp=(118, 138, 200), accent=(92, 128, 208), seed=1),
    dict(look="seoul", cn="首尔", en="Seoul", paper=(238, 241, 244), city=(200, 208, 216),
         banner=(186, 208, 230), banner_bp=(90, 120, 190), accent=(200, 62, 70), seed=2),
    dict(look="paris", cn="巴黎", en="Paris", paper=(240, 237, 231), city=(210, 205, 196),
         banner=(214, 206, 194), banner_bp=(120, 112, 104), accent=(150, 110, 80), seed=3),
    dict(look="tokyo", cn="东京", en="Tokyo", paper=(236, 242, 245), city=(198, 210, 218),
         banner=(190, 216, 228), banner_bp=(80, 130, 170), accent=(60, 120, 170), seed=4),
]
for t, s in zip(TICKETS, STARTS):
    t.update(COMMON)
    t["start"] = s

SRC_FPS = 24.0
# slow motion: character time advances at this fraction of real time
SLOW = 0.48

clips = {}
def load_clip(name):
    if name not in clips:
        d = os.path.join(FRAMES_DIR, f"k4_{name}")
        names = sorted(os.listdir(d))
        clips[name] = [Image.open(os.path.join(d, n)).convert("RGBA") for n in names]
    return clips[name]

def clip_scale(name, target_h):
    fr = load_clip(name)
    hs = sorted(im.height for im in fr)
    med = hs[len(hs) // 2]
    return target_h / med

def sample(name, src_t):
    fr = load_clip(name)
    x = src_t * SRC_FPS
    if x < 0:
        x = 0
    # ping-pong if we run past the end, so motion stays continuous
    span = len(fr) - 1
    cycle = x % (2 * span)
    if cycle > span:
        cycle = 2 * span - cycle
    i0 = int(math.floor(cycle))
    i1 = min(len(fr) - 1, i0 + 1)
    f = cycle - i0
    a, b = fr[i0], fr[i1]
    if f < 0.02 or a.size != b.size:
        return a
    # blend only when sizes match; otherwise nearest
    return Image.blend(a, b, f)

def fit_person(im, scale):
    w = max(1, int(round(im.width * scale)))
    h = max(1, int(round(im.height * scale)))
    return im.resize((w, h), Image.LANCZOS)

def ease_out(p):
    p = min(max(p, 0.0), 1.0)
    return 1 - (1 - p) ** 3

bases = {}
def layers(i):
    if i not in bases:
        bases[i] = draw_layers(TICKETS[i], TW, TH)
    return bases[i]

scales = {}

def person_on_ticket(look, local_t, seg_offset):
    if look not in scales:
        scales[look] = clip_scale(look, TH * 0.72)
    src_t = seg_offset + local_t * SLOW
    p = fit_person(sample(look, src_t), scales[look])
    return p

def card(i, t):
    spec = TICKETS[i]
    base, ov = layers(i)
    base = base.copy()
    local = t - spec["start"]
    # each clip starts a little into the action
    p = person_on_ticket(spec["look"], max(0.0, local), 0.15 + i * 0.05)
    x = int(TW * 0.46 - p.width / 2)
    y = int(TH * 0.93 - p.height)
    base.alpha_composite(p, (x, y))
    base.alpha_composite(ov)
    return base

def shadow_of(img, blur=18, alpha=90):
    a = img.getchannel("A")
    sh = Image.new("RGBA", img.size, (40, 36, 36, 0))
    sh.putalpha(a.point(lambda v: int(v * alpha / 255)))
    return sh.filter(ImageFilter.GaussianBlur(blur))

def place(canvas, img, x, y, angle):
    rot = img.rotate(angle, expand=True, resample=Image.BICUBIC) if abs(angle) > 0.05 else img
    cx, cy = x + img.width / 2, y + img.height / 2
    sh = shadow_of(rot)
    canvas.alpha_composite(sh, (int(cx - rot.width / 2 + 10), int(cy - rot.height / 2 + 16)))
    canvas.alpha_composite(rot, (int(cx - rot.width / 2), int(cy - rot.height / 2)))

def ticket_pose(i, t):
    start = TICKETS[i]["start"]
    if t < start:
        return None
    # quick snap onto the beat, slight overshoot
    u = (t - start) / 0.28
    if u < 1:
        p = ease_out(u)
        # overshoot settle
    else:
        p = 1.0
    settle = 0.0
    if 0.28 <= (t - start) < 0.46:
        settle = math.sin((t - start - 0.28) / 0.18 * math.pi) * 10
    y = TY + (1 - p) * (H - TY + 80) - settle
    ang = (1 - p) * -8.0
    x = TX + (1 - p) * 50
    depth = sum(1 for j in range(i + 1, len(TICKETS)) if t >= TICKETS[j]["start"] + 0.15)
    x += depth * 12
    y += depth * 8
    # beat punch: tiny scale handled outside
    return x, y, ang

def punch(t):
    """Scale bump right after each ticket lands."""
    s = 1.0
    for spec in TICKETS:
        dt = t - spec["start"]
        if 0 <= dt < 0.22:
            s = max(s, 1.0 + 0.035 * math.sin(dt / 0.22 * math.pi))
    return s

_vig = None
def vignette(strength):
    global _vig
    if strength <= 0.01:
        return None
    if _vig is None:
        yy, xx = np.mgrid[0:H, 0:W]
        nx = (xx - W / 2) / (W * 0.55)
        ny = (yy - H / 2) / (H * 0.62)
        r = np.sqrt(nx * nx + ny * ny)
        _vig = np.clip((r - 0.35) / 0.9, 0, 1) ** 1.4
    a = (_vig * strength * 210).astype(np.uint8)
    img = Image.new("RGBA", (W, H), (18, 16, 16, 0))
    img.putalpha(Image.fromarray(a))
    return img

def intro_vignette(t):
    # dark edges swell around 1.1s, again a softer pulse near 2.2s, like the reference
    def bump(c, w):
        d = abs(t - c) / w
        return max(0.0, 1 - d * d)
    return 0.85 * bump(1.15, 0.55) + 0.45 * bump(2.25, 0.45)

def render_frame(fi):
    t = fi / FPS
    canvas = Image.new("RGBA", (W, H), (248, 248, 248, 255))
    if t < STARTS[0] + 0.05:
        if "intro" not in scales:
            scales["intro"] = clip_scale("intro", H * 0.58)
        p = fit_person(sample("intro", t * 1.22), scales["intro"])
        canvas.alpha_composite(p, (int(W / 2 - p.width / 2), int(H * 0.90 - p.height)))
        v = vignette(intro_vignette(t))
        if v is not None:
            canvas.alpha_composite(v)
    for i in range(len(TICKETS)):
        pose = ticket_pose(i, t)
        if pose is None:
            continue
        c = card(i, t)
        sc = punch(t) if i == max(j for j in range(len(TICKETS)) if t >= TICKETS[j]["start"]) else 1.0
        if abs(sc - 1) > 0.001:
            nw, nh = int(c.width * sc), int(c.height * sc)
            c2 = c.resize((nw, nh), Image.LANCZOS)
            x, y, ang = pose
            x -= (nw - c.width) / 2
            y -= (nh - c.height) / 2
            place(canvas, c2, x, y, ang)
        else:
            place(canvas, c, *pose)
    return canvas.convert("RGB")

def music(path):
    sr = 44100
    n = int(DUR * sr)
    out = np.zeros(n)
    rng = np.random.default_rng(11)
    def add(sig, at):
        s = int(round(at * sr))
        if s >= n or s < 0:
            return
        e = min(n, s + len(sig))
        out[s:e] += sig[: e - s]
    tt = np.arange(int(0.28 * sr)) / sr
    kick = np.sin(2 * np.pi * (48 + 110 * np.exp(-tt * 28)) * tt) * np.exp(-tt * 12)
    tc = np.arange(int(0.06 * sr)) / sr
    hat = rng.normal(0, 1, len(tc)) * np.exp(-tc * 70) * 0.22
    ts = np.arange(int(0.16 * sr)) / sr
    clap = rng.normal(0, 1, len(ts)) * np.exp(-ts * 24) * 0.32
    # bass pluck
    tb = np.arange(int(0.22 * sr)) / sr
    bass = np.sin(2 * np.pi * 82 * tb) * np.exp(-tb * 9) * 0.35
    k = 0
    while k * BEAT < DUR - 0.05:
        at = k * BEAT
        add(kick * 0.85, at)
        add(hat, at + BEAT / 2)
        if k % 2 == 1:
            add(clap, at)
        if k % 4 == 0:
            add(bass, at)
        k += 1
    # stronger hit + whoosh exactly when a ticket arrives
    for spec in TICKETS:
        add(kick * 1.15, spec["start"])
        add(clap * 1.2, spec["start"])
        tw = np.arange(int(0.32 * sr)) / sr
        noise = rng.normal(0, 1, len(tw))
        env = np.sin(np.pi * tw / tw[-1]) ** 1.5
        add(noise * env * 0.16, spec["start"] - 0.12)
    fade = np.ones(n)
    fade[-int(0.6 * sr):] = np.linspace(1, 0, int(0.6 * sr))
    out *= fade
    out = out / max(1e-6, np.abs(out).max()) * 0.82
    pcm = (out * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())

def check_assets():
    missing = [n for n in ("intro", "bangkok", "seoul", "paris", "tokyo")
               if not os.path.isdir(os.path.join(FRAMES_DIR, f"k4_{n}"))]
    if missing:
        raise SystemExit(f"Missing frame folders in {FRAMES_DIR}: {missing}")


def encode(frames_dir, audio, dest):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
                    "-i", os.path.join(frames_dir, "f_%04d.jpg"),
                    "-i", audio,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                    "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", dest], check=True)


def main():
    ap = argparse.ArgumentParser(description="Render the boarding-pass transition picture (v2).")
    ap.add_argument("--out", default=os.path.join(ROOT, "out"), help="output directory (default: out/)")
    ap.add_argument("--frames", nargs=2, type=int, metavar=("FIRST", "LAST"),
                    help="render only this inclusive frame range (smoke test, no video)")
    ap.add_argument("--stills", nargs="+", type=int, metavar="FRAME",
                    help="render only these frame numbers as PNG stills (no video)")
    ap.add_argument("--no-video", action="store_true", help="write frames and beat.wav only")
    args = ap.parse_args()

    check_fonts()
    check_assets()
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    print("root", ROOT)
    print("starts", [round(s, 3) for s in STARTS], "frames", N, flush=True)

    if args.stills:
        for fi in args.stills:
            dest = os.path.join(outdir, f"still_{fi:04d}.png")
            render_frame(fi).save(dest)
            print("wrote", dest)
        return

    if args.frames:
        first, last = args.frames
        for fi in range(max(0, first), min(N - 1, last) + 1):
            render_frame(fi).save(os.path.join(outdir, f"smoke_{fi:04d}.jpg"), quality=92)
        print(f"smoke test ok: frames {first}..{last}")
        return

    frames_dir = os.path.join(outdir, "frames")
    os.makedirs(frames_dir, exist_ok=True)
    for fi in range(N):
        render_frame(fi).save(os.path.join(frames_dir, f"f_{fi:04d}.jpg"), quality=92)
        if fi % 40 == 0:
            print(fi, flush=True)
    beat = os.path.join(outdir, "beat.wav")
    music(beat)
    if args.no_video:
        print("done (frames + beat.wav)")
        return
    dest = os.path.join(outdir, "ticket_transition_v2.mp4")
    encode(frames_dir, beat, dest)
    print("done", dest)


if __name__ == "__main__":
    main()
