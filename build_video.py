"""Assemble a 1080p (16:9) narrated slideshow from the report's images,
the ElevenLabs narration, and synced Chinese subtitles.

Each SUBTITLE CUE drives its own image (CUE_IMAGES below), so the visual
always matches the line being spoken. Frames are rendered with Pillow, so
this does not need ffmpeg's libass/freetype -- ffmpeg only stitches + muxes.

Prereq: generate_audio.py (output/coldwar_zh.mp3, subtitles.srt) and
extract_images.py (assets/). See assets/index.txt for what each image is.

Usage:  .venv/bin/python build_video.py
Output: output/coldwar_video.mp4
"""
import re
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

OUT = Path("output")
ASSETS = Path("assets")
FRAMES = OUT / "frames"
W, H = 1920, 1080
BG = (29, 37, 40)
DEFAULT_IMG = "img_23.jpg"
CREDITS_SEC = 8

# credit line (with license) per fetched-image slug used in CUE_IMAGES
CREDITS_WEB = {
    "superpowers":  "冷战世界地图 Cold War world map (1980) — Wikimedia Commons, CC BY-SA 3.0",
    "ideology":     "反共宣传海报 Anti-communist poster — Wikimedia Commons, Public Domain",
    "blocs_map":    "冷战同盟地图 Cold War alliances (1975) — Wikimedia Commons, CC0",
    "korea_38":     "韩战四阶段地图 Korean War maps — Wikimedia Commons, CC0",
    "sino_viet_79": "1979 中越战争地图 Sino-Vietnamese War — Wikimedia Commons, CC BY-SA 3.0",
    "little_saigon": "Little Saigon 标识 (Westminster) — Wikimedia Commons, CC BY-SA 4.0",
    "thai_town":    "Thai Town · Thailand Plaza — Wikimedia Commons, CC BY-SA 2.0",
    "vietnam_war":  "越战 · 溪山 1968 Khe Sanh — Wikimedia Commons, CC BY 2.0",
}

FONT_CANDIDATES = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
]

# 1-based subtitle cue index -> image. Cues without an entry reuse the previous
# image (carry-forward). Based on the real 31-cue subtitles.srt.
CUE_IMAGES = {
    1:  "img_23.jpg",   # 什么是冷战？                 -> 中南半岛地图
    2:  "img_23.jpg",   # 它如何影响中南半岛？
    3:  "web/superpowers/cand_0.png",  # 美苏两大阵营      -> 冷战世界地图1980(Commons)
    4:  "web/ideology/cand_0.jpg",     # 意识形态对抗      -> 反共宣传海报(Commons)
    5:  "web/blocs_map/cand_0.png",    # 没有直接全面开战  -> 冷战同盟地图1975(Commons)
    6:  "img_17.jpg",   # 代理战争、军事援助            -> 越南战争
    7:  "web/superpowers/cand_0.png",  # 争夺影响力        -> 冷战世界地图(Commons)
    8:  "web/korea_38/cand_0.jpg",  # 韩战            -> 韩战四阶段地图(38度线, Commons CC0)
    9:  "roles_map.jpg",            # 共产主义向亚洲扩张 -> 第5部分五国冷战角色图(网页截图)
    10: "roles_map.jpg",            # 中南半岛成为新前线 -> 第5部分五国冷战角色图(网页截图)
    11: "img_14.jpg",   # 越南原本是法国殖民地          -> 越南地图
    12: "img_15.jpg",   # 1954 奠边府失败，分南北       -> 奠边府战役
    13: "img_16.jpg",   # 北越/南越各获支持            -> 日内瓦会议
    14: "domino.jpg",    # 骨牌：老挝、柬埔寨            -> 柏林墙多米诺装置(骨牌隐喻)
    15: "domino.jpg",    # 泰国等相继倒下，骨牌理论       -> 柏林墙多米诺装置(骨牌隐喻)
    16: "web/vietnam_war/cand_0.jpg",  # 越南战争=代理战争 -> 美军与国旗(溪山,1968, Commons)
    17: "img_14.jpg",   # 战争没停留在越南             -> 中南半岛地图
    18: "img_18.jpg",   # 胡志明小道、CIA、苗族        -> 老挝秘密战争
    19: "img_12.jpg",   # 苗族/老挝逃往泰国、移民美国    -> 苗族母子
    20: "img_24.jpg",   # 红色高棉 1975 掌权           -> 波尔布特
    21: "img_20.jpg",   # 大屠杀与大量难民             -> 琼邑克纪念塔
    22: "img_07.jpg",   # 1975 美国撤出越南            -> 越南船民
    23: "web/sino_viet_79/cand_0.png",  # 1979 中越战争  -> 1979中越战争地图(Commons)
    24: "realign_map.jpg",  # 阵营转变            -> 第8部分"新格局"关系图(网页截图)
    25: "realign_map.jpg",  # 东盟对苏越的新格局   -> 第8部分"新格局"关系图(网页截图)
    26: "web/little_saigon/cand_3.jpg",  # Little Saigon -> 小西贡入口标识(Westminster, Commons)
    27: "web/thai_town/cand_0.jpg",      # 泰国城/餐馆    -> Thai Town 泰国广场(Commons)
    28: "img_10.jpg",   # 这段历史留下的结果           -> 越南难民父女
    29: "img_00.jpg",   # 河粉/米粉/糯米=美食          -> 越南河粉
    30: "img_08.jpg",   # 战争、难民、记忆的见证        -> 黑色四月纪念
    31: "img_09.jpg",   # 改变了迁移与下一代身份        -> 小西贡春节(下一代)
}


def load_font(size):
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


FONT = load_font(52)


def need(p: Path):
    if not p.exists():
        raise SystemExit(f"Missing {p}. Run generate_audio.py / extract_images.py first.")


def parse_srt(path: Path):
    cues = []
    for b in re.split(r"\n\s*\n", path.read_text(encoding="utf-8").strip()):
        rows = b.strip().splitlines()
        if len(rows) < 3:
            continue
        m = re.search(r"(\d\d):(\d\d):(\d\d),(\d+)\s*-->\s*(\d\d):(\d\d):(\d\d),(\d+)", rows[1])
        if not m:
            continue
        g = list(map(int, m.groups()))
        s = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        e = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        cues.append((s, e, " ".join(r.strip() for r in rows[2:])))
    return cues


def wrap_cjk(text, font, max_w):
    lines, cur = [], ""
    for ch in text:
        if font.getlength(cur + ch) <= max_w:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def cover_bg(im):
    """Full-frame blurred+darkened fill of the image (replaces flat letterbox bars)."""
    scale = max(W / im.width, H / im.height)
    nw, nh = int(im.width * scale) + 1, int(im.height * scale) + 1
    r = im.resize((nw, nh), Image.LANCZOS)
    left, top = (nw - W) // 2, (nh - H) // 2
    r = r.crop((left, top, left + W, top + H)).filter(ImageFilter.GaussianBlur(55))
    return Image.blend(r, Image.new("RGB", (W, H), (12, 15, 17)), 0.66).convert("RGBA")


def render_frame(img_name, text, path):
    if img_name:
        im = Image.open(ASSETS / img_name).convert("RGB")
        canvas = cover_bg(im)
        cw, ch = W - 110, H - 265        # bigger image: 55px sides, tighter top/bottom reserve
        scale = min(cw / im.width, ch / im.height)      # contain sharp image on top
        nw, nh = max(1, int(im.width * scale)), max(1, int(im.height * scale))
        fg = im.resize((nw, nh), Image.LANCZOS)
        canvas.paste(fg, ((W - nw) // 2, 45 + (ch - nh) // 2))
    else:
        canvas = Image.new("RGBA", (W, H), BG + (255,))
    if text:
        lines = wrap_cjk(text, FONT, W - 320)
        lh = FONT.getbbox("你Aj")[3] + 16
        block_h = lh * len(lines)
        pad = 26
        top = H - 70 - block_h - pad
        box = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(box).rounded_rectangle(
            [200, top - pad, W - 200, top + block_h + pad - 10], radius=22, fill=(0, 0, 0, 150))
        canvas = Image.alpha_composite(canvas, box)
        d = ImageDraw.Draw(canvas)
        y = top
        for ln in lines:
            w = FONT.getlength(ln)
            d.text(((W - w) / 2, y), ln, font=FONT, fill=(255, 255, 255, 255),
                   stroke_width=3, stroke_fill=(0, 0, 0, 255))
            y += lh
    canvas.convert("RGB").save(path)


def build_credit_lines():
    used = list(CUE_IMAGES.values())
    lines = ["旁白配音 Narration — ElevenLabs (cloned voice)"]
    seen = set()
    for v in used:
        if v.startswith("web/"):
            slug = v.split("/")[1]
            if slug not in seen:
                seen.add(slug)
                lines.append(CREDITS_WEB.get(slug, f"{slug} — Wikimedia Commons"))
    if "domino.jpg" in used:
        lines.append("柏林墙倒塌20周年多米诺装置 2009 — Wikimedia Commons")
    if any(v in ("realign_map.jpg", "roles_map.jpg") for v in used):
        lines.append("冷战关系图 / 角色图 — 本项目报告网页截图 (底图 © OpenStreetMap / CARTO)")
    if any(v.startswith("img_") for v in used):
        lines.append("其它历史照片与地图 — Wikimedia Commons (底图 © OpenStreetMap / CARTO)")
    return lines


def render_credits(lines, path):
    canvas = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(canvas)
    tf, lf, ff = load_font(60), load_font(32), load_font(24)
    title = "图片与音频来源 · Credits"
    tw = tf.getlength(title)
    d.text(((W - tw) / 2, 96), title, font=tf, fill=(242, 236, 226))
    d.line([((W - tw) / 2, 176), ((W + tw) / 2, 176)], fill=(120, 110, 96), width=2)
    y = 236
    for ln in lines:
        d.text((260, y), "·  " + ln, font=lf, fill=(222, 216, 205))
        y += 50
    d.text((260, min(y + 24, H - 60)), "教育用途 · Educational, non-commercial use",
           font=ff, fill=(150, 146, 138))
    canvas.save(path)


def main():
    audio = OUT / "coldwar_zh.mp3"
    srt = OUT / "subtitles.srt"
    need(audio)
    need(srt)
    cues = parse_srt(srt)
    FRAMES.mkdir(exist_ok=True)

    # image per cue (carry forward when a cue has no explicit entry)
    per_cue, last = [], DEFAULT_IMG
    for i in range(len(cues)):
        last = CUE_IMAGES.get(i + 1, last)
        per_cue.append(last)

    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=noprint_wrappers=1:nokey=1", str(audio)],
                       capture_output=True, text=True, check=True)
    total = float(r.stdout.strip())

    # cover [0, total]: cue intervals (with text) + gaps (carry-forward image, no text)
    intervals, prev = [], 0.0
    for i, (s, e, txt) in enumerate(cues):
        if s > prev + 0.05:
            intervals.append((prev, s, None, per_cue[i - 1] if i > 0 else per_cue[0]))
        intervals.append((s, min(e, total), txt, per_cue[i]))
        prev = e
    if total > prev + 0.05:
        intervals.append((prev, total, None, per_cue[-1]))

    render_credits(build_credit_lines(), FRAMES / "frame_credits.png")

    with open(OUT / "concat.txt", "w") as f:
        for idx, (s, e, txt, img) in enumerate(intervals):
            render_frame(img, txt, FRAMES / f"frame_{idx:03d}.png")
            f.write(f"file 'frames/frame_{idx:03d}.png'\nduration {max(0.1, e - s):.3f}\n")
        f.write(f"file 'frames/frame_credits.png'\nduration {CREDITS_SEC}\n")
        f.write("file 'frames/frame_credits.png'\n")

    # no -shortest: let the credits card play past the end of the narration audio
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", "concat.txt",
        "-i", "coldwar_zh.mp3",
        "-vf", "fps=25,format=yuv420p",
        "-c:v", "libx264", "-profile:v", "high", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k",
        "coldwar_video.mp4",
    ], check=True, cwd=OUT)

    out = OUT / "coldwar_video.mp4"
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=noprint_wrappers=1:nokey=1", str(out)],
                       capture_output=True, text=True, check=True)
    print(f"Saved: {out}  ({float(r.stdout):.1f}s, {len(cues)} cues, {len(intervals)} frames)")


if __name__ == "__main__":
    main()
