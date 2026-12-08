"""Citation verification by quote matching (ADR 0007): supported, unsupported, partly quoted,
and paraphrased claims, and the quotes held back while the answer streams."""

import pytest

from docent_api.verification import (
    NO_PASSAGE,
    NO_QUOTE,
    NOT_FOUND,
    TOO_SHORT,
    QuoteFilter,
    split_answer,
    verify,
)

HOLIDAY = (
    "Most workers who work a 5-day week must receive at least 28 days’ paid annual leave a "
    "year. This is the equivalent of 5.6 weeks of holiday."
)
SICK_PAY = (
    "Statutory Sick Pay (SSP) is £118.75 a week. It's paid for up to 28 weeks. You must be "
    "classed as an employee and have done some work for your employer."
)
PASSAGES = [HOLIDAY, SICK_PAY]


def check(answer: str, *quotes: tuple[int, str]):  # type: ignore[no-untyped-def]
    return verify(answer, list(quotes), PASSAGES)


def test_a_claim_whose_quote_is_in_its_passage_is_verified() -> None:
    result = check(
        "Workers on a 5-day week get at least 28 days a year [1].",
        (1, "must receive at least 28 days’ paid annual leave a year"),
    )

    assert result.answer == "Workers on a 5-day week get at least 28 days a year [1]."
    assert result.removed == [] and result.checked == 1


def test_case_whitespace_punctuation_and_quote_marks_do_not_matter() -> None:
    result = check(
        "SSP is £118.75 a week [2].",
        (2, "statutory sick pay (ssp)   is £118.75 a week"),
    )
    assert result.checked == 1
    result = check("It lasts 28 weeks [2].", (2, "It’s paid for up to 28 weeks"))
    assert result.checked == 1


def test_an_unsupported_claim_is_removed_with_its_reason() -> None:
    result = check(
        "You get 28 days [1]. SSP lasts 40 weeks [2].",
        (1, "at least 28 days’ paid annual leave"),
        (2, "paid for up to 40 weeks"),
    )

    assert result.answer == "You get 28 days [1]."
    assert [(r.text, r.reason) for r in result.removed] == [("SSP lasts 40 weeks.", NOT_FOUND)]


def test_a_paraphrased_quote_does_not_verify() -> None:
    result = check(
        "Five-day workers get 5.6 weeks [1].",
        (1, "five-day workers are owed 5.6 weeks of holiday"),
    )

    assert result.checked == 0 and result.removed[0].reason == NOT_FOUND


def test_a_partial_quote_with_an_ellipsis_verifies_when_its_parts_are_in_order() -> None:
    supported = check(
        "You must be an employee who has worked [2].",
        (2, "You must be classed as an employee … done some work for your employer"),
    )
    reversed_parts = check(
        "You must be an employee who has worked [2].",
        (2, "done some work for your employer … You must be classed as an employee"),
    )

    assert supported.checked == 1
    assert reversed_parts.checked == 0


def test_a_quote_of_one_or_two_words_is_too_short_to_verify() -> None:
    result = check("It is weekly [2].", (2, "a week"))

    assert result.removed[0].reason == TOO_SHORT


def test_words_must_match_whole() -> None:
    # "28 weeks" is in the passage, "8 weeks" only inside it.
    result = check("Up to 8 weeks [2].", (2, "for up to 8 weeks"))

    assert result.checked == 0


def test_missing_quotes_and_invented_passages_fail() -> None:
    result = check("You get 28 days [1]. And a car [7].")

    assert [r.reason for r in result.removed] == [NO_QUOTE, NO_PASSAGE]
    assert result.answer == ""


def test_a_sentence_keeps_its_verified_citations_and_loses_the_rest() -> None:
    result = check(
        "Workers get 28 days and SSP [1][2].",
        (1, "at least 28 days’ paid annual leave"),
        (2, "statutory sick pay is paid monthly"),
    )

    assert result.answer == "Workers get 28 days and SSP [1]."
    assert result.removed == []
    assert [c.verified for c in result.claims[0].citations] == [True, False]


def test_quotes_pair_with_citations_in_order_of_use() -> None:
    result = check(
        "You get 28 days [1]. That is 5.6 weeks [1].",
        (1, "at least 28 days’ paid annual leave"),
        (1, "the equivalent of 5.6 weeks of holiday"),
    )

    assert result.checked == 2


def test_sentences_that_cite_nothing_and_list_items_are_handled() -> None:
    result = check(
        "Here is what applies.\n- 28 days of leave [1]\n- 40 weeks of SSP [2]",
        (1, "at least 28 days’ paid annual leave"),
        (2, "paid for up to 40 weeks"),
    )

    assert result.answer == "Here is what applies.\n- 28 days of leave [1]"
    assert result.removed[0].text == "40 weeks of SSP"


def test_the_quotes_are_split_from_the_answer() -> None:
    raw = 'You get 28 days [1].\n\nQuotes:\n[1] "at least 28 days’ paid annual leave"\nnoise\n'

    text, quotes = split_answer(raw)

    assert text == "You get 28 days [1]."
    assert quotes == [(1, "at least 28 days’ paid annual leave")]


@pytest.mark.parametrize("size", [1, 2, 5, 9, 200])
def test_the_quotes_never_stream_to_the_reader(size: int) -> None:
    raw = 'You get 28 days [1]. Quotes: are fine mid-line.\n\nQuotes:\n[1] "at least 28 days"\n'
    shown = QuoteFilter()

    streamed = "".join(shown.feed(raw[i : i + size]) for i in range(0, len(raw), size))
    streamed += shown.finish()

    assert streamed.strip() == "You get 28 days [1]. Quotes: are fine mid-line."


def test_a_last_line_that_only_looks_like_the_heading_is_shown_in_the_end() -> None:
    shown = QuoteFilter()

    streamed = shown.feed("You get 28 days [1].\nQuo") + shown.finish()

    assert streamed == "You get 28 days [1].\nQuo"


# --- Cases found in review and live answers -----------------------------------------------


def test_one_quote_per_passage_verifies_every_sentence_citing_it() -> None:
    result = check(
        "You get 28 days [1]. That is 5.6 weeks of holiday [1]. SSP is weekly [2].",
        (1, "the equivalent of 5.6 weeks of holiday"),
        (2, "Statutory Sick Pay (SSP) is £118.75 a week"),
    )

    assert result.removed == [] and result.checked == 3


@pytest.mark.parametrize(
    "heading",
    ["Quotes:", "Quotes", "Quote:", "**Quotes:**", "**Quotes**:", "### Quotes", "Sources:"],
)
def test_forms_of_the_quotes_heading_are_recognised_and_never_streamed(heading: str) -> None:
    raw = f'You get 28 days [1].\n\n{heading}\n[1] "at least 28 days’ paid annual leave"\n'
    shown = QuoteFilter()

    streamed = "".join(shown.feed(raw[i : i + 3]) for i in range(0, len(raw), 3))
    streamed += shown.finish()
    text, quotes = split_answer(raw)

    assert streamed.strip() == "You get 28 days [1]."
    assert (text, quotes) == ("You get 28 days [1].", [(1, "at least 28 days’ paid annual leave")])


def test_quotes_on_the_heading_line_or_with_windows_line_ends_are_read() -> None:
    same_line = 'You get 28 days [1].\nQuotes: [1] "at least 28 days’ paid annual leave"'
    crlf = 'You get 28 days [1].\r\n\r\nQuotes:\r\n[1] "at least 28 days’ paid annual leave"\r\n'

    for raw in (same_line, crlf):
        assert split_answer(raw)[1] == [(1, "at least 28 days’ paid annual leave")]


def test_abbreviations_list_numbers_and_wrapped_lines_stay_in_their_claim() -> None:
    result = check(
        "The rate e.g. in the U.K. is weekly [2].\n1. Workers get 28 days [1]\n"
        "A sentence that\nwraps onto a new line [7].",
        (2, "Statutory Sick Pay (SSP) is £118.75 a week"),
        (1, "at least 28 days’ paid annual leave"),
    )

    assert [claim.text for claim in result.claims] == [
        "The rate e.g. in the U.K. is weekly [2].",
        "1. Workers get 28 days [1]",
        "A sentence that\nwraps onto a new line [7].",
    ]
    assert result.answer == "The rate e.g. in the U.K. is weekly [2].\n1. Workers get 28 days [1]"


def test_a_removed_list_item_leaves_no_gap() -> None:
    result = check(
        "- 28 days [1].\n- 40 weeks [2].\n- 5.6 weeks [1].",
        (1, "at least 28 days’ paid annual leave"),
        (2, "paid for up to 40 weeks"),
        (1, "the equivalent of 5.6 weeks of holiday"),
    )

    assert result.answer == "- 28 days [1].\n- 5.6 weeks [1]."
    assert result.removed[0].text == "40 weeks."


@pytest.mark.parametrize(
    ("quote", "verified"),
    [
        ("is 118.75 a week", True),  # without the £
        ("is £ 118.75 a week", True),
        ("is £11875 a week", False),  # a different number
        ("sick pay (SSP) is £118,75", False),  # 118,75 isn't 118.75
        ("classed as an employee & have done", True),
    ],
)
def test_numbers_symbols_and_ampersands(quote: str, verified: bool) -> None:
    assert check("SSP [2].", (2, quote)).checked == int(verified)


def test_a_failing_quote_is_not_rescued_by_another_quote_for_the_same_passage() -> None:
    result = check(
        "You get 28 days [1]. Unused days are paid out [1].",
        (1, "at least 28 days’ paid annual leave"),
        (1, "unused days are paid out at the end of the year"),
    )

    assert result.answer == "You get 28 days [1]."
    assert result.removed[0].reason == NOT_FOUND


# --- Answers written without Citation markers (#58) ---------------------------------------


def test_verified_quotes_are_tied_to_an_uncited_answer_sentence_they_match() -> None:
    result = check(
        "Most workers get at least 28 days' paid leave a year. SSP is £118.75 a week.",
        (1, "must receive at least 28 days’ paid annual leave a year"),
        (2, "Statutory Sick Pay (SSP) is £118.75 a week"),
    )

    assert result.attached
    assert result.answer == (
        "Most workers get at least 28 days' paid leave a year [1]. SSP is £118.75 a week [2]."
    )
    assert result.checked == 2 and result.removed == []


def test_a_quote_not_in_its_passage_is_never_attached() -> None:
    result = check(
        "SSP is paid for up to 40 weeks.",
        (2, "paid for up to 40 weeks"),  # the passage says 28
    )

    assert not result.attached and result.checked == 0
    assert result.answer == "SSP is paid for up to 40 weeks."


def test_a_quote_is_attached_only_to_a_sentence_sharing_its_words() -> None:
    result = check(
        "Here is what I found. The rules differ by employer.",
        (1, "must receive at least 28 days’ paid annual leave a year"),
    )

    assert not result.attached and result.checked == 0


def test_an_answer_that_cites_anything_is_left_as_written() -> None:
    result = check(
        "You get 28 days [1]. That is 5.6 weeks of holiday.",
        (1, "at least 28 days’ paid annual leave"),
        (1, "the equivalent of 5.6 weeks of holiday"),
    )

    assert not result.attached
    assert result.answer == "You get 28 days [1]. That is 5.6 weeks of holiday."


def test_an_attached_citation_is_checked_against_the_quote_it_was_attached_for() -> None:
    result = check(
        "Workers get at least 28 days of paid annual leave a year.",
        (1, "you get 40 days of leave"),  # not in the passage
        (1, "at least 28 days’ paid annual leave a year"),
    )

    assert result.attached and result.checked == 1 and result.removed == []


def test_a_sentence_stating_a_number_the_quote_lacks_is_never_cited_by_it() -> None:
    contradicts = check("SSP is paid for up to 52 weeks.", (2, "It's paid for up to 28 weeks"))
    other = check(
        "Full-time workers get 28 days paid leave. "
        "Part-time workers on 3 days get 16.8 days a year.",
        (1, "at least 28 days’ paid annual leave a year"),
    )

    assert not contradicts.attached and contradicts.checked == 0
    assert other.answer.startswith("Full-time workers get 28 days paid leave [1].")
    assert "16.8 days a year [1]" not in other.answer


@pytest.mark.parametrize("ending", [".", ":", "…", ").", '."', "**"])
def test_markers_go_before_closing_punctuation(ending: str) -> None:
    result = check(
        f"Workers get at least 28 days of paid annual leave a year{ending}",
        (1, "at least 28 days’ paid annual leave a year"),
    )

    assert result.answer.startswith("Workers get at least 28 days of paid annual leave a year [1]")


RATES = """The rates change on 1 April every year.

|  | 21 and over | 18 to 20 | Under 18 | Apprentice |
| --- | --- | --- | --- | --- |
| April 2026 | £12.71 | £10.85 | £8 | £8 |"""


def test_a_value_quoted_with_its_column_heading_verifies_in_a_table() -> None:
    # The model reads a cell with its row, then its column heading, which comes first (#156).
    verification = verify(
        "From April 2026 it is £12.71 an hour [1].",
        [(1, "April 2026 | £12.71 … 21 and over")],
        [RATES],
    )

    assert [c.verified for c in verification.claims[0].citations] == [True]


def test_every_part_of_a_table_quote_must_still_be_in_the_passage() -> None:
    verification = verify(
        "From April 2026 it is £12.71 an hour [1].",
        [(1, "April 2026 | £12.71 … 25 and over")],
        [RATES],
    )

    assert [c.verified for c in verification.claims[0].citations] == [False]
    assert not verification.claims[0].kept


def test_an_unmarked_answer_quoting_a_table_gets_its_citation() -> None:
    verification = verify(
        "The minimum hourly wage from April 2026 is £12.71 per hour.",
        [(1, "April 2026 | £12.71 … 21 and over")],
        [RATES],
    )

    assert verification.attached
    assert [c.number for c in verification.claims[0].citations] == [1]


def test_prose_beside_a_table_still_needs_its_parts_in_order() -> None:
    passage = (
        "Sick pay is not paid for the first three days. Holiday pay is paid from day one.\n\n"
        + RATES
    )
    verification = verify(
        "Holiday pay is not paid [1].", [(1, "holiday pay … is not paid")], [passage]
    )

    assert [c.verified for c in verification.claims[0].citations] == [False]


def test_a_word_or_web_page_table_quote_verifies_too() -> None:
    # Extraction writes their rows as "a | b | c", each a paragraph of its own.
    passage = " | 21 and over | 18 to 20\n\nApril 2026 | £12.71 | £10.85"
    verification = verify(
        "From April 2026 it is £12.71 an hour [1].",
        [(1, "April 2026 | £12.71 … 21 and over")],
        [passage],
    )

    assert [c.verified for c in verification.claims[0].citations] == [True]
