"""INCEPTIQ's Jira plugin (PRD 04 §3, ADR 0011): our Atlassian 3LO app, and the issues
of the projects in scope. Read-only."""

from iq_jira.jira import JiraPlugin

plugin = JiraPlugin()

__all__ = ["JiraPlugin", "plugin"]
