from passlib.context import CryptContext


pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def is_password_hashed(password: str | None) -> bool:
    if not password:
        return False

    try:
        return bool(pwd_context.identify(password))
    except Exception:
        return False


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if plain_password == hashed_password:
        return True

    try:
        if is_password_hashed(hashed_password):
            return pwd_context.verify(plain_password, hashed_password)
        return False
    except Exception:
        return False
