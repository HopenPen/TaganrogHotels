from typing import Annotated
from fastapi import APIRouter, Depends, Query
from app.auth.schemas import Actor
from app.auth.services import staff_actor
from app.core.db import run
from app.reports.schemas import OccupancyReport, ReportPeriod
from app.reports.services import report

router = APIRouter(tags=["Отчёты"])


@router.get("/staff/occupancy", response_model=OccupancyReport)
def occupancy(
    data: Annotated[ReportPeriod, Query()], actor: Actor = Depends(staff_actor)
):
    return run(lambda c: report(c, actor, data))
