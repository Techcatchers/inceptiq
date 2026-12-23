"""The CR's ID, a person's reference and the composer's ticket, split from
``schemas.py`` so a module ``schemas.py`` imports can use them too."""

import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

CR_ID = r"^CR-\d{4,}$"
CrId = Annotated[str, StringConstraints(pattern=CR_ID)]


class PersonRef(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: uuid.UUID
    display_name: str


class TicketIn(BaseModel):
    """The ticket the composer attached (ADR 0011 §5; ADR 0004 §10 row 13, amended 26
    Nov 2026): the connection's plugin ID and the ticket's key there. No URL and no
    text, so a request can't be pointed at a page of the client's choosing: the CR
    takes both from the synced row."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    system: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    key: Annotated[str, StringConstraints(min_length=1, max_length=200)]
