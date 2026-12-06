"""HUID Inventory Management & BIS Syntax/Lifecycle Validation Engine."""

import re
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


HUID_REGEX = re.compile(r"^[A-Z0-9]{6}$")

HUID_STATUSES = (
    "NOT_PROVIDED",
    "FORMAT_VALID",
    "EXTERNAL_VERIFICATION_PENDING",
    "EXTERNALLY_VERIFIED",
    "VERIFICATION_UNAVAILABLE",
    "VERIFICATION_FAILED",
)

INVENTORY_LIFECYCLE = (
    "IN_STOCK",
    "AT_KARIGAR",
    "UNDER_REPAIR",
    "SOLD",
    "MELTED",
)

ALLOWED_TRANSITIONS: Dict[str, List[str]] = {
    "IN_STOCK": ["AT_KARIGAR", "UNDER_REPAIR", "SOLD", "MELTED"],
    "AT_KARIGAR": ["IN_STOCK", "UNDER_REPAIR", "MELTED"],
    "UNDER_REPAIR": ["IN_STOCK", "AT_KARIGAR", "SOLD", "MELTED"],
    "SOLD": ["UNDER_REPAIR"],  # e.g., post-sale repair / exchange intake
    "MELTED": [],
}


class HuidSyntaxCheckResult(BaseModel):
    huid_input: str
    normalized_huid: Optional[str]
    syntax_valid: bool
    status: Literal[
        "NOT_PROVIDED",
        "FORMAT_VALID",
        "EXTERNAL_VERIFICATION_PENDING",
        "EXTERNALLY_VERIFIED",
        "VERIFICATION_UNAVAILABLE",
        "VERIFICATION_FAILED",
    ]
    message: str
    official_verification_note: str = (
        "Syntactic 6-character alphanumeric validation does NOT prove BIS hallmark authenticity. "
        "Official verification requires checking the HUID directly via the BIS CARE mobile app "
        "or official BIS portal (https://www.bis.gov.in/bis-care-app/)."
    )


def validate_huid_syntax(huid: Optional[str]) -> HuidSyntaxCheckResult:
    if huid is None or not huid.strip():
        return HuidSyntaxCheckResult(
            huid_input="",
            normalized_huid=None,
            syntax_valid=False,
            status="NOT_PROVIDED",
            message="No HUID provided. Note: Sale of hallmarked gold jewellery without a 6-digit HUID is prohibited under BIS Hallmarking 2.0 rules.",
        )

    cleaned = huid.strip().upper()
    if HUID_REGEX.match(cleaned):
        return HuidSyntaxCheckResult(
            huid_input=huid,
            normalized_huid=cleaned,
            syntax_valid=True,
            status="FORMAT_VALID",
            message=(
                f"HUID '{cleaned}' matches the 6-character alphanumeric format. "
                "External BIS registry verification is pending / must be confirmed in BIS CARE."
            ),
        )

    return HuidSyntaxCheckResult(
        huid_input=huid,
        normalized_huid=None,
        syntax_valid=False,
        status="VERIFICATION_FAILED",
        message=(
            f"Invalid HUID format '{huid}'. A BIS HUID must be exactly 6 uppercase alphanumeric characters (A-Z, 0-9)."
        ),
    )


def validate_lifecycle_transition(current_status: str, next_status: str) -> None:
    if next_status not in INVENTORY_LIFECYCLE:
        raise ValueError(f"Unsupported inventory lifecycle status: {next_status}")
    if current_status == next_status:
        return
    allowed = ALLOWED_TRANSITIONS.get(current_status, [])
    if next_status not in allowed:
        raise ValueError(
            f"Invalid lifecycle transition from '{current_status}' to '{next_status}'. "
            f"Allowed next states: {allowed}"
        )
