from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..services import progress as P

router = APIRouter(prefix="/api/progress")


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    return P.dashboard(db)


@router.get("/timeseries")
def timeseries(db: Session = Depends(get_db)):
    return P.timeseries(db)


@router.get("/notebook")
def notebook(db: Session = Depends(get_db)):
    return P.mistake_notebook(db)


@router.get("/vocabulary")
def vocabulary(db: Session = Depends(get_db)):
    return {"words": P.vocabulary_list(db)}
