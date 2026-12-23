"""INCEPTIQ's Azure DevOps Repos plugin (ADR 0019): Microsoft sign-in, or a personal
access token an admin pastes."""

from iq_azure_devops.azure_devops import AzureDevopsPlugin

plugin = AzureDevopsPlugin()

__all__ = ["AzureDevopsPlugin", "plugin"]
