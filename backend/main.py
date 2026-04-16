from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from dotenv import load_dotenv

load_dotenv()  # loads .env when running locally; Railway injects env vars directly

from database import init_db
from routes import staples, pantry, recipes, list_gen, telegram


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="GroceryApp API",
    description="Weekly grocery planner with recipe parsing, SMS review, and Amazon cart generation.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Tighten to your Vercel domain in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(staples.router,  prefix="/staples",  tags=["Staples"])
app.include_router(pantry.router,   prefix="/pantry",   tags=["Pantry"])
app.include_router(recipes.router,  prefix="/recipes",  tags=["Recipes"])
app.include_router(list_gen.router, prefix="/list",     tags=["List"])
app.include_router(telegram.router, prefix="/telegram", tags=["Telegram"])


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "ok", "version": "1.0.0"}
