"""INCEPTIQ's Anaplan plugin (PRD 04 §3, ADR 0003 §5, ADR 0006): our tenant's OAuth 2.0
client, and the structure of the models in scope. Read-only."""

from iq_anaplan.anaplan import AnaplanPlugin

plugin = AnaplanPlugin()

__all__ = ["AnaplanPlugin", "plugin"]
