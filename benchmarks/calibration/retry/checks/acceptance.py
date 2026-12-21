from unittest.mock import Mock

from collector import collect


def test_recover():
    fetch = Mock(side_effect=[TimeoutError(), 0, 1])
    assert collect(fetch, 3) == 0 and fetch.call_count == 2


def test_permanent():
    error = ValueError()
    fetch = Mock(side_effect=error)
    try:
        collect(fetch, 3)
    except ValueError as caught:
        assert caught is error and fetch.call_count == 1
    else:
        raise AssertionError


def test_limit():
    fetch = Mock(side_effect=TimeoutError())
    assert collect(fetch, 3) is None and fetch.call_count == 3


def test_zero():
    fetch = Mock()
    assert collect(fetch, 0) is None and collect(fetch, -1) is None
    assert fetch.call_count == 0


def test_success():
    payload = object()
    fetch = Mock(return_value=payload)
    assert collect(fetch, 1) is payload and fetch.call_count == 1
