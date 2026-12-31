"""Local contracts for structured Gemini responses."""
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, StrictBool, StrictInt


class Output(BaseModel):
    model_config = ConfigDict(strict=True)


class CompletenessOutput(Output):
    is_complete: StrictBool
    provided_information: list[str]
    missing_information: list[str]
    uncertain_information: list[str]
    conflicting_information: list[str]
    reason: str
    suggested_question: str | None


class VisualOutput(Output):
    image_suitability: Literal["suitable", "unsuitable", "uncertain"]
    component_match: Literal["match", "wrong_component", "not_visible", "uncertain"]
    photo_issues: list[str]
    visible_observations: list[Any]
    visible_text: list[Any]
    uncertainties: list[str]
    retake_instructions: str


class VoiceOutput(Output):
    measurements: list[dict[str, Any]]
    equipment_ids: list[str]
    safety_instructions: list[str]
    other_observations: list[str]
    uncertainty_notes: list[str]


class DocumentField(Output):
    field: str
    value: Any
    unit: str | None
    source_page: StrictInt | None
    source_text: str
    confidence: Literal["high", "medium", "low"]
    uncertain: StrictBool


class DocumentOutput(Output):
    document_summary: str
    document_type: str
    extracted_fields: list[DocumentField]
    missing_fields: list[str]
    uncertainties: list[str]
    warnings: list[str]


class OCRPage(Output):
    page_number: StrictInt
    extracted_text: str
    uncertain_text: list[str]
    readability: Literal["good", "partial", "poor"]


class OCROutput(Output):
    pages: list[OCRPage]
