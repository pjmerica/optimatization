"""Screenshots of the teams page in headless Chrome, with the browser console checked for errors.

    py reviews/ui/shots.py [name ...]      # run through the shared lock on the owner's PC (heavy.py)

Writes reviews/ui/<name>.png and prints every console message and JavaScript error. Profile: reviews/ui/chrome/
(gitignored).
"""
import html
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reviews" / "ui"
# backslashes: started as "C:/Program Files/..." Chrome exited at once with no output and no screenshot
CHROME = os.path.normpath(os.environ.get("CHROME", r"C:\Program Files\Google\Chrome\Application\chrome.exe"))
PAGE = (ROOT / "docs" / "index.html").as_uri()
# Headless Chrome here lays a page out at least about 500 px wide whatever --window-size says, and crops the
# screenshot: a 390 px "phone" shot was a cropped 500 px layout. Narrower shots load the page in an iframe of the
# exact width inside a wider window, then crop to it.
MIN_W = 520

# name, width, height, hash, dark
SHOTS = [
    ("team_desktop", 1400, 2600, "#view=team&season=2024&target=week17&adp=final&rule=strict", False),
    ("team_phone", 390, 2400, "#view=team&season=2024&target=week17&adp=final&rule=strict", False),
    ("team_dark", 1400, 1500, "#view=team&season=2025&target=weeks15_17&adp=fluid&rule=fall1&week=16", True),
    ("seasons_desktop", 1400, 1900, "#view=seasons&target=week17&adp=final&rule=strict", False),
    ("seasons_phone", 390, 1500, "#view=seasons&target=season&adp=fluid&rule=strict", False),
    ("seasons_dark", 1400, 1300, "#view=seasons&target=weeks15_17&adp=final&rule=fall1", True),
    ("compare_desktop", 1400, 1700, "#view=compare&season=2025&target=week17&adp=final&rule=strict", False),
    ("compare_phone", 390, 2000, "#view=compare&season=2025&target=week17&adp=final&rule=strict", False),
    ("players_desktop", 1400, 1300, "#view=players", False),
    ("player_detail", 1400, 1300, "#view=players&q=jamarr%20chase", False),
    ("players_phone", 390, 1400, "#view=players", False),
    ("method_desktop", 1400, 1800, "#view=method", False),
    ("legacy_link", 1400, 900, "#2015/season/fluid_fall1/3", False),
]


def main(names):
    bad = 0
    for name, w, h, frag, dark in SHOTS:
        if names and name not in names:
            continue
        png = OUT / f"{name}.png"
        png.unlink(missing_ok=True)
        url, win_w = PAGE + frag, w
        if w < MIN_W:
            frame = OUT / "chrome" / f"frame_{name}.html"
            frame.parent.mkdir(exist_ok=True)
            frame.write_text("<!DOCTYPE html><html><head><style>html,body{margin:0}iframe{border:0;display:block;"
                             f"width:{w}px;height:{h}px}}</style></head><body><iframe src=\"{html.escape(url)}\"></iframe></body></html>",
                             encoding="utf-8")
            url, win_w = frame.as_uri(), MIN_W
        cmd = [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={OUT / 'chrome'}",
               f"--window-size={win_w},{h}", f"--screenshot={png}", "--enable-logging=stderr", "--v=0"]
        # the page follows the system theme: force one (Blink's preferred colour scheme: 0 dark, 1 light)
        cmd.append(f"--blink-settings=preferredColorScheme={0 if dark else 1}")
        if dark:
            cmd.append("--force-dark-mode")
        try:
            r = subprocess.run(cmd + [url], capture_output=True, text=True, timeout=120, errors="replace")
            log = r.stderr + f"\n(exit {r.returncode})"
        except subprocess.TimeoutExpired as e:
            log = (e.stderr or b"").decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
            print(f"{name}: Chrome did not exit in 120 s")
        console = [ln for ln in log.splitlines() if re.search(r"CONSOLE|Uncaught|SyntaxError|TypeError|ReferenceError", ln)]
        bad += len(console)
        if png.exists():
            # crop a framed shot to its width; 256-colour palette keeps the committed screenshots small
            from PIL import Image
            with Image.open(png) as im:
                im = im.convert("RGB").crop((0, 0, w, h))
            im.quantize(colors=256, method=Image.Quantize.MEDIANCUT).save(png, optimize=True)
        print(f"{name}: {'ok' if png.exists() else 'NO SCREENSHOT'}; {len(console)} console message(s)")
        if not png.exists():
            bad += 1
            print("   ", " ".join(cmd[:3]), "...", "\n    ".join(log.splitlines()[-8:]))
        for ln in console:
            print("   ", ln[:300])
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
