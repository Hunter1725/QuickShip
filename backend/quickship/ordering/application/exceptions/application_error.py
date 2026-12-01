"""Base and rule-violation exceptions for application use cases."""

from ...domain.errors import DomainError


class ApplicationError(Exception):
    """Base class for failures meaningful at the application boundary."""


class ApplicationRuleViolationError(ApplicationError):
    """A domain invariant prevented a requested use case from completing."""

    def __init__(self, domain_error: DomainError) -> None:
        super().__init__(str(domain_error))
        self.domain_error = domain_error
