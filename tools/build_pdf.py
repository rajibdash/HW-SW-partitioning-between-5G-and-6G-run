#!/usr/bin/env python3
"""Build the PDF version of README.md.

Needs Python 3.11 or later, Google Chrome (or Chromium or Edge), an internet connection
for the Mermaid diagrams, and two Python packages:

  python3 -m venv .venv
  .venv/bin/pip install --only-binary :all: markdown pymupdf
  .venv/bin/python tools/build_pdf.py

Set the CHROME environment variable if the browser is not found.

Author: Rajib Dash
"""
import argparse
import html
import itertools
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit(f"This needs Python 3.11 or later, but this is Python {sys.version.split()[0]}.")

try:
    import markdown
    import pymupdf
except ImportError as error:
    sys.exit(f"Missing package: {error.name}. "
             "Run: pip install --only-binary :all: markdown pymupdf")

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "docs" / "5G_vs_6G_Hardware_Partitioning_Deployment.pdf"
REPO = "https://github.com/rajibdash/HW-SW-partitioning-between-5G-and-6G-run/blob/main/"
AUTHOR = "Rajib Dash"
TITLE = "Hardware partitioning between 5G vs 6G run on real deployment"
COVER = f"""<div class="cover"><h1>{TITLE}</h1>
<p>Hardware/software co-design for baseband systems that run more than one radio access
technology</p>
<p>Objectives and vision, site partition and rollout, MRSS arbitrator design, simulator results
and roadmap</p>
<p class="note">{AUTHOR} · December 2026<br>
Figures are model results or design targets unless a trial is cited.</p></div>"""

# Main sections start on a new page, except the ones that begin with these words
SAME_PAGE = ("4. ", "5. ", "7. ", "12. ", "Reference C", "Reference D", "Documents",
             "References", "License")
H2_SIZE, H3_SIZE = 18, 13      # points, also used to find the headings in the PDF

CSS = f"""
@page {{ size: A4; margin: 20mm 16mm 18mm }}
body {{ font: 10pt/1.42 Helvetica, Arial, sans-serif; color: #0f172a; margin: 0 }}
h2 {{ break-before: page; font-size: {H2_SIZE}pt; border-bottom: 2px solid #1d4ed8;
     padding-bottom: 5px; margin: 0 0 12px }}
h2.flow {{ break-before: auto; margin-top: 30px }}
h3 {{ font-size: {H3_SIZE}pt; margin: 18px 0 6px; color: #1e3a8a }}
h4 {{ font-size: 11pt; margin: 14px 0 5px }}
h2, h3, h4 {{ break-after: avoid }}
p {{ margin: 6px 0 }}
p:has(>strong:only-child), p:has(+table), p:has(+pre), p:has(+ul), p:has(+ol),
p:has(+.mermaid) {{ break-after: avoid }}
li {{ margin: 2px 0; break-inside: avoid }}
a {{ color: #1d4ed8; text-decoration: none }}
table {{ border-collapse: collapse; width: 100%; font-size: 8.3pt; line-height: 1.32;
        margin: 8px 0 12px }}
table:not(:has(tbody tr:nth-child(11))) {{ break-inside: avoid }}
thead {{ display: table-header-group }}
tr {{ break-inside: avoid }}
th {{ background: #e8eefb }}
th, td {{ border: 1px solid #cbd5e1; padding: 3.5px 6px; vertical-align: top;
         overflow-wrap: break-word }}
pre {{ background: #f6f8fa; border: 1px solid #e2e8f0; padding: 7px;
      font: 7.2pt/1.3 Menlo, Consolas, monospace; white-space: pre }}
pre:has(code.language-text) {{ font-size: 6.5pt }}    /* wide text drawings */
code {{ font-family: Menlo, Consolas, monospace; font-size: 88% }}
pre code {{ font-size: 100% }}
blockquote {{ margin: 8px 0; padding: 4px 12px; border-left: 4px solid #f59e0b;
             background: #fffbeb }}
img {{ width: 100% }}
/* Badges come from the web. They stay in a row and must not fill the page like a diagram */
img[src^="http"] {{ width: auto; height: 6mm; margin: 0 1.2mm 1.6mm 0; vertical-align: middle }}
.mermaid {{ text-align: center; margin: 10px 0; break-inside: avoid }}
.mermaid svg {{ max-height: 135mm; max-width: 100% !important }}
.cover {{ height: 240mm; display: flex; flex-direction: column; justify-content: center }}
.cover h1 {{ font-size: 30pt; line-height: 1.15; margin: 0 0 14px; color: #1e3a8a }}
.cover p {{ font-size: 13pt; color: #334155; max-width: 150mm }}
.cover .note {{ font-size: 10.5pt; margin-top: 40mm }}
.toc {{ break-before: page }}
.toc h1 {{ font-size: 18pt; border-bottom: 2px solid #1d4ed8; padding-bottom: 5px;
          margin: 0 0 8px }}
.toc a {{ display: flex; color: #0f172a; font-size: 9pt; line-height: 1.5 }}
.toc .l2 {{ font-weight: 700; margin-top: 5px }}
.toc .l3 {{ padding-left: 14px }}
.toc i {{ flex: 1; border-bottom: 1px dotted #94a3b8; margin: 0 6px 4px }}
"""

SCRIPT = """<script type="module">
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
mermaid.initialize({startOnLoad: false, theme: "neutral",
                    state: {nodeSpacing: 110, rankSpacing: 60}});
let n = 0;    // each diagram needs its own id, otherwise they are drawn on top of each other
for (const e of document.querySelectorAll(".mermaid"))
  e.innerHTML = (await mermaid.render("diagram" + n++, e.textContent)).svg;
</script>"""


def find_browser():
    """Path of an installed browser that can print to PDF.

    Why: Chrome, Chromium and Edge have different names and folders on each system. The CHROME
    environment variable is tried first. Stops with a clear message if nothing is found.
    """
    names = [os.environ.get("CHROME"), "google-chrome", "google-chrome-stable", "chromium",
             "chromium-browser", "chrome", "msedge",
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             "/Applications/Chromium.app/Contents/MacOS/Chromium",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
             r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]
    for name in filter(None, names):
        path = shutil.which(name)
        if path:
            return path
    sys.exit("No Chrome, Chromium or Edge found. Set the CHROME environment variable.")


def slug(text, _separator="-"):
    """Heading text to anchor id, with the same rule as GitHub.

    The links inside the README, such as #112-mrss-arbitrator, then also work in the PDF.
    Python-Markdown passes a separator, which is not needed here.
    """
    return re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")


def to_html(text):
    """Convert the README to HTML. Returns the body and its (level, id, title) headings.

    Why changes are needed: GitHub shows some things that a PDF cannot, such as collapsed parts
    and relative links, and its Markdown rules are a little more relaxed.
    How: small text replacements first, then Python-Markdown. Each step is explained below.
    """
    # The PDF has its own cover and contents
    text = text.split("\n", 1)[1]
    start = text.index("## Contents")
    end = text.index("\n## ", start) + 1
    text = "## About this document\n" + text[:start] + text[end:]
    # Collapsed parts are shown in full
    text = re.sub(r"</?details>\n", "", text)
    text = re.sub(r"<summary>(.*?)</summary>", r"**\1**", text)
    text = re.sub(r"```mermaid\n(.*?)```",
                  lambda m: f'<div class="mermaid">{html.escape(m[1])}</div>', text, flags=re.S)
    # Links to files point to GitHub, images stay local
    text = re.sub(r"(?<!!)\[([^\]]+)\]\(\./([^)]+)\)", rf"[\1]({REPO}\2)", text)
    # Python-Markdown needs an empty line before a list, GitHub does not
    text = re.sub(r"(?m)^(?![-*|>\s]|\d+\. )(.+)\n(?=[-*] |1\. )", r"\1\n\n", text)
    body = markdown.Markdown(
        extensions=["tables", "fenced_code", "toc", "sane_lists"],
        extension_configs={"toc": {"slugify": slug}}).convert(text)
    heads = [(int(level), anchor, html.unescape(re.sub("<.*?>", "", title)))
             for level, anchor, title in re.findall(r'<h([23]) id="([^"]+)">(.*?)</h\1>', body)]
    for level, anchor, title in heads:
        if level == 2 and title.startswith(SAME_PAGE):
            body = body.replace(f'<h2 id="{anchor}">', f'<h2 class="flow" id="{anchor}">')
    return link_citations(link_sections(body)), heads


def link_sections(body):
    """Turn every mention of a section, case or reference into a link.

    Why: the README links only some of them, and a reader of a long PDF wants to jump.
    How: headings give the number of each section, such as 8.5, A4 or Case 3. The text between
    the HTML tags is searched for these numbers. Links, headings and code stay as they are.
    Lists and ranges such as "sections 7.4, 8 and 11.7" get one link for each number.
    """
    anchors = {}
    for anchor, title in re.findall(r'<h[2-4][^>]* id="([^"]+)">(.*?)</h[2-4]>', body):
        number = re.match(r"(Case \d+|Reference [A-D]|A?\d+(?:\.\d+)*)\b", title)
        if number:
            anchors.setdefault(number[1], anchor)

    def link(text, name):
        """The text as a link, if there is a section with this name."""
        return f'<a href="#{anchors[name]}">{text}</a>' if name in anchors else text

    def mention(match):
        """Link one mention. A single number is linked together with its word."""
        word, numbers = match[1], match[2]
        prefix = "Case " if word.lower().startswith("case") else ""
        if re.fullmatch(r"[A\d.]+", numbers):
            return link(match[0], prefix + numbers)
        return f"{word} " + re.sub(r"A?\d+(?:\.\d+)*", lambda n: link(n[0], prefix + n[0]),
                                   numbers)

    number = r"A?\d+(?:\.\d+)*"
    several = re.compile(rf"\b([Ss]ections?|[Cc]ases?) ({number}(?:(?:, | and | to ){number})*)")
    result, closed = [], 0                                 # closed: inside a tag to be skipped
    for part in re.split(r"(<[^>]+>)", body):
        tag = re.match(r"<(/?)(a|h[1-6]|pre|code|div)\b", part)
        if tag:
            closed += -1 if tag[1] else 1
        elif not closed and not part.startswith("<"):
            part = several.sub(mention, part)
            part = re.sub(r"\bReference [A-D]\b", lambda m: link(m[0], m[0]), part)
        result.append(part)
    return "".join(result)


def link_citations(body):
    """Let a citation such as [11] jump to its own entry, not only to the list."""
    text, entries = body.split('id="references">', 1)
    count = itertools.count(1)
    entries = re.sub(r"<li>", lambda _: f'<li id="ref-{next(count)}">', entries)
    text = re.sub(r'<a href="#references">\[(\d+)\]', r'<a href="#ref-\1">[\1]', text)
    return text + 'id="references">' + entries


def add_page_numbers(body, pages):
    """Print the page after each link in the reading guide, for readers on paper."""
    start = body.index("<table>")
    end = body.index("</table>", start)
    guide = re.sub(r'<a href="#([^"]+)">[^<]*</a>',
                   lambda m: f'{m[0]}&nbsp;<small>(p.&nbsp;{pages.get(m[1], "000")})</small>',
                   body[start:end])
    return body[:start] + guide + body[end:]


def render(body, heads, pages, browser, folder):
    """Print the complete document with the browser and return it as an open PDF.

    pages gives the page number of each heading for the table of contents. It is empty in the
    first pass, where "000" keeps the space free.
    """
    toc = "".join(f'<a class="l{level}" href="#{anchor}"><span>{html.escape(title)}</span><i></i>'
                  f'<span>{pages.get(anchor, "000")}</span></a>' for level, anchor, title in heads)
    page = (f'<!doctype html><meta charset="utf-8"><title>{TITLE}</title><style>{CSS}</style>'
            f'{COVER}<div class="toc"><h1>Contents</h1>{toc}</div>'
            f'{add_page_numbers(body, pages)}{SCRIPT}')
    source, target = folder / "page.html", folder / "page.pdf"
    source.write_text(page, encoding="utf-8")
    target.unlink(missing_ok=True)
    result = subprocess.run(
        [browser, "--headless=new", "--disable-gpu", f"--user-data-dir={folder / 'profile'}",
         "--no-pdf-header-footer", "--virtual-time-budget=30000", "--allow-file-access-from-files",
         f"--print-to-pdf={target}", source.as_uri()], capture_output=True, text=True, timeout=120)
    if not target.exists():
        sys.exit(f"The browser did not create a PDF:\n{result.stderr}")
    return pymupdf.open(stream=target.read_bytes(), filetype="pdf")


def find_headings(doc, heads):
    """Page number and height on the page of every heading, found by its text and font size.

    Why: the browser decides where pages break, so the numbers are only known afterwards.
    How: headings are searched in order, starting at the page of the one before. A long
    heading can use two lines, so it is enough that a line is the start of the title.
    """
    def lines(page, size):
        """Lines on a page with about this font size, as {text without spaces: height}."""
        found = {}
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                if abs(line["spans"][0]["size"] - size) < 1.2:
                    text = re.sub(r"\s", "", "".join(s["text"] for s in line["spans"]))
                    found.setdefault(text, line["bbox"][1])
        return found
    pages, places = {}, {}
    # Skip the cover and the contents, which end before the first section
    page = next(n for n in range(1, len(doc))
                if re.sub(r"\s", "", heads[0][2]) in lines(doc[n], H2_SIZE))
    for level, anchor, title in heads:
        wanted, size = re.sub(r"\s", "", title), H2_SIZE if level == 2 else H3_SIZE
        for n in range(page, len(doc)):
            place = next((y for text, y in lines(doc[n], size).items()
                          if text and wanted.startswith(text)), None)
            if place is not None:
                pages[anchor], places[anchor], page = n + 1, place, n
                break
        else:
            sys.exit(f"Heading not found in the PDF: {title}")
    return pages, places


def direct_links(doc, places):
    """Let all links inside the document point to a page and a position.

    Why: the browser writes links to names, which some PDF viewers do not follow. It also shrinks
    the pages a little without correcting the height of the names, so they are up to 60 points
    too high.
    How: the real height of each heading is known from places. A straight line through the
    heights of all headings gives the correction for other targets, such as single references.
    Stops if a link has no target. Returns the number of links.
    """
    names, count = doc.resolve_names(), 0

    def height(name):
        """Height of a name as the browser wrote it, counted from the top of the page."""
        return doc[names[name]["page"]].rect.height - names[name]["to"][1]
    known = {height(name): y for name, y in places.items() if name in names and height(name) > 1}
    slope, start = statistics.linear_regression(list(known), list(known.values()))
    for page in doc:
        for old in page.get_links():
            if old["kind"] == pymupdf.LINK_URI:
                continue
            name = old.get("nameddest") or old.get("name")
            if name not in names or names[name]["page"] < 0:
                sys.exit(f"Link without a target on page {page.number + 1}: {old}")
            top = places.get(name, start + slope * height(name))
            page.delete_link(old)
            page.insert_link({"kind": pymupdf.LINK_GOTO, "from": old["from"],
                              "page": names[name]["page"], "to": pymupdf.Point(0, max(0, top - 6))})
            count += 1
    return count


def finish(doc, heads, pages, places):
    """Add running titles, page numbers, bookmarks and the document properties.

    This is done after printing, because the browser cannot show the section name on a page.
    The running title is the section at the top of the page. Each page links to the contents.
    """
    starts = {pages[anchor]: title for level, anchor, title in reversed(heads)
              if level == 2 and places[anchor] < 90}       # sections that begin a page
    later = {pages[anchor]: title for level, anchor, title in heads if level == 2}
    style, section = dict(fontsize=7.5, color=(.4, .45, .5)), ""
    for n, page in enumerate(doc, 1):
        section, following = starts.get(n, section), later.get(n)
        if n == 1:
            continue
        width, height, number = page.rect.width, page.rect.height, f"{n} / {len(doc)}"
        page.insert_text((45, height - 26), TITLE, **style)
        page.insert_text((width - 45 - pymupdf.get_text_length(number, fontsize=7.5), height - 26),
                         number, **style)
        if section:
            page.insert_text((45, 30), section, **style)
        if n > 2:
            page.insert_text((width / 2 + 40, height - 26), "Contents", fontsize=7.5,
                             color=(.11, .31, .85))
            page.insert_link({"kind": pymupdf.LINK_GOTO, "page": 1, "to": pymupdf.Point(0, 0),
                              "from": pymupdf.Rect(width / 2 + 36, height - 36,
                                                   width / 2 + 78, height - 22)})
        section = following or section                     # for the next page
    doc.set_toc([[level - 1, title, pages[anchor],
                  {"kind": pymupdf.LINK_GOTO, "page": pages[anchor] - 1,
                   "to": pymupdf.Point(0, max(0, places[anchor] - 6))}]
                 for level, anchor, title in heads])
    doc.set_metadata({"title": TITLE, "author": AUTHOR})


def main():
    """Build the PDF in two passes and save it only if all checks succeed.

    The first pass finds the page numbers, the second prints them in the contents. If a check
    fails, the script stops before saving, so the existing PDF stays as it is.
    """
    parser = argparse.ArgumentParser(description="Build the PDF version of README.md.")
    parser.add_argument("-o", "--output", type=Path, default=OUTPUT, help="PDF file to write")
    output, browser = parser.parse_args().output, find_browser()
    body, heads = to_html((ROOT / "README.md").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as name:
        folder = Path(name).resolve()
        for image in set(re.findall(r'<img [^>]*src="\./([^"]+)"', body)):
            (folder / image).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / image, folder / image)
        # The first pass finds the page numbers, the second prints them in the contents
        pages, _ = find_headings(render(body, heads, {}, browser, folder), heads)
        doc = render(body, heads, pages, browser, folder)
    final, places = find_headings(doc, heads)
    if final != pages:
        sys.exit("Page numbers changed between the two passes.")
    text = "".join(page.get_text() for page in doc)
    if "sequenceDiagram" in text or "flowchart LR" in text:
        sys.exit("The diagrams were not drawn. Check the internet connection and the Mermaid code.")
    links = direct_links(doc, places)
    finish(doc, heads, pages, places)
    doc.save(output, garbage=3, deflate=True)
    print(f"{output}: {len(doc)} pages, {len(heads)} bookmarks, {links} links")


if __name__ == "__main__":
    main()
