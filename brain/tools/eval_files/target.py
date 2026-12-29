def clamp(value, low, high):
    return max(low, min(high, value))


def team_share(sales, sellers):
    return sales // sellers


def target(day, sellers, base=100):
    growth = 1.25 ** (day - 1)
    return int(base * growth * sellers)


def is_met(sales, day, sellers):
    return sales > target(day, sellers)
