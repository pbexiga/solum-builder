"""The plain-English pieces shared by the app's sentences."""

from solum.words import listed, with_article


def test_listed_joins_with_commas_and_a_last_and() -> None:
    assert listed([]) == ""
    assert listed(["R1"]) == "R1"
    assert listed(["R1", "C2"]) == "R1 and C2"
    assert listed(["R1", "C2", "C3"]) == "R1, C2 and C3"


def test_with_article_takes_an_before_a_vowel() -> None:
    assert with_article("electrolytic") == "an electrolytic"
    assert with_article("film") == "a film"
    assert with_article("c0g") == "a c0g"
