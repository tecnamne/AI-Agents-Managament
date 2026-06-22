"""Abstract VCS Client

Base class for GitHub and GitLab clients.
"""

from abc import ABC, abstractmethod
from enum import Enum

from ..models import GitRepository, GitPullRequest


class VCSProvider(str, Enum):
    """Supported VCS providers"""
    GITHUB = "github"
    GITLAB = "gitlab"


class VCSClient(ABC):
    """Abstract base class for VCS operations"""

    provider: VCSProvider

    @abstractmethod
    async def verify_repository_access(self, repository_url: str) -> bool:
        """Check if repository is accessible

        Args:
            repository_url: Repository URL

        Returns:
            True if accessible
        """
        pass

    @abstractmethod
    async def get_repository_info(self, repository_url: str) -> GitRepository:
        """Get repository metadata

        Args:
            repository_url: Repository URL

        Returns:
            GitRepository with metadata

        Raises:
            VCSOperationError: If unable to get repository info
        """
        pass

    @abstractmethod
    async def create_pull_request(
        self,
        repository_url: str,
        head_branch: str,
        base_branch: str,
        title: str,
        body: str,
    ) -> GitPullRequest:
        """Create pull/merge request

        Args:
            repository_url: Repository URL
            head_branch: Source branch
            base_branch: Target branch
            title: PR/MR title
            body: PR/MR body

        Returns:
            GitPullRequest with PR/MR details

        Raises:
            VCSOperationError: If PR/MR creation fails
        """
        pass

    @abstractmethod
    def _parse_repository_url(self, repository_url: str) -> tuple[str, str]:
        """Parse repository URL

        Args:
            repository_url: Repository URL

        Returns:
            Tuple of (owner/group, repo)

        Raises:
            ValueError: If URL format is invalid
        """
        pass
