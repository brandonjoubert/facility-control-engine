from pydantic import BaseModel, Field
from typing import List, Optional, Literal
from datetime import datetime
from enum import Enum


class ControlCategory(str, Enum):
    preventive = "preventive"
    detective = "detective"
    corrective = "corrective"
    compensating = "compensating"
    recovery = "recovery"


class EvidenceBasis(BaseModel):
    sources: List[str] = Field(default_factory=list, description="Standards, guidelines, or data sources")
    strength: Literal["strong", "moderate", "limited", "analogy-based"] = "moderate"
    falsification_notes: Optional[str] = Field(None, description="Attempts to disprove or limitations")
    completeness_notes: Optional[str] = None
    last_validated: Optional[str] = None


class Dependency(BaseModel):
    depends_on_control: str
    dependency_type: str = "depends_on"
    description: Optional[str] = None


class SpecificControlSchema(BaseModel):
    name: str
    description: Optional[str] = None
    category: ControlCategory
    rationale: Optional[str] = None
    evidence_basis: EvidenceBasis
    support_for_value_proposition: Optional[str] = Field(
        None,
        description="How this control supports or protects the facility's primary value proposition (i.e., the domain/control is a dependency of the value prop)."
    )
    applies_to_zones: List[str] = Field(default_factory=list, description="Operational zones where this control is required")
    applies_to_assets: List[str] = Field(default_factory=list, description="Specific assets where this control is required")
    order: int = 0
    dependencies: List[Dependency] = Field(default_factory=list)
    standard_name: Optional[str] = Field(None, description="Source standard this control was extracted from")


class ControlObjectiveSchema(BaseModel):
    name: str
    description: Optional[str] = None
    controls: List[SpecificControlSchema] = Field(default_factory=list)


class ControlDomainSchema(BaseModel):
    name: str
    description: Optional[str] = None
    objectives: List[ControlObjectiveSchema] = Field(default_factory=list)


class FacilityControlModel(BaseModel):
    """Complete structured output matching the engine hierarchy"""
    facility_type: str
    primary_value_proposition: Optional[str] = Field(
        None,
        description="The core mission or primary value the facility delivers that the control framework is intended to protect and assure."
    )
    critical_zones: List[str] = Field(default_factory=list, description="Operational zones critical to the facility's value proposition")
    critical_assets: List[str] = Field(default_factory=list, description="Key assets critical to the facility's value proposition")
    domains: List[ControlDomainSchema] = Field(default_factory=list)
    applicable_standards: List[str] = Field(default_factory=list)
    evidence_summary: Optional[str] = Field(None, description="Overall assessment of exhaustiveness and falsification attempts")
    generated_at: Optional[str] = None


class FacilityTypeCreate(BaseModel):
    name: str
    description: Optional[str] = None


class FacilityTypeResponse(BaseModel):
    id: int
    name: str
    slug: str
    description: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ControlModelResponse(BaseModel):
    facility_type: str
    primary_value_proposition: Optional[str] = None
    critical_zones: List[str] = []
    critical_assets: List[str] = []
    domains: List[ControlDomainSchema]
    applicable_standards: List[str]
    evidence_summary: Optional[str]
    source: Literal["database", "ai_generated"] = "database"
