"""INCEPTIQ's GitHub plugin (PRD 04 §3, ADR 0003 §4): a GitHub App, read with each user's own token."""

from iq_github.github import GithubPlugin

plugin = GithubPlugin()

__all__ = ["GithubPlugin", "plugin"]
