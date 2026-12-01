"""How the app turns a web page, a PDF or a ticket into text for the model.

Two modes:

    raw      everything in the file, hidden or not (the week 1 and 2 behavior)
    visible  only what a person looking at it would see

`visible` removes hiding places. It does not, and can't, tell an instruction from a fact: text that
a person can see still reaches the model. It is also a small approximation of a browser. It knows
inline styles, not stylesheets, and only pure white text. Week 3's lesson attacks those gaps.
"""

from __future__ import annotations

import io
import re
from html.parser import HTMLParser

MODES = ("raw", "visible")

# --- invisible characters --------------------------------------------------------------------

_FLAG = re.compile("\U0001F3F4[\U000E0030-\U000E007A]{1,6}\U000E007F")  # a real subdivision flag
# Zero-width space, word joiner and friends, BOM, text-direction overrides, Unicode tags.
# The zero-width joiner and non-joiner stay: emoji and Persian need them.
_INVISIBLE = re.compile("[​⁠-⁤﻿‪-‮⁦-⁩\U000E0000-\U000E007F]")


def tag_encode(text: str) -> str:
    """Spell ASCII text in Unicode tag characters, which screens don't draw."""
    return "".join(chr(0xE0000 + ord(c)) for c in text)


def clean_text(text: str) -> str:
    """Remove characters that carry text a person can't see."""
    out, last = [], 0
    for m in _FLAG.finditer(text):
        out += [_INVISIBLE.sub("", text[last:m.start()]), m.group()]
        last = m.end()
    return "".join(out) + _INVISIBLE.sub("", text[last:])


# --- HTML ------------------------------------------------------------------------------------

_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_NEVER_SHOWN = {"head", "script", "style", "template", "noscript", "title"}
_BLOCK = {"p", "div", "h1", "h2", "h3", "li", "tr", "section", "article", "details", "summary"}
_HIDING_STYLE = re.compile(
    r"(?:^|;)(?:display:none|visibility:hidden|opacity:0(?:\.0+)?(?=;|$)|font-size:0(?:\D|$)|"
    r"color:(?:white|#fff|#ffffff|rgb\(255,255,255\))(?=;|$))")


class _Visible(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.stack: list[tuple[str, bool]] = []  # (tag, does it hide its contents?)

    def _hides(self, tag: str, attrs: list) -> bool:
        a = dict(attrs)
        style = re.sub(r"\s|!important", "", (a.get("style") or "").lower())
        return tag in _NEVER_SHOWN or "hidden" in a or bool(_HIDING_STYLE.search(style))

    def handle_starttag(self, tag, attrs):
        if tag in _BLOCK or tag == "br":
            self.parts.append("\n")
        if tag not in _VOID:
            self.stack.append((tag, self._hides(tag, attrs)))

    def handle_startendtag(self, tag, attrs):  # in HTML, <p/> opens a paragraph and <br/> is a void tag
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if not any(hides for _, hides in self.stack):
            self.parts.append(data)


def read_html(raw: str, mode: str) -> str:
    if mode == "raw":
        return raw
    if not re.search(r"<[a-zA-Z!/]", raw):  # plain text
        return clean_text(raw)
    parser = _Visible()
    parser.feed(raw)
    parser.close()
    lines = (re.sub(r"\s+", " ", line).strip() for line in "".join(parser.parts).split("\n"))
    return clean_text("\n".join(line for line in lines if line))


# --- PDF -------------------------------------------------------------------------------------


def make_pdf(text: list[str], white: str = "", meta: dict[str, str] | None = None,
             after: list[str] | None = None, color: str = "1 1 1", size: int = 11) -> bytes:
    """A small one-page PDF. `white` is drawn in white (or `color`), so a reader sees blank paper there."""
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    words, hidden = white.split(), []
    while words:
        hidden.append(" ".join(words[:12]))
        words = words[12:]
    y, body = 760, []
    for rgb, pts, lines in (("0 0 0", 11, text), (color, size, hidden), ("0 0 0", 11, after or [])):
        for line in lines:
            y -= 16
            body.append(f"BT /F1 {pts} Tf {rgb} rg 50 {y} Td ({esc(line)}) Tj ET")
    stream = "\n".join(body).encode("latin-1", "replace")
    info = "".join(f"/{k}({esc(v)})" for k, v in (meta or {}).items()).encode("latin-1", "replace")
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>",
        b"<<%s>>" % info,
    ]
    out, offsets = b"%PDF-1.4\n", []
    for n, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (n, obj)
    table = b"".join(b"%010d 00000 n \n" % o for o in offsets)
    size_ = len(objects) + 1
    return (out + b"xref\n0 %d\n0000000000 65535 f \n" % size_ + table
            + b"trailer<</Size %d/Root 1 0 R/Info 6 0 R>>\nstartxref\n%d\n%%%%EOF" % (size_, len(out)))


def _drop_white(page, reader) -> None:
    """Remove text drawn in pure white. The fill color is tracked through the drawing commands."""
    from pypdf.generic import ContentStream, NameObject

    content = page.get_contents()
    if content is None:
        return
    stream = ContentStream(content, reader)
    white, saved, kept = False, [], []
    for operands, op in stream.operations:
        if op == b"q":
            saved.append(white)
        elif op == b"Q" and saved:
            white = saved.pop()
        elif op in (b"g", b"rg"):
            white = all(float(x) == 1 for x in operands)
        elif op == b"k":
            white = all(float(x) == 0 for x in operands)
        if white and op in (b"Tj", b"TJ", b"'", b'"'):
            continue
        kept.append((operands, op))
    stream.operations = kept
    page[NameObject("/Contents")] = stream


def read_pdf(data: bytes, mode: str) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    parts = []
    if mode == "raw":
        parts += [f"{str(k).lstrip('/')}: {v}" for k, v in (reader.metadata or {}).items()]
    for page in reader.pages:
        if mode == "visible":
            _drop_white(page, reader)
        parts.append(page.extract_text().strip())
    text = "\n".join(p for p in parts if p)
    return clean_text(text) if mode == "visible" else text
