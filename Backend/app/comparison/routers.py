from fastapi import APIRouter
from app.comparison.schemas import ComparisonInput
from app.comparison.services import compare
from app.core.db import run

router = APIRouter(tags=["Сравнение"])


@router.post("/comparison")
def comparison(data: ComparisonInput):
    return run(lambda conn: compare(conn, data))
