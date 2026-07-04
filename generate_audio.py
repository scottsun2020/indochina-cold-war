"""Generate narration audio + synced subtitles from coldwar.txt
using the cloned ElevenLabs voice (with character-level timestamps).

Outputs (in output/):
    coldwar_zh.mp3     narration in your cloned voice
    subtitles.srt      sentence-level subtitles, synced to the audio
    segments.json      per-paragraph start/end times (used by build_video.py)

Usage:
    .venv/bin/python generate_audio.py
"""
import base64
import json
import os
from pathlib import Path
from dotenv import load_dotenv
from elevenlabs.client import ElevenLabs

load_dotenv()

OUT = Path("output")
OUT.mkdir(exist_ok=True)

client = ElevenLabs(api_key=os.environ["ELEVENLABS_API_KEY"])
voice_id = Path(".voice_id").read_text().strip()

# Paragraphs = non-empty lines; this is what drives the slideshow segments.
paragraphs = [ln.strip() for ln in Path("coldwar.txt").read_text(encoding="utf-8").splitlines() if ln.strip()]
full_text = "\n".join(paragraphs)
print(f"Voice: {voice_id}\nParagraphs: {len(paragraphs)}\nChars: {len(full_text)}")

resp = client.text_to_speech.convert_with_timestamps(
    voice_id=voice_id,
    text=full_text,
    model_id="eleven_multilingual_v2",
    output_format="mp3_44100_128",
)

# --- audio ---
audio_b64 = getattr(resp, "audio_base_64", None) or getattr(resp, "audio_base64", None)
(OUT / "coldwar_zh.mp3").write_bytes(base64.b64decode(audio_b64))

# --- alignment (character-level) ---
al = getattr(resp, "alignment", None) or getattr(resp, "normalized_alignment", None)
chars = al.characters
starts = al.character_start_times_seconds
ends = al.character_end_times_seconds
n = min(len(chars), len(starts), len(ends))

def fmt_srt(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = int(t % 60); ms = int(round((t - int(t)) * 1000))
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

# --- build sentence cues, breaking at strong punctuation or ~22 chars ---
SENT_END = "。！？…"
SOFT = "，、；：,"
cues = []          # (start, end, text)
cur, cur_start, cur_last_end = "", None, None
def flush():
    global cur, cur_start, cur_last_end
    t = cur.strip()
    if t and cur_start is not None:
        cues.append((cur_start, cur_last_end, t))
    cur, cur_start, cur_last_end = "", None, None

for i in range(n):
    ch = chars[i]
    if ch in "\n\r\t":
        continue
    if cur_start is None and ch.strip():
        cur_start = starts[i]
    cur += ch
    cur_last_end = ends[i]
    visible = cur.strip()
    if ch in SENT_END or (len(visible) >= 22 and ch in SOFT):
        flush()
flush()

# --- write SRT ---
srt = []
for idx, (st, en, txt) in enumerate(cues, 1):
    srt.append(f"{idx}\n{fmt_srt(st)} --> {fmt_srt(en)}\n{txt}\n")
(OUT / "subtitles.srt").write_text("\n".join(srt), encoding="utf-8")

# --- per-paragraph timing for the slideshow ---
segments = []
pos = 0  # index into full_text
for p in paragraphs:
    start_idx = full_text.index(p, pos)
    end_idx = start_idx + len(p)
    pos = end_idx
    st = starts[start_idx] if start_idx < n else (segments[-1]["end"] if segments else 0.0)
    en = ends[min(end_idx - 1, n - 1)]
    segments.append({"text": p, "start": round(st, 3), "end": round(en, 3)})
(OUT / "segments.json").write_text(json.dumps(segments, ensure_ascii=False, indent=2), encoding="utf-8")

dur = ends[n - 1]
print(f"Saved: output/coldwar_zh.mp3  ({dur:.1f}s)")
print(f"Saved: output/subtitles.srt  ({len(cues)} cues)")
print(f"Saved: output/segments.json  ({len(segments)} paragraphs)")
