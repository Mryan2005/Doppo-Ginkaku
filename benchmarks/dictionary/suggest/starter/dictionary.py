"""Completion for the dictionary search box."""


def suggest(words, query, limit=4):
    key = query.lower()
    matches = [word for word in words if word.lower().startswith(key)]
    return matches[:limit]
