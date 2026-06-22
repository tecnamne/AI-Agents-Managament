"""GitLab Client

Handles GitLab operations via glab CLI.
"""

import asyncio
import json
import re

from ..config import config
from ..models import GitLabOperationError, GitRepository, GitPullRequest
from ..utils.structured_logger import get_logger
from .base_client import VCSClient, VCSProvider

logger = get_logger(__name__)


class GitLabClient(VCSClient):
    """GitLab operations using glab CLI"""

    provider = VCSProvider.GITLAB

    def __init__(self, glab_cli_path: str | None = None):
        self.glab_cli_path = glab_cli_path or config.GLAB_CLI_PATH
        self._logger = logger

    async def verify_repository_access(self, repository_url: str) -> bool:
        """Check if repository is accessible via glab CLI

        Args:
            repository_url: GitLab repository URL

        Returns:
            True if accessible
        """
        self._logger.info("gitlab_repository_verification_started", repository_url=repository_url)

        try:
            group, repo = self._parse_repository_url(repository_url)
            repo_path = f"{group}/{repo}"

            process = await asyncio.create_subprocess_exec(
                self.glab_cli_path,
                "repo",
                "view",
                repo_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)

            if process.returncode == 0:
                self._logger.info("gitlab_repository_verified", repository_url=repository_url)
                return True
            else:
                error = stderr.decode() if stderr else "Unknown error"
                self._logger.warning(
                    "gitlab_repository_not_accessible",
                    repository_url=repository_url,
                    error=error,
                )
                return False

        except Exception as e:
            self._logger.error(
                "gitlab_repository_verification_failed",
                repository_url=repository_url,
                error=str(e),
                exc_info=True,
            )
            return False

    async def get_repository_info(self, repository_url: str) -> GitRepository:
        """Get repository metadata

        Args:
            repository_url: GitLab repository URL

        Returns:
            GitRepository with metadata

        Raises:
            GitLabOperationError: If unable to get repository info
        """
        self._logger.info("gitlab_repository_info_started", repository_url=repository_url)

        try:
            group, repo = self._parse_repository_url(repository_url)
            repo_path = f"{group}/{repo}"

            # glab api to get project info
            process = await asyncio.create_subprocess_exec(
                self.glab_cli_path,
                "api",
                f"projects/{group}%2F{repo}",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)

            if process.returncode != 0:
                error = stderr.decode() if stderr else "Unknown error"
                self._logger.error(
                    "gitlab_repository_info_failed",
                    repository_url=repository_url,
                    error=error,
                )
                raise GitLabOperationError(f"Failed to get repository info: {error}")

            data = json.loads(stdout.decode())

            repo_info = GitRepository(
                name=data.get("path", repo),
                owner=data.get("namespace", {}).get("full_path", group),
                default_branch=data.get("default_branch", "main"),
                url=repository_url,
                provider="gitlab",
            )

            self._logger.info("gitlab_repository_info_completed", repository_url=repository_url)
            return repo_info

        except GitLabOperationError:
            raise
        except Exception as e:
            self._logger.error(
                "gitlab_repository_info_error",
                repository_url=repository_url,
                error=str(e),
                exc_info=True,
            )
            raise GitLabOperationError(f"Failed to get repository info: {e}") from e

    async def create_pull_request(
        self,
        repository_url: str,
        head_branch: str,
        base_branch: str,
        title: str,
        body: str,
    ) -> GitPullRequest:
        """Create merge request via glab CLI

        Args:
            repository_url: GitLab repository URL
            head_branch: Source branch
            base_branch: Target branch
            title: MR title
            body: MR description

        Returns:
            GitPullRequest with MR details

        Raises:
            GitLabOperationError: If MR creation fails
        """
        self._logger.info(
            "gitlab_merge_request_creation_started",
            repository_url=repository_url,
            head_branch=head_branch,
            base_branch=base_branch,
        )

        try:
            group, repo = self._parse_repository_url(repository_url)
            repo_path = f"{group}/{repo}"

            process = await asyncio.create_subprocess_exec(
                self.glab_cli_path,
                "mr",
                "create",
                "--repo",
                repo_path,
                "--title",
                title,
                "--description",
                body,
                "--source-branch",
                head_branch,
                "--target-branch",
                base_branch,
                "--yes",  # Skip confirmation
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=60)

            if process.returncode != 0:
                error = stderr.decode() if stderr else "Unknown error"
                self._logger.error(
                    "gitlab_merge_request_creation_failed",
                    repository_url=repository_url,
                    error=error,
                )
                raise GitLabOperationError(f"Failed to create merge request: {error}")

            # Parse MR URL from output
            mr_url = stdout.decode().strip()
            
            # Try to extract MR URL from output (glab may output other info)
            url_match = re.search(r"https://gitlab[^\s]+merge_requests/\d+", mr_url)
            if url_match:
                mr_url = url_match.group(0)

            # Extract MR number from URL
            mr_number_match = re.search(r"/merge_requests/(\d+)", mr_url)
            mr_number = int(mr_number_match.group(1)) if mr_number_match else 0

            pr = GitPullRequest(
                url=mr_url,
                number=mr_number,
                title=title,
                head_branch=head_branch,
                base_branch=base_branch,
                provider="gitlab",
            )

            self._logger.info(
                "gitlab_merge_request_created",
                mr_url=mr_url,
                mr_number=mr_number,
            )

            return pr

        except GitLabOperationError:
            raise
        except Exception as e:
            self._logger.error(
                "gitlab_merge_request_creation_error",
                repository_url=repository_url,
                error=str(e),
                exc_info=True,
            )
            raise GitLabOperationError(f"Failed to create merge request: {e}") from e

    def _parse_repository_url(self, repository_url: str) -> tuple[str, str]:
        """Parse GitLab repository URL

        Args:
            repository_url: GitLab repository URL

        Returns:
            Tuple of (group/namespace, repo)

        Raises:
            ValueError: If URL format is invalid
        """
        # Handle formats:
        # - https://gitlab.com/group/repo
        # - https://gitlab.com/group/subgroup/repo
        # - https://gitlab.example.com/group/repo (self-hosted)
        # - group/repo

        if "/" not in repository_url:
            raise ValueError("Invalid repository URL format")

        if repository_url.startswith("http"):
            # Extract from URL - handle nested groups
            # Match everything after gitlab domain until .git or end
            match = re.search(r"gitlab[^/]*/(.+?)(?:\.git)?/?$", repository_url)
            if not match:
                raise ValueError("Invalid GitLab URL format")
            
            full_path = match.group(1).rstrip("/")
            parts = full_path.rsplit("/", 1)
            
            if len(parts) != 2:
                raise ValueError("Invalid repository path, expected group/repo")
            
            return parts[0], parts[1]
        else:
            # Direct group/repo format
            parts = repository_url.rsplit("/", 1)
            if len(parts) != 2:
                raise ValueError("Invalid repository format, expected group/repo")
            return parts[0], parts[1]
