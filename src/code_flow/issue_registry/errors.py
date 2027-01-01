"""Exceptions raised by the issue registry."""


class IssueRegistryError(Exception):
    """Base error for issue registry failures."""


class ConfigurationError(IssueRegistryError):
    """Raised when required issue registry configuration is missing."""


class IssueNotFoundError(IssueRegistryError):
    """Raised when an issue id does not exist in the repository."""

    def __init__(self, issue_id: str) -> None:
        self.issue_id = issue_id
        super().__init__(f"issue {issue_id!r} not found in repository")


class InvalidMatchError(IssueRegistryError):
    """Raised when the matcher returns an issue id absent from the repository."""
