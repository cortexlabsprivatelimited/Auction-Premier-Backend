from app.schemas.common import CamelModel


class SignUpRequest(CamelModel):
    name: str
    email: str
    password: str


class SignInRequest(CamelModel):
    email: str
    password: str


class UserOut(CamelModel):
    id: str
    name: str
    email: str


class AuthResponse(CamelModel):
    user: UserOut
    token: str
