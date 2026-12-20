"""Independent behavior checks run from the submitted project's root."""
from dictionary import suggest


def test_prefix():
    assert suggest(["  Straße  ", "Kasse", " Strasser", "Altstrasse"], " STRASS ") == ["Straße", "Strasser"]


def test_blank():
    assert suggest(["foo", ""], " \t") == []


def test_order():
    assert suggest(["aZ ", " AZ", "aß", "ASS", "ab"], "a") == ["aZ", "aß", "ab"]


def test_limit():
    assert suggest(["x", " X ", "xx", "xxx", "xxxx", "xxxxx"], "X") == ["x", "xx", "xxx", "xxxx"]


def forbidden():
    raise AssertionError("a word was read past the limit")
    yield


def test_nonpositive():
    for n in (0, -1):
        assert suggest(forbidden(), "p", n) == []


def test_lazy():
    def words():
        yield from ["ab", "sun", "SUN", "Sea"]
        yield from forbidden()

    assert suggest(words(), "s", 2) == ["sun", "Sea"]


def test_input():
    words = ["  Beta", "BETA ", "b", "bravo "]
    assert suggest(words, "b", 2) == ["Beta", "b"]
    assert words == ["  Beta", "BETA ", "b", "bravo "]
