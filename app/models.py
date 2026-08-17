from sqlalchemy import (
    Column, Integer, String, Text, DateTime, ForeignKey, 
    JSON, Enum, Index
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from datetime import datetime
import enum

from app.database import Base


class ControlCategory(str, enum.Enum):
    preventive = "preventive"
    detective = "detective"
    corrective = "corrective"
    compensating = "compensating"
    recovery = "recovery"


class FacilityType(Base):
    __tablename__ = "facility_types"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    slug = Column(String(255), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    primary_value_proposition = Column(Text, nullable=True)
    critical_zones = Column(JSON, nullable=True)
    critical_assets = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    domains = relationship("ControlDomain", back_populates="facility_type", cascade="all, delete-orphan")
    standards = relationship("FacilityStandard", back_populates="facility_type", cascade="all, delete-orphan")


class ControlDomain(Base):
    __tablename__ = "control_domains"

    id = Column(Integer, primary_key=True, index=True)
    facility_type_id = Column(Integer, ForeignKey("facility_types.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    order = Column(Integer, default=0)

    facility_type = relationship("FacilityType", back_populates="domains")
    objectives = relationship("ControlObjective", back_populates="domain", cascade="all, delete-orphan")


class ControlObjective(Base):
    __tablename__ = "control_objectives"

    id = Column(Integer, primary_key=True, index=True)
    domain_id = Column(Integer, ForeignKey("control_domains.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)

    domain = relationship("ControlDomain", back_populates="objectives")
    controls = relationship("SpecificControl", back_populates="objective", cascade="all, delete-orphan")


class SpecificControl(Base):
    __tablename__ = "specific_controls"

    id = Column(Integer, primary_key=True, index=True)
    objective_id = Column(Integer, ForeignKey("control_objectives.id"), nullable=True, index=True)
    facility_standard_id = Column(Integer, ForeignKey("facility_standards.id"), nullable=True, index=True)
    name = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    category = Column(Enum(ControlCategory), nullable=False)
    rationale = Column(Text, nullable=True)

    # Evidence basis stored flexibly for scale and rich data
    evidence_basis = Column(JSON, nullable=True)  # {sources, strength, falsification_notes, completeness_notes}

    # How the control supports the facility's primary value proposition
    support_for_value_proposition = Column(Text, nullable=True)

    # Zones and assets where this control is required (unique to facility type)
    applies_to_zones = Column(JSON, nullable=True)
    applies_to_assets = Column(JSON, nullable=True)

    order = Column(Integer, default=0)

    objective = relationship("ControlObjective", back_populates="controls")
    standard = relationship("FacilityStandard", back_populates="controls")
    dependencies = relationship(
        "ControlDependency",
        foreign_keys="ControlDependency.control_id",
        back_populates="control",
        cascade="all, delete-orphan"
    )
    depended_by = relationship(
        "ControlDependency",
        foreign_keys="ControlDependency.depends_on_id",
        back_populates="depends_on",
        cascade="all, delete-orphan"
    )


class ControlDependency(Base):
    __tablename__ = "control_dependencies"

    id = Column(Integer, primary_key=True)
    control_id = Column(Integer, ForeignKey("specific_controls.id"), nullable=False, index=True)
    depends_on_id = Column(Integer, ForeignKey("specific_controls.id"), nullable=False, index=True)
    dependency_type = Column(String(100), default="depends_on")  # depends_on, mitigates_if_fails, layers_with, etc.
    description = Column(Text, nullable=True)

    control = relationship("SpecificControl", foreign_keys=[control_id], back_populates="dependencies")
    depends_on = relationship("SpecificControl", foreign_keys=[depends_on_id], back_populates="depended_by")


class FacilityStandard(Base):
    __tablename__ = "facility_standards"

    id = Column(Integer, primary_key=True)
    facility_type_id = Column(Integer, ForeignKey("facility_types.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    version = Column(String(100), nullable=True)
    source = Column(Text, nullable=True)  # URL or reference
    evidence_note = Column(Text, nullable=True)

    facility_type = relationship("FacilityType", back_populates="standards")
    controls = relationship("SpecificControl", back_populates="standard", cascade="all, delete-orphan")


# Indexes for large volume performance
Index("ix_specific_controls_category", SpecificControl.category)
