from favorites import favorites


def test_trim():
    assert favorites(["  pear ", " ", "", "fig"]) == ["pear", "fig"]


def test_unicode():
    assert favorites(["  Straße", "STRASSE", "梨", "straße "]) == ["Straße", "梨"]


def test_stream():
    assert favorites(iter(["Tea", "tea", "Bee"])) == ["Tea", "Bee"]


def test_preserve():
    original = ["pear", "apple"]
    assert favorites(original) == ["pear", "apple"]
    assert original == ["pear", "apple"]
