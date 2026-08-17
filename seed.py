"""Run this to seed some example facility types (will generate on first query anyway)."""
import os
from sqlalchemy.orm import Session
from app.database import SessionLocal, engine
from app import models

models.Base.metadata.create_all(bind=engine)

db: Session = SessionLocal()

examples = [
    "Warehouse",
    "Office Building",
    "Data Centre",
    "Hospital",
    "Manufacturing Plant",
    "Retail Centre",
]

for name in examples:
    slug = name.lower().replace(" ", "-")
    existing = db.query(models.FacilityType).filter_by(slug=slug).first()
    if not existing:
        ft = models.FacilityType(name=name, slug=slug)
        db.add(ft)
        print(f"Seeded: {name}")

db.commit()
db.close()
print("Seeding complete.")
