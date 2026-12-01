from dataclasses import dataclass


@dataclass
class TokenUser:
    token: str
    user_id: str | None = None
    role: str | None = None
    company_id: str | None = None
    store_id: str | None = None
    is_employee: bool = False
    is_authenticated: bool = True
    is_active: bool = True
    is_staff: bool = False
    is_superuser: bool = False

    def __str__(self) -> str:
        return f"User {self.user_id}"


AnonymousUser = TokenUser(  # nosec: B106
    token="",
    user_id=None,
    role=None,
    company_id=None,
    store_id=None,
    is_employee=False,
    is_authenticated=False,
    is_active=False,
    is_staff=False,
    is_superuser=False,
)
