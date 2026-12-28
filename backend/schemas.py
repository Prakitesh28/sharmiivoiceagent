from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ExtractedRepairDetails(BaseModel):
    """Structured repair details extracted from English, Hindi, or Hinglish responses."""

    appliance_problem: str | None = Field(
        default=None,
        description="Specific appliance issue reported by the customer, or null if not yet provided.",
    )
    address_landmark: str | None = Field(
        default=None,
        description="Nearby street landmark or building cue for technician navigation, or null if not provided.",
    )
    preferred_time_slot: str | None = Field(
        default=None,
        description="Normalized 24-hour time like '16:00' or '18:00', or descriptive phrase if ambiguous like 'after lunch'.",
    )
    preferred_day: str | None = Field(
        default=None,
        description="Requested day such as 'tomorrow', 'day_after_tomorrow', or YYYY-MM-DD.",
    )
    needs_clarification: bool = Field(
        default=False,
        description="True when the requested time or intent is vague (e.g. 'after lunch, maybe').",
    )
    clarification_field: str | None = Field(
        default=None,
        description="Field requiring clarification, e.g. 'preferred_time_slot' or 'intent'.",
    )


class CustomerTurnAnalysis(BaseModel):
    """Structured NLU classification output for one customer turn."""

    detected_language: Literal["English", "Hindi", "Hinglish"] = "English"
    keypad_digit: str | None = None
    no_answer: bool = False
    intent: Literal[
        "confirm",
        "cancel",
        "reschedule",
        "provide_details",
        "ask_question",
        "request_human",
        "safety_hazard",
        "opt_out",
        "wrong_key",
        "no_answer",
        "ambiguous",
        "prompt_injection",
        "irrelevant",
    ]
    is_negated_or_contradiction: bool = False
    details: ExtractedRepairDetails = Field(default_factory=ExtractedRepairDetails)
    question_topic: str | None = None
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    one_line_reason: str = Field(
        default="Classified customer response.",
        description="Concise single-line explanation of why this intent was chosen.",
    )


class DecisionOutput(BaseModel):
    """Structured decision output produced by the Decision Agent."""

    action: Literal[
        "confirm_booking",
        "cancel_booking",
        "reschedule_booking",
        "offer_alternative_slots",
        "request_details",
        "clarify",
        "answer_faq",
        "escalate_to_human",
        "opt_out_customer",
        "record_wrong_key",
        "record_no_answer",
    ]
    target_slot_id: int | None = None
    escalate: bool = False
    one_line_reason: str
