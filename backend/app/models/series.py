from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class Series(Base):
    __tablename__ = "series"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    description = Column(String(500), nullable=True)
    platform = Column(String(64), nullable=False)
    start_date = Column(DateTime(timezone=True), nullable=False)
    frequency = Column(String(16), nullable=False)  # daily or weekly
    interval = Column(Integer, nullable=False, default=1)
    days_of_week = Column(String(64), nullable=True)  # e.g. "monday,wednesday,friday"
    end_type = Column(String(16), nullable=False)  # count or until
    end_value = Column(Integer, nullable=False)  # count value or days-since-epoch
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    owner = relationship("User", back_populates="series")
    posts = relationship("Post", back_populates="series")
