import os

from pydantic import BaseModel, Field

from app.shared.errors import PayloadTooLargeError, ValidationError as AppValidationError

# Limits from README
MAX_FILES = 20
MAX_FILE_SIZE = 64 * 1024  # 64 KiB
MAX_AGGREGATE_SIZE = 256 * 1024  # 256 KiB

# Dangerous path patterns
_TRAVERSAL_PATTERNS = ("..", "~")
_FORBIDDEN_PREFIXES = ("/", "\\")


class FileChange(BaseModel):
    path: str
    before: str
    after: str


class ProposalInput(BaseModel):
    summary: str = Field(min_length=1, max_length=5000)
    changes: list[FileChange] = Field(min_length=1)


def validate_proposal(proposal: ProposalInput, manifest_paths: set[str]) -> None:
    """Validate a proposal against the input manifest and security rules."""
    if len(proposal.changes) > MAX_FILES:
        raise PayloadTooLargeError(f"Proposal exceeds {MAX_FILES} file limit")

    seen_paths: set[str] = set()
    total_size = 0

    for change in proposal.changes:
        path = change.path

        # Path traversal
        for pattern in _TRAVERSAL_PATTERNS:
            if pattern in path:
                raise AppValidationError(f"Path traversal in: {path}")

        # Absolute paths
        for prefix in _FORBIDDEN_PREFIXES:
            if path.startswith(prefix):
                raise AppValidationError(f"Absolute path not allowed: {path}")

        # Normalize
        normalized = os.path.normpath(path)
        if normalized != path and normalized + "/" != path:
            raise AppValidationError(f"Path normalization mismatch: {path}")

        # Must be in manifest
        if path not in manifest_paths:
            raise AppValidationError(f"Path not in input manifest: {path}")

        # Duplicate
        if path in seen_paths:
            raise AppValidationError(f"Duplicate path: {path}")
        seen_paths.add(path)

        # No-op
        if change.before == change.after:
            raise AppValidationError(f"No-op change for: {path}")

        # Size
        after_size = len(change.after.encode("utf-8"))
        if after_size > MAX_FILE_SIZE:
            raise PayloadTooLargeError(f"File {path} exceeds {MAX_FILE_SIZE} byte limit")
        total_size += after_size

    if total_size > MAX_AGGREGATE_SIZE:
        raise PayloadTooLargeError(
            f"Aggregate result size {total_size} exceeds {MAX_AGGREGATE_SIZE} byte limit"
        )
