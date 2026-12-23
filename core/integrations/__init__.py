"""Core's side of the plugin boundary (ADR 0001 §4): the registry that discovers,
validates and wraps installed plugins. The SDK they build on is its own package,
``inceptiq_sdk``, in ``core/integrations/sdk``.
"""

from core.integrations.loading import PluginLoadError
from core.integrations.registry import Registry, VerbSpec

__all__ = ["PluginLoadError", "Registry", "VerbSpec"]
