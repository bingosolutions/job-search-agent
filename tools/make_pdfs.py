"""Turn each application folder's resume.md and cover-letter.md into PDFs with Chrome's print engine.

Usage: python3 tools/make_pdfs.py <applications folder> --name "First Last"
Each subfolder is named "<Company> - <Role>". Set CHROME_PATH if Chrome is not in the default macOS location.
"""
import argparse, html, os, re, subprocess, tempfile
from pathlib import Path


CHROME = os.environ.get("CHROME_PATH", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
CSS = """
@page { size: Letter; margin: 0.6in 0.7in; }
body { font-family: Helvetica, Arial, sans-serif; font-size: 10pt; line-height: 1.32; color: #111; }
h1 { font-size: 19pt; margin: 0 0 2pt; }
h2 { font-size: 11.5pt; margin: 10pt 0 4pt; border-bottom: 1px solid #999; padding-bottom: 1pt; }
p { margin: 3pt 0; }
h2, body:not(.letter) p { break-after: avoid; }
li { break-inside: avoid; }
ul { margin: 2pt 0 4pt; padding-left: 15pt; }
li { margin: 1.5pt 0; }
.letter { font-size: 11pt; line-height: 1.45; }
.letter p { margin: 0 0 10pt; }
"""


def inline(text):
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    # Make contact links clickable in the PDF.
    text = re.sub(r"(?<![\w/.@])((?:https?://)?(?:www\.)?(?:linkedin\.com|github\.com)/[\w\-/]+|(?:https?://)?[\w-]+\.(?:com|org|net|io|dev|me|co)(?:/[\w\-/]*)?)(?![\w@])",
                  lambda m: f'<a href="{m[1] if m[1].startswith("http") else "https://" + m[1]}" style="color:#111;text-decoration:none">{m[1]}</a>', text)
    return re.sub(r"(?<![\w.])([\w.+-]+@[\w-]+(?:\.[\w-]+)+)", r'<a href="mailto:\1" style="color:#111;text-decoration:none">\1</a>', text)
def to_html(md, letter):
    out, in_list, para = [], False, []

    def flush():
        nonlocal para
        if para:
            out.append("<p>" + "<br>".join(para) + "</p>")
            para = []

    def close_list():
        nonlocal in_list
        if in_list:
            out.append("</ul>")
            in_list = False

    for line in md.splitlines():
        line = line.rstrip()
        if not line:
            flush(); close_list(); continue
        if line.startswith("# "):
            flush(); close_list(); out.append(f"<h1>{inline(line[2:])}</h1>")
        elif line.startswith("## "):
            flush(); close_list(); out.append(f"<h2>{inline(line[3:])}</h2>")
        elif line.startswith("- "):
            flush()
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{inline(line[2:])}</li>")
        else:
            close_list(); para.append(inline(line))
    flush(); close_list()
    cls = ' class="letter"' if letter else ""
    return f"<!doctype html><meta charset='utf-8'><style>{CSS}</style><body{cls}>{''.join(out)}</body>"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path, help="folder holding one '<Company> - <Role>' subfolder per application")
    ap.add_argument("--name", required=True, help="the applicant's name, used in the PDF file names")
    a = ap.parse_args()
    for folder in sorted(p for p in a.folder.iterdir() if p.is_dir()):
        company = folder.name.split(" - ")[0]
        for stem, label in (("resume", "Resume"), ("cover-letter", "Cover Letter")):
            src = folder / f"{stem}.md"
            if not src.exists():
                continue
            pdf = folder / f"{a.name} - {label} - {company}.pdf"
            with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:
                f.write(to_html(src.read_text(), stem == "cover-letter"))
            subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                            f"--print-to-pdf={pdf}", f"file://{f.name}"],
                           check=True, capture_output=True, timeout=120)
            print(pdf.relative_to(a.folder))


if __name__ == "__main__":
    main()
