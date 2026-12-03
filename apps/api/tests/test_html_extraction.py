"""Reading HTML pages (#114): the page's own text, with its headings, and nothing else."""

import pytest

from docent_api.chunking import chunk_blocks
from docent_api.documents import FILE_TYPES
from docent_api.extraction import UnreadableDocument, extract_html

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Holiday entitlement - GOV.UK</title>
  <style>body { font-family: sans-serif }</style>
  <script>window.track("page view")</script>
</head>
<body>
  <header class="site"><a href="/">GOV.UK</a> <input name="q" placeholder="Search"></header>
  <nav><ul>
    <li><a href="/">Home</a></li><li><a href="/work">Working, jobs and pensions</a></li>
  </ul></nav>
  <main>
    <article>
      <header><h1>Holiday entitlement</h1></header>
      <p>Almost all workers are legally entitled to <strong>5.6 weeks</strong>
         paid holiday a year &ndash; known as statutory leave entitlement.</p>
      <h2>Part-time workers</h2>
      <p>Part-time workers get at least 5.6 weeks&rsquo; holiday,
         which works out at fewer than 28 days.</p>
      <table>
        <tr><th>Days worked a week</th><th>Holiday entitlement</th></tr>
        <tr><td><p>3 days</p><p>(Monday to Wednesday)</p></td><td>16.8 days</td></tr>
      </table>
      <div hidden>Old guidance that no longer applies.</div>
      <span aria-hidden="true">&#9733;</span>
      <h2>Bank holidays</h2>
      <ul><li>Bank holidays can be included in statutory leave.</li></ul>
      <footer><p>Last updated 14 March 2024</p></footer>
    </article>
  </main>
  <aside>Related content: Maternity pay</aside>
  <form><label>Is this page useful?</label><button>Yes</button></form>
  <footer>&copy; Crown copyright. Cookies. Accessibility statement.</footer>
  <noscript>Turn on JavaScript</noscript>
</body>
</html>
"""


def text_of(html: str | bytes) -> str:
    data = html.encode() if isinstance(html, str) else html
    return "\n".join(block.text for block in extract_html(data))


def test_html_files_are_accepted() -> None:
    assert FILE_TYPES[".html"] == FILE_TYPES[".htm"] == "html"


def test_the_page_is_read_with_its_headings_as_heading_paths() -> None:
    chunks = chunk_blocks(extract_html(PAGE.encode()))

    by_text = {chunk.content: chunk.heading_path for chunk in chunks}
    part_time = next(chunk for chunk in chunks if "Part-time workers get" in chunk.content)
    assert part_time.heading_path == ("Holiday entitlement", "Part-time workers")
    assert any("Bank holidays can be included" in text for text in by_text)
    dash = chr(0x2013)  # &ndash;, decoded
    assert f"5.6 weeks paid holiday a year {dash} known as statutory" in chunks[0].content


def test_scripts_styles_navigation_and_page_furniture_are_left_out() -> None:
    text = text_of(PAGE)

    for left_out in (
        "font-family",
        "page view",
        "GOV.UK",  # the site header, and the title in <head>
        "Working, jobs and pensions",
        "Related content",
        "Is this page useful",
        "Crown copyright",
        "Turn on JavaScript",
        "Old guidance",
        "★",
    ):
        assert left_out not in text, left_out
    # The article's own header and footer are its content.
    assert "Holiday entitlement" in text
    assert "Last updated 14 March 2024" in text


def test_text_is_plain_never_tags_and_tables_are_read_by_row() -> None:
    text = text_of(PAGE)

    assert "<" not in text and "&" not in text
    assert "Days worked a week | Holiday entitlement" in text
    assert "3 days (Monday to Wednesday) | 16.8 days" in text
    assert "5.6 weeks’ holiday" in text


def test_the_declared_character_set_is_used() -> None:
    page = '<meta charset="windows-1252"><p>Caf\xe9 opening hours</p>'.encode("cp1252")

    assert text_of(page) == "Café opening hours"


def test_unclosed_and_malformed_markup_still_reads() -> None:
    assert text_of("<p>First<p>Second<div>Third</span>") == "First\nSecond\nThird"


@pytest.mark.parametrize(
    "page",
    [
        b"",
        b"<html><head><title>Loading</title><script>render()</script></head><body></body></html>",
        b"<nav>Home</nav><footer>Contact</footer>",
        b"<h1>Only a heading</h1>",
    ],
    ids=["empty", "built-by-javascript", "only-furniture", "only-a-heading"],
)
def test_a_page_with_no_readable_text_fails_with_a_reason(page: bytes) -> None:
    with pytest.raises(UnreadableDocument, match="No text was found in this web page"):
        extract_html(page)


def test_a_binary_file_named_html_fails_with_a_reason() -> None:
    with pytest.raises(UnreadableDocument, match="binary content"):
        extract_html(b"%PDF-1.7\x00\x01\x02 not a web page")


def blocks_of(html: str) -> list[tuple[str, int | None]]:
    return [(block.text, block.heading_level) for block in extract_html(html.encode())]


@pytest.mark.parametrize(
    ("page", "expected"),
    [
        ("<html><head><title>T</title><body><h1>Hi</h1><p>text</p>", [("Hi", 1), ("text", None)]),
        ("<p hidden>x<p>y</p><p>z</p>", [("y", None), ("z", None)]),
        (
            "<ul><li hidden>a<li>b<li>c</ul><p>after</p>",
            [("b", None), ("c", None), ("after", None)],
        ),
        ("<div><p hidden>x</div><p>y</p>", [("y", None)]),
        ("<p><span hidden>x</p><p>y</p>", [("y", None)]),
    ],
    ids=["head-not-closed", "hidden-p", "hidden-li", "hidden-p-in-div", "hidden-span"],
)
def test_elements_whose_end_tags_are_left_out_close_as_in_a_browser(
    page: str, expected: list[tuple[str, int | None]]
) -> None:
    assert blocks_of(page) == expected


def test_a_hidden_icon_or_button_leaves_its_heading_and_paragraph_whole() -> None:
    page = (
        '<h2><a aria-hidden="TRUE" href="#install"><svg><path d="M0"/></svg></a>Install</h2>'
        '<p>Click <i class="icon" aria-hidden="true"></i> Save to <button>Copy</button>continue</p>'
    )

    assert blocks_of(page) == [("Install", 2), ("Click Save to continue", None)]


def test_table_rows_without_end_tags_and_tables_inside_cells_read_by_row() -> None:
    assert blocks_of("<table><tr><td>a<td>b<tr><td>c<td>d</table><p>after</p>") == [
        ("a | b", None),
        ("c | d", None),
        ("after", None),
    ]
    assert blocks_of("<table><tr><td>a</td></table><h2>H</h2><p>b</p>") == [
        ("a", None),
        ("H", 2),
        ("b", None),
    ]
    nested = "<table><tr><td>a<table><tr><td>in1<td>in2</table></td><td>b</td></tr></table>"
    assert blocks_of(nested) == [("in1 | in2", None), ("a | b", None)]


def test_a_site_header_is_left_out_but_a_sections_header_is_kept() -> None:
    page = (
        "<body><header><a href='/'>My blog</a></header>"
        "<section><header><h1>Post title</h1></header><p>Body</p></section></body>"
    )

    assert blocks_of(page) == [("Post title", 1), ("Body", None)]


def test_preformatted_text_keeps_its_lines() -> None:
    assert blocks_of("<pre>line one\n  line two\n</pre><p>after</p>") == [
        ("line one", None),
        ("  line two", None),
        ("after", None),
    ]


def test_found_in_page_text_is_kept() -> None:
    page = '<details><summary>More</summary><div hidden="until-found">The detail</div></details>'

    assert blocks_of(page) == [("More", None), ("The detail", None)]


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (
            b'<meta charset="iso-8859-1"><p>' + bytes([0x93]) + b"hi" + bytes([0x94]) + b"</p>",
            chr(0x201C) + "hi" + chr(0x201D),
        ),
        (b'<meta charset="us-ascii"><p>caf' + bytes([0xE9]) + b"</p>", "caf" + chr(0xE9)),
        ('<meta charset="utf-16"><p>café</p>'.encode(), "café"),
        ('<meta charset="idna"><p>café</p>'.encode(), "café"),
        (b'<meta charset="rot13"><p>plain</p>', "plain"),
        ("<p>café</p>".encode("utf-16"), "café"),
        (b'<?xml version="1.0" encoding="utf-8"?><p>xhtml</p>', "xhtml"),
    ],
    ids=[
        "latin-1-is-cp1252",
        "ascii-is-cp1252",
        "utf-16-declared-in-ascii",
        "idna",
        "rot13",
        "utf-16-with-bom",
        "xml-declaration",
    ],
)
def test_the_encoding_is_chosen_as_a_browser_would(data: bytes, expected: str) -> None:
    assert text_of(data) == expected
