from pydantic import BaseModel


class DashboardSummary(BaseModel):
    display_name: str
    completed_lessons: int
    completed_missions: int
    vocabulary_size: int

