"""Exporting a Conversation to Markdown (#118): how an answer and its sources are written."""

from docent_api.conversations import _answer


def citation(number: int, passage: str | None = "A quoted passage.", **more: object) -> dict:  # type: ignore[type-arg]
    return {
        "number": number,
        "document_name": "leave.md",
        "heading_path": ["Leave", "Carry-over"],
        "page": None,
        "passage": passage,
        "access_lost": passage is None,
        **more,
    }


def message(content: str, citations: list[dict], **more: object) -> dict:  # type: ignore[type-arg]
    return {
        "content": content,
        "citations": citations,
        "status": "complete",
        "outcome": "answered",
        **more,
    }


def test_sources_are_numbered_as_the_app_shows_them() -> None:
    # The model cited passages 3 and 1; the app shows them as 1 and 2, in reading order.
    text = "\n".join(
        _answer(
            message(
                "Up to 10 days carry over [3]. The rest is lost [1].",
                [
                    citation(1, "The rest is forfeited."),
                    citation(3, "Up to 10 days carry over.", page=4),
                ],
            )
        )
    )

    assert "Up to 10 days carry over [1]. The rest is lost [2]." in text
    assert (
        "[1] leave.md \u203a Leave \u203a Carry-over, page 4\n\n> Up to 10 days carry over." in text
    )
    assert "[2] leave.md \u203a Leave \u203a Carry-over\n\n> The rest is forfeited." in text
    assert "**Sources**" in text


def test_a_passage_no_longer_readable_is_left_out() -> None:
    text = "\n".join(_answer(message("Ten days [1].", [citation(1, passage=None)])))

    assert "You no longer have access to this passage." in text
    assert "A quoted passage" not in text


def test_a_decline_lists_the_closest_passages() -> None:
    text = "\n".join(
        _answer(
            message("I couldn’t find that in your documents.", [citation(2)], outcome="declined")
        )
    )

    assert "**Closest passages**" in text and "**Sources**" not in text
    assert "[1] leave.md" in text


def test_a_multi_line_passage_stays_quoted() -> None:
    text = "\n".join(_answer(message("Yes [1].", [citation(1, "First line.\n\nSecond line.")])))

    assert "> First line.\n>\n> Second line." in text


def test_an_answer_cut_off_says_so() -> None:
    text = "\n".join(_answer(message("Up to", [], status="interrupted")))

    assert "*This answer was cut off.*" in text


def test_an_answer_that_never_finished_says_so() -> None:
    text = "\n".join(_answer(message("Up to", [], status="streaming")))

    assert "*This answer was cut off.*" in text
