from enum import StrEnum


class UserRole(StrEnum):
    USER = "USER"
    ADMIN = "ADMIN"


class TaskStatus(StrEnum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class TaskVisibility(StrEnum):
    VISIBLE = "VISIBLE"
    AUTO_HIDDEN = "AUTO_HIDDEN"
    REMOVED = "REMOVED"


class ApplicationStatus(StrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class ApplicationCloseReason(StrEnum):
    POSTER_REJECTED = "POSTER_REJECTED"
    OTHER_SELECTED = "OTHER_SELECTED"
    TASK_CANCELLED = "TASK_CANCELLED"
    TASK_REOPENED = "TASK_REOPENED"
    ADMIN_REMOVED = "ADMIN_REMOVED"
    USER_BANNED = "USER_BANNED"


class ReviewRating(StrEnum):
    GOOD = "GOOD"
    BAD = "BAD"


class ReportHandleStatus(StrEnum):
    PENDING = "PENDING"
    DISMISSED = "DISMISSED"
    ACTION_TAKEN = "ACTION_TAKEN"


class AuditActorType(StrEnum):
    ADMIN = "ADMIN"
    SYSTEM = "SYSTEM"


class ViewerRole(StrEnum):
    GUEST = "GUEST"
    STRANGER = "STRANGER"
    APPLICANT = "APPLICANT"
    MATCHED_BOOSTER = "MATCHED_BOOSTER"
    POSTER = "POSTER"
    ADMIN = "ADMIN"


class AllowedAction(StrEnum):
    EDIT = "edit"
    CANCEL = "cancel"
    REOPEN = "reopen"
    COMPLETE = "complete"
    APPLY = "apply"
    WITHDRAW = "withdraw"
    ACCEPT_APPLICANT = "accept_applicant"
    REVIEW = "review"
    REPORT = "report"
    VIEW_CONTACT = "view_contact"


class ErrorCode(StrEnum):
    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    ACCOUNT_BANNED = "ACCOUNT_BANNED"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    INVALID_STATE_TRANSITION = "INVALID_STATE_TRANSITION"
    DUPLICATE_RESOURCE = "DUPLICATE_RESOURCE"
    RATE_LIMITED = "RATE_LIMITED"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"
    INTERNAL_SERVER_ERROR = "INTERNAL_SERVER_ERROR"
