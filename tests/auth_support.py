from datetime import datetime, timedelta, timezone

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


TEST_ISSUER = "https://identity.example.test"
TEST_AUDIENCE = "agentforge-api"
_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
TEST_PUBLIC_KEY = _PRIVATE_KEY.public_key().public_bytes(
    encoding=serialization.Encoding.PEM,
    format=serialization.PublicFormat.SubjectPublicKeyInfo,
).decode("ascii")


def create_test_token(
    role: str = "customer",
    customer_id: int | None = 101,
    expires_at: datetime | None = None,
) -> str:
    payload = {
        "iss": TEST_ISSUER,
        "aud": TEST_AUDIENCE,
        "sub": "test-principal",
        "role": role,
        "exp": expires_at or datetime.now(timezone.utc) + timedelta(minutes=5),
    }
    if customer_id is not None:
        payload["customer_id"] = customer_id
    return jwt.encode(payload, _PRIVATE_KEY, algorithm="RS256")
