from pydantic import BaseModel


class StudyMaterialResponse(BaseModel):
    id: int
    student_id: int
    subject_id: int
    subject_name: str | None = None
    subject_code: str | None = None
    document_name: str
    file_path: str
    file_size: int
    page_count: int
    chunk_count: int
    status: str
    error_message: str | None = None
    uploaded_at: str

    class Config:
        from_attributes = True
