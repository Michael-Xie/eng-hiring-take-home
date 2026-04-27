from datetime import datetime, date
from typing import Optional, Literal, Union

from pydantic import BaseModel, Field, model_validator


class SeriesBase(BaseModel):
    name: str
    description: Optional[str] = None
    platform: str
    start_date: datetime
    frequency: Literal["daily", "weekly"]
    interval: int = Field(..., ge=1, le=30)
    days_of_week: Optional[list[str]] = None
    end_type: Literal["count", "until"]
    end_value: Union[int, str] = Field(..., ge=1)

    @model_validator(mode="after")
    def validate_weekly(self):
        if self.frequency == "weekly":
            valid = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
            if not self.days_of_week:
                raise ValueError("days_of_week is required for weekly frequency")
            for d in self.days_of_week:
                if d.lower() not in valid:
                    raise ValueError(f"Invalid day: {d}")
            self.days_of_week = [d.lower() for d in self.days_of_week]
        else:
            self.days_of_week = None
        return self

    @model_validator(mode="after")
    def normalize_end_value(self):
        if self.end_type == "until" and isinstance(self.end_value, str):
            # Parse ISO date string to ordinal
            dt = datetime.fromisoformat(self.end_value.replace("Z", "+00:00"))
            self.end_value = dt.date().toordinal()
        return self


class SeriesCreate(SeriesBase):
    pass


class SeriesUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None


class SeriesResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    platform: str
    start_date: datetime
    frequency: str
    interval: int
    days_of_week: Optional[str] = None
    end_type: str
    end_value: int
    owner_id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class SeriesWithPostsResponse(SeriesResponse):
    from app.schemas.post import PostResponse
    posts: list[PostResponse] = []
