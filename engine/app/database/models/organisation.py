from sqlalchemy import Column, String, DateTime, func
from sqlalchemy.orm import relationship
from app.database.connection import Base
import uuid


class Organisation(Base):
    __tablename__ = "organisations"

    id         = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name       = Column(String, nullable=False)
    created_at = Column(DateTime, server_default=func.now())

    companies = relationship("Company", back_populates="organisation", lazy="select")
