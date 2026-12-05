"""Web app: JSON API plus the single-page UI in static/.

Run:  uvicorn medbuddy_interactions.api:app --reload      then open http://localhost:8000
"""
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .interactions import check_interactions
from .matching import search
from .models import Product

STATIC = Path(__file__).parent / "static"
app = FastAPI(title="MedInt", docs_url="/api/docs")
DB = Annotated[Session, Depends(get_db)]


class CheckRequest(BaseModel):
    product_ids: list[int] = Field(min_length=1, max_length=30)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/search")
def search_products(db: DB, q: Annotated[str, Query(min_length=1, max_length=100)]):
    return search(db, q, limit=8)


@app.post("/api/check")
def check(db: DB, body: CheckRequest):
    ids = list(dict.fromkeys(body.product_ids))  # same medicine twice is one medicine
    found = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(ids)))}
    missing = [i for i in ids if i not in found]
    if missing:
        raise HTTPException(404, f"Unknown medicine id(s): {missing}")
    return check_interactions(db, [found[i] for i in ids])
