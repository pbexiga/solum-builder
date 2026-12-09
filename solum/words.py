"""Plain-English pieces shared by the sentences the app shows."""


def listed(words: list[str], shown: int | None = None, sep: str = ", ") -> str:
    """`a`, `a and b`, `a, b and c`; past `shown` words, `a, b, c and 2 more`. `sep` joins
    all but the last two (`"; "` when the words hold commas themselves)."""
    if shown is not None and len(words) > shown:
        return f"{sep.join(words[:shown])} and {len(words) - shown} more"
    return " and ".join([sep.join(words[:-1]), words[-1]] if len(words) > 1 else words)


def with_article(word: str) -> str:
    """`a film`, `an electrolytic`: by its first letter."""
    return f"{'an' if word[:1].lower() in 'aeiou' else 'a'} {word}"
