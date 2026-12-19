"""Safe text-search patterns."""


def contains_pattern(text: str) -> str:
    """A LIKE pattern that matches `text` as typed, anywhere in a value.

    `%` and `_` are wildcards in LIKE. A person typing "50%" or "a_b" means those characters, not
    "anything", so they are escaped (use with `escape="\\\\"`).
    """
    escaped = text.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
