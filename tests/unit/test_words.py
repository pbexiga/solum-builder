"""The plain-English pieces shared by the app's sentences."""

from solum.words import listed, with_article


def test_listed_joins_with_commas_and_a_last_and() -> None:
    assert listed([]) == ""
    assert listed(["R1"]) == "R1"
    assert listed(["R1", "C2"]) == "R1 and C2"
    assert listed(["R1", "C2", "C3"]) == "R1, C2 and C3"


def test_listed_names_a_few_then_counts_and_takes_another_separator() -> None:
    assert listed(["a", "b", "c", "d", "e"], 3) == "a, b, c and 2 more"
    assert listed(["a", "b", "c"], 3) == "a, b and c"
    assert listed(["x, y", "z", "w"], sep="; ") == "x, y; z and w"
    assert listed(["x, y", "z", "w"], 2, "; ") == "x, y; z and 1 more"


def test_with_article_takes_an_before_a_vowel() -> None:
    assert with_article("electrolytic") == "an electrolytic"
    assert with_article("film") == "a film"
    assert with_article("c0g") == "a c0g"
