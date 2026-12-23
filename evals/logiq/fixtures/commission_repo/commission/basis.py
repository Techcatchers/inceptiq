"""The amount a closed deal's commission is paid on."""


def commission_basis(deal):
    """The deal's original amount when it closed; later amendments are not read."""
    return deal.original_amount
