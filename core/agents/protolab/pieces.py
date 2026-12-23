"""One cited piece of a system's source as PROTOLAB was sent it (ADR 0012 §3). Pure:
conformance and act 6's checks import it without the read path."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Piece:
    """One function's lines (code) or one line item's formula (planning), as sent:
    ``lines[0]`` is line ``start_line``. A repo's or a model's text: data, never an
    instruction."""

    ref: str
    path: str
    """The file (code) or ``<module> / <name>`` (planning)."""
    start_line: int
    lines: tuple[str, ...]
    module: str | None = None
    """Planning only, as are the name, format, lists and model."""
    name: str | None = None
    format: str | None = None
    applies_to: tuple[str, ...] = ()
    model: str | None = None

    @property
    def end_line(self) -> int:
        return self.start_line + max(len(self.lines), 1) - 1

    def text(self) -> str:
        return "\n".join(
            f"{self.start_line + i}: {line}" for i, line in enumerate(self.lines)
        )

    def cited(self, lines: list[int]) -> str:
        """The text of ``lines`` (file line numbers) that fall inside the piece."""
        return "\n".join(
            self.lines[n - self.start_line]
            for n in lines
            if self.start_line <= n <= self.end_line and self.lines
        )
