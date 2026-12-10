from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import OperationalError

from app.routers.applications import router
from app.routers import auth

app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")

app.include_router(router)
app.include_router(auth.router)

templates = Jinja2Templates(directory="templates")


@app.exception_handler(OperationalError)
def handle_operational_error(request: Request, exception: OperationalError):
    return JSONResponse(status_code=503, content={"detail": "сервис временно недоступен"})


@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={})


@app.get("/cat")
async def get_cat():
    return RedirectResponse("https://cataas.com/cat")
