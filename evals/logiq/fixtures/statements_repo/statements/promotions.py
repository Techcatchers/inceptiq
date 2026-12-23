"""Sales that multiply the sparks an order earns."""


def spark_multiplier(order, sales):
    """The sale multiplier for an order, matched on the day the order was dispatched."""
    for sale in sales:
        if sale.starts <= order.dispatched_on <= sale.ends:
            return sale.multiplier
    return 1
