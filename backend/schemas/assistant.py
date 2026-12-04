from pydantic import BaseModel, Field, field_validator


class AssistantQuestionRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    subject_id: int | None = None
    top_k: int = Field(default=3, ge=1, le=8)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question cannot be empty")
        return cleaned


class SourceReference(BaseModel):
    document_name: str
    subject_name: str | None = None
    page_number: int
    similarity_score: float


class AssistantAnswerResponse(BaseModel):
    student_id: int
    question: str
    subject_id: int | None = None
    response_type: str = "rag"
    answer: str
    grounded: bool
    sources: list[SourceReference]
    decision: dict | None = None
