import pytest

from core.api.auth.tokens import InvalidTokenError, sign_token, verify_token

SECRET = "s3cret"


def test_round_trip() -> None:
    token = sign_token(user="eli", role="editor", ttl_seconds=60, secret=SECRET)
    claims = verify_token(token, SECRET)
    assert (claims.sub, claims.role) == ("eli", "editor")


@pytest.mark.parametrize(
    "token",
    [
        "",
        "no-dot",
        sign_token(user="eli", role="editor", ttl_seconds=60, secret="other"),
        sign_token(user="eli", role="editor", ttl_seconds=-1, secret=SECRET),
        "e30.x",
    ],
    ids=["empty", "malformed", "wrong-secret", "expired", "bad-claims"],
)
def test_rejects(token: str) -> None:
    with pytest.raises(InvalidTokenError):
        verify_token(token, SECRET)


def test_tampered_role_is_rejected() -> None:
    body, sig = sign_token(
        user="val", role="viewer", ttl_seconds=60, secret=SECRET
    ).split(".")
    forged = sign_token(user="val", role="admin", ttl_seconds=60, secret=SECRET).split(
        "."
    )[0]
    with pytest.raises(InvalidTokenError):
        verify_token(f"{forged}.{sig}", SECRET)
    assert verify_token(f"{body}.{sig}", SECRET).role == "viewer"
