from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi import Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
import jwt
from app.routers.auth import TOKEN_KEY
from app.model import User

bearer = HTTPBearer()


async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer),
                           db: AsyncSession = Depends(get_db)) -> User:
    try:
        data = jwt.decode(credentials.credentials, TOKEN_KEY, algorithms=['HS256'])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail='токен недействителен', headers={'WWW-Authenticate': 'Bearer'})
    user = await db.get(User, int(data['sub']))
    if user is None:
        raise HTTPException(status_code=401, detail='токен недействителен', headers={'WWW-Authenticate': 'Bearer'})
    return user
