from sqlalchemy.orm import Session
from sqlalchemy import String, cast, select
from app.catalog.models import Feature
from app.comparison.models import ComparisonRule, Landmark
from app.core.db import as_dict, model_one, rows


def current_rules(session: Session):
    return model_one(session, select(ComparisonRule).where(ComparisonRule.is_current))


def landmark(session: Session, landmark_id):
    if landmark_id is None:
        return None
    return as_dict(
        model_one(
            session, select(Landmark).where(cast(Landmark.id, String) == landmark_id)
        )
    )


def feature_definitions(session: Session):
    return rows(
        session,
        select(
            Feature.code, Feature.name, Feature.scope, Feature.value_type, Feature.unit
        ).order_by(Feature.id),
    )
