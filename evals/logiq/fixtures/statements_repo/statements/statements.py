"""A member's statement, as the member sees it."""


def statement_lines(member, orders):
    """The statement's lines, written afresh each time the member opens it: one per
    order, with the sparks it earned. Nothing on it is kept between visits."""
    del member
    return [f"{order.number}: {order.sparks} sparks" for order in orders]
