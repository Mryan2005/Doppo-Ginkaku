def fits(capacity, weights):
    return all(item <= capacity for item in weights)
