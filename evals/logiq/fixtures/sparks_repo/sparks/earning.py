"""The sparks an order earns, and the items a customer sends back."""


def spark_earn(order, multiplier):
    """Sparks for an order at dispatch: one for every whole ten of each line's value."""
    return sum(line.value // 10 for line in order.lines) * multiplier


def returned_lines(order):
    """The order's lines a customer sent back, each with how many of its items came
    back; sparks earned on them are kept today."""
    return [(line, line.returned_qty) for line in order.lines if line.returned_qty]
