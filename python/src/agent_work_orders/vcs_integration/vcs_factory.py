"""VCS Factory

Creates appropriate VCS client based on repository URL.
"""

import re
from typing import TYPE_CHECKING

from .base_client import VCSClient, VCSProvider
from .github_client import GitHubClient
from .gitlab_client import GitLabClient

if TYPE_CHECKING:
    pass


def detect_vcs_provider(repository_url: str) -> VCSProvider:
    """Detect VCS provider from repository URL

    Args:
        repository_url: Repository URL

    Returns:
        VCSProvider enum value

    Raises:
        ValueError: If provider cannot be detected
    """
    url_lower = repository_url.lower()

    # GitHub patterns
    if "github.com" in url_lower or "github.dev" in url_lower:
        return VCSProvider.GITHUB

    # GitLab patterns (including self-hosted)
    if "gitlab" in url_lower:
        return VCSProvider.GITLAB

    # Check for common self-hosted GitLab indicators
    # GitLab URLs often have /api/v4 or /-/ patterns
    if re.search(r"/api/v4|/-/", repository_url):
        return VCSProvider.GITLAB

    raise ValueError(
        f"Cannot detect VCS provider from URL: {repository_url}. "
        "Supported providers: GitHub (github.com), GitLab (gitlab.com or self-hosted with 'gitlab' in domain)"
    )


def create_vcs_client(repository_url: str) -> VCSClient:
    """Create appropriate VCS client for repository

    Args:
        repository_url: Repository URL

    Returns:
        VCSClient instance (GitHubClient or GitLabClient)

    Raises:
        ValueError: If provider cannot be detected
    """
    provider = detect_vcs_provider(repository_url)

    if provider == VCSProvider.GITHUB:
        return GitHubClient()
    elif provider == VCSProvider.GITLAB:
        return GitLabClient()
    else:
        raise ValueError(f"Unsupported VCS provider: {provider}")


def is_supported_repository(repository_url: str) -> bool:
    """Check if repository URL is from a supported provider

    Args:
        repository_url: Repository URL

    Returns:
        True if supported, False otherwise
    """
    try:
        detect_vcs_provider(repository_url)
        return True
    except ValueError:
        return False
