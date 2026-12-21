from deck import fits


def test_sum():
    assert fits(7, [3, 3, 3]) is False
    assert fits(9, [1, 3, 2]) is True


def test_exact():
    assert fits(5, [2, 3]) is True


def test_empty():
    assert fits(0, iter(())) is True


def test_stop():
    def weights():
        yield 3
        yield 2
        raise AssertionError

    assert fits(4, weights()) is False
