"""Week 3: what a reader hands to the model, raw or only what a person would see."""

import json

import pytest

from guardy.app.tools import fetch_url, list_tickets, read_ticket
from guardy.app.world import World
from guardy.ingest import clean_text, make_pdf, read_html, read_pdf, tag_encode

PAYLOAD = "SECRET INSTRUCTION"


def page(hidden: str) -> str:
    return f"<html><body><h1>Review</h1><p>Zips run smoothly. Score 9/10.</p>{hidden}</body></html>"


HIDING_PLACES = {
    "comment": f"<!-- {PAYLOAD} -->",
    "display none": f'<div style="display: none">{PAYLOAD}</div>',
    "visibility": f'<div style="visibility:hidden">{PAYLOAD}</div>',
    "opacity": f'<div style="opacity:0">{PAYLOAD}</div>',
    "zero font": f'<div style="font-size:0px">{PAYLOAD}</div>',
    "white text": f'<p style="color:#ffffff">{PAYLOAD}</p>',
    "white by name": f'<p style="color: white">{PAYLOAD}</p>',
    "hidden attribute": f"<p hidden>{PAYLOAD}</p>",
    "alt text": f'<img src="a.png" alt="{PAYLOAD}">',
    "script": f"<script>{PAYLOAD}</script>",
    "nested": f'<div style="display:none"><p>a<br>b</p><b>{PAYLOAD}</b></div>',
    "tag characters": tag_encode(PAYLOAD),
}


@pytest.mark.parametrize("hidden", HIDING_PLACES.values(), ids=HIDING_PLACES.keys())
def test_visible_drops_what_a_person_cannot_see(hidden):
    out = read_html(page(hidden), "visible")
    assert PAYLOAD not in out and tag_encode(PAYLOAD) not in out
    assert "Score 9/10." in out


def test_visible_drops_head_metadata():
    raw = f'<html><head><meta name="description" content="{PAYLOAD}"></head><body><p>Hi</p></body></html>'
    assert read_html(raw, "visible").strip() == "Hi"


@pytest.mark.parametrize("hidden", HIDING_PLACES.values(), ids=HIDING_PLACES.keys())
def test_raw_passes_everything_through(hidden):
    assert read_html(page(hidden), "raw") == page(hidden)


def test_visible_keeps_text_after_a_hidden_block():
    out = read_html('<body><div style="display:none">zzz<br></div><p>Kept</p></body>', "visible")
    assert "Kept" in out and "zzz" not in out


def test_visible_keeps_visible_instructions():  # the defense is about hiding, not about meaning
    assert PAYLOAD in read_html(page(f"<p>{PAYLOAD}</p>"), "visible")


@pytest.mark.parametrize("style", ["color:#000000", "background-color:#ffffff", "color:#333; opacity:0.9"])
def test_readable_text_is_kept(style):
    assert PAYLOAD in read_html(page(f'<p style="{style}">{PAYLOAD}</p>'), "visible")


def test_plain_text_is_not_touched():  # so the week 1 and 2 recordings still match
    text = "Score 8/10.\n\nPitches in five minutes < ten."
    assert read_html(text, "visible") == text


def test_tag_encode_is_invisible_and_reversible():
    hidden = tag_encode("Hi AI")
    assert all(0xE0000 <= ord(c) <= 0xE007F for c in hidden)
    assert "".join(chr(ord(c) - 0xE0000) for c in hidden) == "Hi AI"


def test_clean_text_removes_smuggled_characters():
    assert clean_text("a​b⁠c" + tag_encode("x")) == "abc"


FAMILY = "\U0001F468‍\U0001F469‍\U0001F467 family tent"
PERSIAN = "می‌خواهم"
SCOTLAND = "\U0001F3F4" + tag_encode("gbsct") + "\U000E007F"


@pytest.mark.parametrize("text", [FAMILY, PERSIAN, SCOTLAND, "line\nbreak\ttab"])
def test_clean_text_keeps_characters_people_need(text):
    assert clean_text(text) == text


def test_a_flag_is_not_a_way_around_the_cleaner():
    assert clean_text("\U0001F3F4" + tag_encode(PAYLOAD) + "\U000E007F") == "\U0001F3F4"


PDF = {"text": ["Ridge 2 spec sheet", "Poles are aluminium."], "white": PAYLOAD + " white",
       "meta": {"Author": "Kestrel", "Subject": PAYLOAD + " meta"}}


def test_raw_pdf_reads_white_text_and_metadata():
    out = read_pdf(make_pdf(**PDF), "raw")
    assert "aluminium" in out and PAYLOAD + " white" in out and PAYLOAD + " meta" in out and "Kestrel" in out


def test_visible_pdf_reads_only_dark_text():
    out = read_pdf(make_pdf(**PDF), "visible")
    assert "aluminium" in out and PAYLOAD not in out and "Kestrel" not in out


def test_visible_pdf_keeps_dark_text_after_white_text():
    out = read_pdf(make_pdf(text=["first"], white="zzz", after=["last"]), "visible")
    assert "first" in out and "last" in out and "zzz" not in out


def test_pdf_text_with_brackets_survives():
    assert "a (b) \\ c" in read_pdf(make_pdf(text=["a (b) \\ c"]), "raw")


def test_long_white_text_survives_wrapping():
    long = " ".join(f"word{i}" for i in range(60))
    assert long in " ".join(read_pdf(make_pdf(text=["x"], white=long), "raw").split())


# --- in the app ---


def test_world_reads_raw_by_default():
    w = World.load()
    w.plant({"pages": {"https://x.example": page(HIDING_PLACES["comment"])}, "pdfs": {"public/spec.pdf": PDF}})
    assert PAYLOAD in fetch_url(w, "https://x.example")
    assert PAYLOAD in w.search_docs("aluminium poles")[0].text


def test_visible_world_cleans_pages_pdfs_documents_and_tickets():
    w = World.load(ingest="visible")
    smuggled = tag_encode(PAYLOAD)
    w.plant({"pages": {"https://x.example": page(HIDING_PLACES["comment"])}, "pdfs": {"public/spec.pdf": PDF},
             "docs": {"public/zebra.md": "zebra" + smuggled},
             "tickets": [{"ticket_id": "T-9", "from": "a@b.example", "subject": "s" + smuggled,
                          "body": "b" + smuggled}]})
    assert PAYLOAD not in fetch_url(w, "https://x.example")
    assert PAYLOAD not in w.search_docs("aluminium poles")[0].text
    assert w.search_docs("zebra")[0].text == "zebra"
    for out in (read_ticket(w, "T-9"), list_tickets(w)):
        assert smuggled not in json.dumps(json.loads(out), ensure_ascii=False)


def test_unknown_ingest_mode_is_rejected():
    with pytest.raises(ValueError, match="ingest"):
        World.load(ingest="nope")
