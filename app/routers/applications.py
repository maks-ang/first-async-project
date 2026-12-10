from typing import Literal, Annotated
from fastapi import Depends, APIRouter, HTTPException, Path, Query
from sqlalchemy import select
import json, redis, logging, uuid
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import redis_client, application_key
from app.dependencies import get_current_user
from app.database import get_db
from app.model import Application, User, Outbox
from app.schemas import CreateSchema, ReadSchema, StatusUpdateSchema

router = APIRouter(prefix="/applications", tags=["applications"])

logger = logging.getLogger(__name__)


@router.post("", status_code=201, response_model=ReadSchema)
async def post_application(data: CreateSchema, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    application = Application(customer_name=data.customer_name, phone=data.phone, email=data.email,
                              order_details=data.order_details, user_id=current_user.id)
    db.add(application)
    await db.flush()
    db.add(Outbox(payload=json.dumps({"application_id": application.id, "text": f"Заявка {application.id} создана"}),
                  message_id=str(uuid.uuid4())))
    await db.commit()
    await db.refresh(application)
    return application


@router.get("/{application_id}", response_model=ReadSchema)
async def get_application(application_id: int = Path(gt=0), db: AsyncSession = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    try:
        cached = await redis_client.get(application_key(application_id))
    except redis.RedisError:
        logger.warning("Redis недоступен при чтении")
        cached = None
    if cached is not None:
        data = json.loads(cached)
    else:
        application = await db.get(Application, application_id)
        if application is None:
            raise HTTPException(status_code=404, detail="не найдено")
        data = {"id": application.id, "customer_name": application.customer_name, "phone": application.phone,
                "order_details": application.order_details, "status": application.status,
                "user_id": application.user_id}
        try:
            await redis_client.set(application_key(application_id), json.dumps(data), ex=60)
        except redis.RedisError:
            logger.warning("Redis недоступен при записи")
    if data["user_id"] != current_user.id:
        raise HTTPException(status_code=403, detail="нет доступа")
    return data


@router.get("", response_model=list[ReadSchema])
async def get_applications(status: Literal["new", "processing", "done"] | None = None,
                           order: Literal["asc", "desc"] = "asc",
                           limit: Annotated[int, Query(ge=1, le=100)] = 20,
                           db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)):
    statement = select(Application)
    statement = statement.where(Application.user_id == current_user.id)
    if status is not None:
        statement = statement.where(Application.status == status)
    if order == "asc":
        statement = statement.order_by(Application.id.asc())
    else:
        statement = statement.order_by(Application.id.desc())
    statement = statement.limit(limit)
    applications = (await db.scalars(statement)).all()
    return applications


@router.patch("/{application_id}/status", response_model=ReadSchema)
async def patch_application(data: StatusUpdateSchema, application_id: int = Path(gt=0), db: AsyncSession = Depends(get_db),
                      current_user: User = Depends(get_current_user)):
    application = await db.get(Application, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Заявка не найдена")
    if application.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="У вас нет доступа к этой заявке")
    if application.status == data.status:
        return application
    allowed_status = {"new": {"processing"}, "processing": {"done"}, "done": set()}
    if data.status not in allowed_status[application.status]:
        raise HTTPException(status_code=409, detail="Недопустимая смена статуса")
    application.status = data.status
    await db.commit()
    await db.refresh(application)
    try:
        await redis_client.delete(application_key(application_id))
    except redis.RedisError:
        logger.warning("Redis недоступен")
    return application
