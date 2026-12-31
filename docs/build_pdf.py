"""ИНСТРУКЦИЯ.md и ІНСТРУКЦІЯ.md → PDF: python docs/build_pdf.py  (печатает через Microsoft Edge)."""
import os
import subprocess
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
MANUALS = {"ru": ("ИНСТРУКЦИЯ", "Voice PC: инструкция"), "uk": ("ІНСТРУКЦІЯ", "Voice PC: інструкція")}
CSS = """
@page { size: A4; margin: 17mm 18mm; }
body { font: 11pt/1.5 'Segoe UI', sans-serif; color: #1b1b1b; margin: 0; }
h1 { font-size: 23pt; margin: 0 0 6mm; padding-bottom: 3mm; border-bottom: 3px solid #F2D600; }
h2 { font-size: 15pt; margin: 8mm 0 2.5mm; }
h1, h2 { line-height: 1.25; break-after: avoid; }
p, li { orphans: 3; widows: 3; }
li { margin: 1mm 0; }
a { color: #0b57d0; }
code { font: 10pt Consolas, monospace; background: #f1f1f1; padding: 0 1mm; border-radius: 1mm; }
img { display: block; max-width: 100%; margin: 3mm auto; border: 1px solid #ccc; border-radius: 1.5mm; break-inside: avoid; }
li img { max-width: 92mm; margin-left: 0; }
em { display: block; font-size: 9.5pt; color: #555; text-align: center; margin-bottom: 4mm; }
table { border-collapse: collapse; width: 100%; font-size: 10pt; margin: 3mm 0; }
th, td { border: 1px solid #d0d0d0; padding: 1.8mm 2.5mm; text-align: left; vertical-align: top; }
th { background: #FFF7C2; }
td:first-child { width: 36%; }
tr { break-inside: avoid; }
thead { display: table-header-group; }
"""


def edge() -> Path:
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        p = Path(os.environ[var]) / "Microsoft/Edge/Application/msedge.exe"
        if p.exists():
            return p
    raise SystemExit("Microsoft Edge не найден")


def build(lang: str, name: str, title: str):
    src, out = ROOT / f"{name}.md", ROOT / f"{name}.pdf"
    # В Markdown вложенность списков — 3 пробела (как понимает GitHub), библиотеке нужен tab_length=3.
    body = markdown.markdown(src.read_text(encoding="utf-8"), extensions=["tables", "sane_lists"], tab_length=3)
    html = (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><title>{title}</title>'
            f'<base href="{ROOT.as_uri()}/"><style>{CSS}</style></head><body>{body}</body></html>')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page = Path(tmp) / "manual.html"
        page.write_text(html, encoding="utf-8")
        pdf = Path(tmp) / "manual.pdf"
        subprocess.run([str(edge()), "--headless", "--disable-gpu", f"--user-data-dir={tmp}/profile",
                        "--no-pdf-header-footer", f"--print-to-pdf={pdf}", page.as_uri()],
                       check=True, timeout=60, stderr=subprocess.DEVNULL)
        out.write_bytes(pdf.read_bytes())
    print("Готово:", out.name, out.stat().st_size // 1024, "КБ")


if __name__ == "__main__":
    for code, (name, title) in MANUALS.items():
        build(code, name, title)
