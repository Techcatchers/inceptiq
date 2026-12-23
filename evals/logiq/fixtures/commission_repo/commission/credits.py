"""Customer credits against a deal's commission basis."""


def net_of_customer_credits(deal):
    """The basis after customer credits, netted one invoice at a time."""
    basis = 0
    for invoice in deal.invoices:
        applied = sum(c.amount for c in invoice.credits if c.applied)
        basis += max(invoice.amount - applied, 0)
    return basis
