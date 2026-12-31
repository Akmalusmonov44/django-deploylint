"""Regenerate the README's terminal replay using Pillow (optional dev dependency).
All displayed result lines come from a real scan of the synthetic fixture.
"""
from pathlib import Path
import subprocess
import sys
import textwrap

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
command = [sys.executable, "-m", "django_deploylint", "scan", "--root",
           "examples/advanced_demo", "--no-git", "--fail-on", "never"]
lines = subprocess.check_output(command, cwd=ROOT, text=True).splitlines()
font_dir = Path("/usr/share/fonts/truetype/dejavu")
mono = ImageFont.truetype(str(font_dir / "DejaVuSansMono.ttf"), 19)
bold = ImageFont.truetype(str(font_dir / "DejaVuSansMono-Bold.ttf"), 19)
small = ImageFont.truetype(str(font_dir / "DejaVuSansMono.ttf"), 15)
command_text = "$ django-deploylint scan --root examples/advanced_demo \\"
command_cont = "    --no-git --fail-on never"
selected = []
for rule in ("DDL030", "DDL031", "DDL035", "DDL036"):
    i = next(i for i, line in enumerate(lines) if rule in line)
    selected.extend([lines[i], lines[i+2]])
summary = [next(line for line in lines if line.startswith(prefix))
           for prefix in ("Findings:", "Additional source files reviewed:", "Coverage:")]
header = lines[:2]

def frame(content, footer):
    image = Image.new("RGB", (1080, 602), "#e7f2eb")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((18, 18, 1062, 584), radius=20, fill="#10251f", outline="#a4cdb5", width=2)
    draw.rounded_rectangle((18,18,1062,73), radius=20, fill="#193a30")
    draw.rectangle((18,50,1062,73), fill="#193a30")
    for i, color in enumerate(("#f58d86","#efc16e","#7bdeab")):
        draw.ellipse((38+i*23, 38, 50+i*23, 50), fill=color)
    draw.text((132,33),"Django DeployLint  /  terminal replay",font=bold,fill="#e8fff1")
    y=91
    for line in [command_text,command_cont,"",*content]:
        color = "#cce4d6"
        f=mono
        if line.startswith("$") or line.startswith("    --"):
            color="#8de9b4";f=bold
        elif line.startswith("[HIGH]"): color="#ff9c95";f=bold
        elif line.startswith("[MEDIUM]"): color="#f5c879";f=bold
        elif line.startswith("Findings:"): color="#8de9b4";f=bold
        elif line.startswith("Django DeployLint"): color="#ecfff3";f=bold
        for wrapped in textwrap.wrap(line,width=85,subsequent_indent="  ",replace_whitespace=False) or [""]:
            draw.text((42,y),wrapped,font=f,fill=color)
            y+=24
    draw.line((42,545,1038,545),fill="#365a49")
    draw.text((42,555),footer,font=small,fill="#8eb8a2")
    return image

frames=[
    frame([], "01  /  Run the scanner on a synthetic project"),
    frame(header+selected[:4], "02  /  Selected Docker findings (actual output; excerpt)"),
    frame(header+selected[4:], "03  /  Selected Django REST Framework findings (actual output; excerpt)"),
    frame(header+[""]+summary+["","Report options: --html --open | --format json | --track"],"04  /  Review findings. No project code is executed.")
]
out=ROOT/"docs/assets/scan-demo.gif"
frames[0].save(out,save_all=True,append_images=frames[1:],duration=[1350,3400,3400,2300],loop=0,optimize=True)
print(out, out.stat().st_size)
