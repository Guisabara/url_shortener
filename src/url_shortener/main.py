import secrets
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, HttpUrl

DBPATH = Path("shortener.db")
ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"

def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DBPATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db() -> None:
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS urls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                target_url TEXT NOT NULL,
                clicks INTEGER NOT NULL DEFAULT 0
            )
            """
                     
        )
        conn.commit()

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="URL Shortener", version= 0.1.0, lifespan=lifespan)


def generate_code(lenght: int = 6) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(lenght))

class ShortenRequest(BaseModel):
    url: HttpUrl

class ShortenResponse(BaseModel):
    code: str
    short_url: str
    target_url: str


@app.post("/shorten", response_model=ShortenResponse, status_code=201)
def create_short_url(payload: ShortenRequest,  request: Request) -> ShortenResponse:
    target_url = str(payload.url)

    with get_connection() as conn:
        for _ in range(10):
            code = generate_code()
            try:
                conn.execute(
                    "INSERT INTO urls (code, target_url) VALUES (?, ?)",
                    (code, target_url),
                )
                conn.commit()
                break
            except sqlite3.IntegrityError:
                continue
        else:
            raise HTTPException(
                status_code=500,
                detail="Infelizmente não foi possível gerar um código único.",
            )    

    base_url = str(request.base_url).rstrip("/")
    return ShortenResponse(
        code=code,
        short_url=f"{base_url}/{code}",
        target_url=target_url
    )

@app.get("/{code}")
def redirect_to_url(code: str) -> RedirectResponse:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT target_url FROM urls WHERE code = ?",
            (code,),
        ).fetchone()

        if row is None:
            raise HTTPException(status_code=404, detail="URL curta não encontrada")

        conn.execute(
            "UPDATE urls SET clicks = clicks + 1 WHERE code = ?",
            (code,),
        )
        conn.commit()

    return RedirectResponse(url=row["target_url"], status_code=307)    


