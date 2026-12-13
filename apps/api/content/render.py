"""A tiny, safe text format for legal pages edited in the admin.

Everything is HTML-escaped first, then: "## " / "### " lines become headings, lines
starting with "- " become list items, blank lines separate paragraphs and single line
breaks become <br>. No raw HTML from the admin ever reaches the page.
"""

from django.utils.html import escape


def render_text(text):
    blocks, out = [b for b in text.replace("\r\n", "\n").split("\n\n") if b.strip()], []
    for block in blocks:
        lines = [escape(line.rstrip()) for line in block.strip().split("\n")]
        if len(lines) == 1 and lines[0].startswith("### "):
            out.append(f"<h3>{lines[0][4:]}</h3>")
        elif len(lines) == 1 and lines[0].startswith("## "):
            out.append(f"<h2>{lines[0][3:]}</h2>")
        elif all(line.startswith("- ") for line in lines):
            out.append("<ul>" + "".join(f"<li>{line[2:]}</li>" for line in lines) + "</ul>")
        else:
            out.append("<p>" + "<br>".join(lines) + "</p>")
    return "\n".join(out)


def plain_text(text):
    """The same text for plain-text emails: headings without markers."""
    return "\n".join(
        line[3:] if line.startswith("## ") else line[4:] if line.startswith("### ") else line
        for line in text.replace("\r\n", "\n").split("\n")
    )
