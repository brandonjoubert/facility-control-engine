from typing import Callable, Optional
from sqlalchemy.orm import Session

from app import models, schemas
from app.llm import get_llm_client
from app.schemas import FacilityControlModel


def normalize_slug(name: str) -> str:
    return name.lower().strip().replace(" ", "-").replace("/", "-")[:100]


def get_or_create_facility_type(db: Session, name: str) -> models.FacilityType:
    slug = normalize_slug(name)
    ft = db.query(models.FacilityType).filter(models.FacilityType.slug == slug).first()
    if ft:
        return ft
    ft = models.FacilityType(name=name, slug=slug)
    db.add(ft)
    db.commit()
    db.refresh(ft)
    return ft


def _control_to_dict(ctrl: models.SpecificControl) -> dict:
    deps = [
        {
            "depends_on_control": dep.depends_on.name if dep.depends_on else "",
            "dependency_type": dep.dependency_type,
            "description": dep.description,
        }
        for dep in ctrl.dependencies
    ]
    return {
        "name": ctrl.name,
        "description": ctrl.description,
        "category": ctrl.category.value,
        "rationale": ctrl.rationale,
        "evidence_basis": ctrl.evidence_basis or {},
        "support_for_value_proposition": ctrl.support_for_value_proposition,
        "applies_to_zones": ctrl.applies_to_zones or [],
        "applies_to_assets": ctrl.applies_to_assets or [],
        "dependencies": deps,
        "standard_name": ctrl.standard.name if ctrl.standard else None,
    }


def get_full_model_from_db(db: Session, facility_type: models.FacilityType) -> dict:
    """Reconstruct the rich hierarchy from relational data (domains → objectives → controls)."""
    domains = []
    for domain in sorted(facility_type.domains, key=lambda d: d.order):
        objectives = []
        for obj in domain.objectives:
            controls = [_control_to_dict(ctrl) for ctrl in sorted(obj.controls, key=lambda c: c.order)]
            objectives.append({
                "name": obj.name,
                "description": obj.description,
                "controls": controls,
            })
        domains.append({
            "name": domain.name,
            "description": domain.description,
            "objectives": objectives,
        })

    standards = [s.name for s in facility_type.standards]

    return {
        "facility_type": facility_type.name,
        "primary_value_proposition": facility_type.primary_value_proposition,
        "critical_zones": facility_type.critical_zones or [],
        "critical_assets": facility_type.critical_assets or [],
        "domains": domains,
        "applicable_standards": standards,
        "controls_by_standard": get_controls_by_standard(db, facility_type),
        "evidence_summary": "Retrieved from database (previously generated with evidence-based analysis).",
        "source": "database",
    }


def get_controls_by_standard(db: Session, facility_type: models.FacilityType) -> list:
    """Return controls grouped by standard for display."""
    result = []
    for std in facility_type.standards:
        controls = [_control_to_dict(ctrl) for ctrl in std.controls]
        if controls:
            result.append({
                "standard_name": std.name,
                "controls": controls,
            })
    return result


def persist_model(db: Session, facility_type: models.FacilityType, model: FacilityControlModel):
    """Persist the rich model into normalized tables (domains/objectives/controls hierarchy)."""
    for domain in facility_type.domains:
        db.delete(domain)
    db.commit()

    if model.primary_value_proposition:
        facility_type.primary_value_proposition = model.primary_value_proposition
    if model.critical_zones:
        facility_type.critical_zones = model.critical_zones
    if model.critical_assets:
        facility_type.critical_assets = model.critical_assets

    for std_name in model.applicable_standards:
        std = models.FacilityStandard(facility_type_id=facility_type.id, name=std_name)
        db.add(std)

    order = 0
    for domain_data in model.domains:
        domain = models.ControlDomain(
            facility_type_id=facility_type.id,
            name=domain_data.name,
            description=domain_data.description,
            order=order,
        )
        db.add(domain)
        db.flush()

        obj_order = 0
        for obj_data in domain_data.objectives:
            objective = models.ControlObjective(
                domain_id=domain.id,
                name=obj_data.name,
                description=obj_data.description,
            )
            db.add(objective)
            db.flush()

            ctrl_order = 0
            ctrl_map = {}
            for ctrl_data in obj_data.controls:
                ctrl = models.SpecificControl(
                    objective_id=objective.id,
                    name=ctrl_data.name,
                    description=ctrl_data.description,
                    category=ctrl_data.category.value,
                    rationale=ctrl_data.rationale,
                    evidence_basis=ctrl_data.evidence_basis.model_dump() if hasattr(ctrl_data.evidence_basis, 'model_dump') else ctrl_data.evidence_basis,
                    support_for_value_proposition=getattr(ctrl_data, 'support_for_value_proposition', None),
                    applies_to_zones=getattr(ctrl_data, 'applies_to_zones', None) or [],
                    applies_to_assets=getattr(ctrl_data, 'applies_to_assets', None) or [],
                    order=ctrl_order,
                )
                db.add(ctrl)
                db.flush()
                ctrl_map[ctrl_data.name] = ctrl
                ctrl_order += 1

            for ctrl_data in obj_data.controls:
                ctrl = ctrl_map[ctrl_data.name]
                for dep in ctrl_data.dependencies:
                    if isinstance(dep, dict):
                        dep_name = dep.get("depends_on_control")
                        dep_type = dep.get("dependency_type", "depends_on")
                        dep_desc = dep.get("description")
                    else:
                        dep_name = dep.depends_on_control
                        dep_type = dep.dependency_type
                        dep_desc = dep.description
                    if dep_name in ctrl_map:
                        db.add(models.ControlDependency(
                            control_id=ctrl.id,
                            depends_on_id=ctrl_map[dep_name].id,
                            dependency_type=dep_type,
                            description=dep_desc,
                        ))

            obj_order += 1
        order += 1

    db.commit()


def _persist_standard_controls(db: Session, facility_type: models.FacilityType, standard: models.FacilityStandard, controls_data: list):
    """Save controls extracted from a standard, linked to the standard record."""
    for c in controls_data:
        eb = c.get("evidence_basis", {}) or {}
        ctrl = models.SpecificControl(
            facility_standard_id=standard.id,
            name=c.get("name", ""),
            description=c.get("description"),
            category=c.get("category", "preventive"),
            rationale=c.get("rationale"),
            evidence_basis=eb,
            support_for_value_proposition=c.get("support_for_value_proposition"),
            applies_to_zones=c.get("applies_to_zones", []) or [],
            applies_to_assets=c.get("applies_to_assets", []) or [],
        )
        db.add(ctrl)
    db.commit()


def get_or_generate_control_model(db: Session, facility_name: str, progress_callback: Optional[Callable[[str, int], None]] = None) -> dict:
    slug = normalize_slug(facility_name)
    facility = db.query(models.FacilityType).filter(models.FacilityType.slug == slug).first()

    # If already fully populated with domain hierarchy, return that
    if facility and facility.domains:
        return get_full_model_from_db(db, facility)

    # If controls exist (from standards), return what we have
    if facility:
        existing = get_controls_by_standard(db, facility)
        if existing:
            result = get_full_model_from_db(db, facility)
            result["source"] = "database"
            return result

    if not facility:
        facility = get_or_create_facility_type(db, facility_name)

    llm = get_llm_client()

    # Step 1: Identify metadata (VP, zones, assets)
    if progress_callback:
        progress_callback("Identifying facility value proposition and critical assets...", 5)
    metadata = llm.identify_facility_metadata(facility_name, progress_callback=progress_callback)
    facility.primary_value_proposition = metadata["vp"]
    facility.critical_zones = metadata["zones"]
    facility.critical_assets = metadata["assets"]
    db.commit()

    # Step 2: Identify applicable standards
    if progress_callback:
        progress_callback("Identifying applicable standards and guidelines...", 15)
    standards_list = llm.identify_standards(facility_name, metadata["vp"], progress_callback=progress_callback)

    # Save standards and get their DB IDs
    standard_models = []
    for std_name in standards_list:
        std = models.FacilityStandard(facility_type_id=facility.id, name=std_name)
        db.add(std)
        standard_models.append(std)
    db.commit()

    # Step 3: Extract controls per standard
    total = len(standard_models)
    for idx, std in enumerate(standard_models):
        pct = 20 + int(75 * idx / total) if total > 0 else 20
        if progress_callback:
            progress_callback(f"Extracting controls from standard {idx+1}/{total}: {std.name[:50]}...", pct)
        controls_data = llm.extract_controls(
            facility_name, metadata["vp"], metadata["zones"], metadata["assets"],
            std.name, progress_callback=progress_callback,
        )
        _persist_standard_controls(db, facility, std, controls_data)

    if progress_callback:
        progress_callback("Generation complete!", 100)

    # Return full model
    db.refresh(facility)
    result = get_full_model_from_db(db, facility)
    result["source"] = "ai_generated"
    return result
