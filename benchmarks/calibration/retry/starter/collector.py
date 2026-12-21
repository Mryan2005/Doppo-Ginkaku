def collect(fetch, attempts):
    try:
        return fetch()
    except TimeoutError:
        return None
