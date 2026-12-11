"""Turn each application folder's resume.md and cover-letter.md into PDFs with Chrome's print engine.

Usage: python3 tools/make_pdfs.py <applications folder> --name "First Last" [--template classic|modern|compact] [--max-pages 1]
Each subfolder is named "<Company> - <Role>". Set CHROME_PATH if Chrome is not in the default macOS location.
After printing, each resume's page count is checked with pypdf when it is installed.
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
TEMPLATES = {
    "classic": CSS,
    "modern": CSS + """
body { font-family: "Avenir Next", "Segoe UI", Helvetica, Arial, sans-serif; color: #1d2733; }
h1 { font-size: 22pt; font-weight: 600; color: #0f3d5e; letter-spacing: 0.3pt; }
h2 { font-size: 10.5pt; text-transform: uppercase; letter-spacing: 1pt; color: #0f3d5e; border-bottom: 2px solid #0f3d5e; }
""",
    "compact": CSS + """
@page { size: Letter; margin: 0.45in 0.55in; }
body { font-size: 9.3pt; line-height: 1.22; }
h1 { font-size: 16pt; }
h2 { font-size: 10.5pt; margin: 6pt 0 2pt; }
ul { margin: 1pt 0 2pt; }
li { margin: 0.5pt 0; }
""",
}


def inline(text):
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    # Make contact links clickable in the PDF.
    text = re.sub(r"(?<![\w/.@])((?:https?://)?(?:www\.)?(?:linkedin\.com|github\.com)/[\w\-/]+|(?:https?://)?[\w-]+\.(?:com|org|net|io|dev|me|co)(?:/[\w\-/]*)?)(?![\w@])",
                  lambda m: f'<a href="{m[1] if m[1].startswith("http") else "https://" + m[1]}" style="color:#111;text-decoration:none">{m[1]}</a>', text)
    return re.sub(r"(?<![\w.])([\w.+-]+@[\w-]+(?:\.[\w-]+)+)", r'<a href="mailto:\1" style="color:#111;text-decoration:none">\1</a>', text)
def to_html(md, letter, template="classic"):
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
    return f"<!doctype html><meta charset='utf-8'><style>{TEMPLATES[template]}</style><body{cls}>{''.join(out)}</body>"


def page_count(pdf):
    """Pages in a PDF, or None when pypdf isn't installed."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return None
    return len(PdfReader(str(pdf)).pages)


def check_pages(pdf, max_pages):
    """A warning when a resume runs over max_pages, or a note that the check was skipped; None when it fits."""
    pages = page_count(pdf)
    if pages is None:
        return f"Page check skipped for {pdf.name}: pypdf is not installed. Open the PDF and count its pages."
    if pages > max_pages:
        return (f"WARNING: {pdf.name} runs {pages} pages; the limit is {max_pages}. Cut the weakest bullets "
                "or use --template compact, then run this again.")
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path, help="folder holding one '<Company> - <Role>' subfolder per application")
    ap.add_argument("--name", required=True, help="the applicant's name, used in the PDF file names")
    ap.add_argument("--template", choices=sorted(TEMPLATES), default="classic", help="the PDFs' look")
    ap.add_argument("--max-pages", type=int, default=1, help="warn when a resume runs longer (default 1)")
    a = ap.parse_args()
    for folder in sorted(p for p in a.folder.iterdir() if p.is_dir()):
        company = folder.name.split(" - ")[0]
        for stem, label in (("resume", "Resume"), ("cover-letter", "Cover Letter")):
            src = folder / f"{stem}.md"
            if not src.exists():
                continue
            pdf = folder / f"{a.name} - {label} - {company}.pdf"
            with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:
                f.write(to_html(src.read_text(), stem == "cover-letter", a.template))
            subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                            f"--print-to-pdf={pdf}", f"file://{f.name}"],
                           check=True, capture_output=True, timeout=120)
            print(pdf.relative_to(a.folder))
            if stem == "resume" and (note := check_pages(pdf, a.max_pages)):
                print(note)


if __name__ == "__main__":
    main()
