from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from db import create_table, insert_db, get_webhook, gest_webhook_status
from walidator import WebhookEvent
import uuid

app = FastAPI()
create_table()


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(
    request: Request, exc: RequestValidationError
):
    missing_fields: list[str] = []
    for err in exc.errors():
        if err.get("type") != "missing":
            continue
        loc = err.get("loc", ())
        if len(loc) >= 2 and loc[0] == "body":
            missing_fields.append(str(loc[1]))

    if missing_fields:
        return JSONResponse(
            status_code=400,
            content={
                "error": "One of the mandatory items is missing.",
                "missing": missing_fields,
            },
        )

    return JSONResponse(status_code=422, content={"detail": exc.errors()})


@app.post("/webhook", status_code=201)
async def webhook(event: WebhookEvent):
    webhook_id = str(uuid.uuid4())
    inserted = insert_db(event.model_dump(), uuid=webhook_id)
    if not inserted:
        return JSONResponse(
            status_code=409,
            content={"status": "EXISTS", "message": "Webhook already exists"},
        )
    return {"status": "created", "id": webhook_id}

@app.get("/webhook/{id_webhook}", status_code=200)
async def check_webhook_status(id_webhook: str):
    webhook = get_webhook(id_webhook)
    if webhook is None:
        return JSONResponse(
            status_code=404,
            content={"status": "NOT_FOUND", "message": "Webhook not found"},
        )
    return webhook


@app.get("/status", status_code=200)
async def status():
    return gest_webhook_status()