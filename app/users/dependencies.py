from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.users.authentication import authenticate_request
from app.users.models import TokenUser
from app.users.permissions import AllowAuthenticated, BasePermission

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> TokenUser:
    try:
        return await authenticate_request(request)
    except PermissionError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
            headers={"WWW-Authenticate": "JWT"},
        )


class RequirePermissions:
    def __init__(self, *permissions: type[BasePermission]):
        self._permissions = permissions

    async def __call__(self, user: TokenUser = Depends(get_current_user)) -> TokenUser:
        for perm in self._permissions:
            if not perm.has_permission(user):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Insufficient permissions",
                )
        return user


CurrentUser = Depends(get_current_user)
AuthenticatedUser = Depends(RequirePermissions(AllowAuthenticated))
