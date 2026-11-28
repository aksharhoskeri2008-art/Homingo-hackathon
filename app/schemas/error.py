from typing import Any, Optional
from pydantic import BaseModel, Field


class ErrorFieldDetail(BaseModel):
    field: str = Field(
        ...,
        description="Field path or parameter name associated with the error",
        examples=["phone"],
    )
    message: str = Field(
        ...,
        description="Human-readable validation message",
        examples=["Value is required"],
    )


class ErrorEnvelope(BaseModel):
    code: str = Field(
        ...,
        description="Machine-readable error code",
        examples=["BAD_REQUEST", "UNAUTHORIZED", "NOT_FOUND", "SLOT_FULL", "DUPLICATE_APPOINTMENT"],
    )
    message: str = Field(
        ...,
        description="Human-readable error explanation",
        examples=["The requested resource was not found."],
    )
    request_id: str = Field(
        ...,
        description="Correlation ID identifying this request across logs and traces",
        examples=["req-7f8b8941-729f-4318-8742-5f65f12e8790"],
    )
    details: Optional[Any] = Field(
        None,
        description="Optional structured details, field validation errors, or alternative choices",
        examples=[None],
    )


class ErrorResponse(BaseModel):
    detail: Any = Field(
        ...,
        description="Legacy detail field preserved for backward compatibility",
        examples=["The requested resource was not found."],
    )
    error: ErrorEnvelope = Field(
        ...,
        description="Unified structured error envelope",
    )


def make_error_responses(*status_codes: int) -> dict[int | str, dict[str, Any]]:
    """Build OpenAPI responses dictionary mapping each HTTP status code to ErrorResponse."""
    status_descriptions: dict[int, str] = {
        400: "Bad Request - Invalid parameter, payload structure, or business constraint.",
        401: "Unauthorized - Missing, invalid, or expired authentication token or key.",
        403: "Forbidden - Cross-citizen profile access or insufficient permissions.",
        404: "Not Found - Requested entity, document, application, or slot does not exist.",
        409: "Conflict - State conflict, duplicate booking, or concurrent edit.",
        413: "Content Too Large - Uploaded document exceeds 5 MB or audio exceeds 10 MB.",
        415: "Unsupported Media Type - Uploaded audio or document format is not supported.",
        422: "Unprocessable Content - Schema validation failed or required user inputs missing.",
        429: "Too Many Requests - Rate limit exceeded for this endpoint or citizen.",
        500: "Internal Server Error - Unexpected server error occurred.",
        503: "Service Unavailable - Upstream or dependency service unavailable.",
    }
    responses: dict[int | str, dict[str, Any]] = {}
    for code in status_codes:
        responses[code] = {
            "model": ErrorResponse,
            "description": status_descriptions.get(code, f"HTTP {code} error response."),
        }
    return responses
