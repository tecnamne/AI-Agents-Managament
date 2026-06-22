"""VCS Integration Module

Handles Git operations via CLI tools for GitHub and GitLab.
Provides a unified interface for repository operations.
"""

from .base_client import VCSClient, VCSProvider
from .github_client import GitHubClient
from .gitlab_client import GitLabClient
from .vcs_factory import create_vcs_client, detect_vcs_provider

__all__ = [
    "VCSClient",
    "VCSProvider",
    "GitHubClient",
    "GitLabClient",
    "create_vcs_client",
    "detect_vcs_provider",
]
