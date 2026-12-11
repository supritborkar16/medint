"""Web app: JSON API plus the single-page UI in static/.

Run:  uvicorn medbuddy_interactions.api:app --reload      then open http://localhost:8000
"""
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .interactions import check_interactions
from .matching import search
from .models import Product

STATIC = Path(__file__).parent / "static"
MAX_MEDICINES = 30
# No public API docs: the API serves this page only. shortcut: no auth or rate limit yet; add one (e.g. Vercel
# Firewall rules) before wider sharing.
app = FastAPI(title="MedInt", docs_url=None, redoc_url=None, openapi_url=None)
DB = Annotated[Session, Depends(get_db)]

CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
       "base-uri 'none'; form-action 'none'")
HEADERS = {"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
           "X-Frame-Options": "DENY", "Permissions-Policy": "camera=(), microphone=(), geolocation=()"}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update(HEADERS)
    return response


class CheckRequest(BaseModel):
    product_ids: list[int] = Field(min_length=1, max_length=MAX_MEDICINES)


app.mount("/static", StaticFiles(directory=STATIC), name="static")  # site.css and site.js shared by both pages


@app.get("/")
def index():  # the method page: how a check works, and where to report a flaw
    return FileResponse(STATIC / "index.html")


@app.get("/check")
def checker():
    return FileResponse(STATIC / "check.html")


@app.get("/robots.txt", response_class=PlainTextResponse)
def robots():
    return "User-agent: *\nAllow: /$\nAllow: /check$\nAllow: /static/\nDisallow: /api/\n"


@app.get("/api/search")
def search_products(db: DB, q: Annotated[str, Query(min_length=1, max_length=100)]):
    return search(db, q, limit=8)


@app.post("/api/check")
def check(db: DB, body: CheckRequest):
    ids = list(dict.fromkeys(body.product_ids))  # same medicine twice is one medicine
    found = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(ids)))}
    missing = [i for i in ids if i not in found]
    if missing:  # the page drops just these (e.g. a saved medicine removed from the catalogue) and re-checks
        raise HTTPException(404, {"message": "Some medicines are no longer in the catalogue.", "missing": missing})
    return check_interactions(db, [found[i] for i in ids])
