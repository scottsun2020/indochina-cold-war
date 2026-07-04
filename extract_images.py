"""Extract base64-embedded images from the HTML report into assets/."""
import base64
import re
from pathlib import Path

HTML = Path("indochina_coldwar_web_report_socal_foodmap.html")
OUT = Path("assets")
OUT.mkdir(exist_ok=True)

html = HTML.read_text(encoding="utf-8")

# Match <img ... alt="..." ... src="data:image/EXT;base64,DATA">
pat = re.compile(
    r'<img[^>]*?alt="([^"]*)"[^>]*?src="data:image/([a-zA-Z]+);base64,([^"]+)"',
    re.DOTALL,
)

index_lines = []
for i, m in enumerate(pat.finditer(html)):
    alt, ext, data = m.group(1), m.group(2).lower(), m.group(3)
    ext = "jpg" if ext in ("jpeg", "jpg") else ext
    fname = f"img_{i:02d}.{ext}"
    (OUT / fname).write_bytes(base64.b64decode(data))
    index_lines.append(f"{fname}\t{alt}")

(OUT / "index.txt").write_text("\n".join(index_lines), encoding="utf-8")
print(f"Extracted {len(index_lines)} images to {OUT}/")
print("\n".join(index_lines))
