"""Group Mailer core: storage, variables, scanning, sending and the Service."""

from .models import (
    ConflictError,
    GroupMailerError,
    NotFoundError,
    SendError,
    ValidationError,
)
from .service import Service

__all__ = [
    "ConflictError",
    "GroupMailerError",
    "NotFoundError",
    "SendError",
    "Service",
    "ValidationError",
]
