"""The SDK contract a plugin passes before core uses it (ADR 0001 §4): its manifest
matches its code, its models route env settings safely, and it writes exactly the
connect flow its ``auth`` needs (ADR 0003, ADR 0013 §2)."""

import inspect
from importlib.metadata import EntryPoint
from typing import get_args

from pydantic import SecretStr

from inceptiq_sdk.errors import PluginContractError
from inceptiq_sdk.manifest import Auth, Manifest
from inceptiq_sdk.plugin import VERBS, Connection, Plugin


def _capability_methods(manifest: Manifest) -> dict[str, tuple[str, bool]]:
    """Map each capability to its ``Connection`` method and whether it is declared."""
    caps = manifest.capabilities
    writes = any(cap.startswith("writeback.") for cap in caps)
    return {verb: (verb, verb in caps) for verb in VERBS} | {
        "webhooks": ("subscribe", "webhooks" in caps),
        "writeback.*": ("writeback", writes),
    }


def _verb_errors(plugin: Plugin, connection_class: type[Connection]) -> list[str]:
    errors: list[str] = []
    name = connection_class.__name__
    for capability, (method, declared) in _capability_methods(plugin.manifest).items():
        own = getattr(connection_class, method)
        overridden = own is not getattr(Connection, method)
        if declared and not overridden:
            errors.append(f"{capability} is declared but {name}.{method} isn't written")
        elif overridden and not declared:
            errors.append(f"{name}.{method} is written but {capability} isn't declared")
        elif overridden and not (own.__doc__ or "").strip():
            errors.append(
                f"{name}.{method} needs a docstring: it is the tool description"
            )
    if inspect.isabstract(connection_class):
        errors.append(f"{name} is abstract: write health()")
    return errors


_SECRET_TYPES: tuple[object, ...] = (SecretStr, SecretStr | None)


def _holds_secret(annotation: object) -> bool:
    return annotation is SecretStr or SecretStr in get_args(annotation)


def _secret_errors(plugin: Plugin) -> list[str]:
    """``connection_secrets`` are optional ``credentials_model`` fields, as
    ``connection_fields`` are optional config fields."""
    fields = plugin.credentials_model.model_fields
    errors: list[str] = []
    if unknown := sorted(plugin.connection_secrets - fields.keys()):
        errors.append(f"connection_secrets {unknown} aren't credentials_model fields")
    if required := sorted(
        name
        for name in plugin.connection_secrets & fields.keys()
        if fields[name].is_required()
    ):
        errors.append(f"connection_secrets {required} must be optional")
    return errors


def _model_errors(plugin: Plugin) -> list[str]:
    """Env routing goes by field name, and only credentials are kept secret."""
    errors: list[str] = []
    config_fields = plugin.config_model.model_fields
    credential_fields = plugin.credentials_model.model_fields
    if shared := sorted(config_fields.keys() & credential_fields.keys()):
        errors.append(f"config and credentials share fields {shared}")
    if plain := sorted(
        name
        for name, field in credential_fields.items()
        if field.annotation not in _SECRET_TYPES
    ):
        errors.append(f"credentials {plain} must be SecretStr or SecretStr | None")
    if secret := sorted(
        name for name, field in config_fields.items() if _holds_secret(field.annotation)
    ):
        errors.append(f"config {secret} holds a SecretStr: move it to credentials")
    if not plugin.modes:
        errors.append("modes is empty: list the modes open() can open")
    if unknown := sorted(plugin.connection_fields - config_fields.keys()):
        errors.append(f"connection_fields {unknown} aren't config_model fields")
    if required := sorted(
        name
        for name in plugin.connection_fields & config_fields.keys()
        if config_fields[name].is_required()
    ):
        errors.append(f"connection_fields {required} must be optional")
    return errors + _secret_errors(plugin)


_CONNECT_FLOW = ("begin_connect", "finish_connect", "refresh_tokens")
_CREDENTIALS = "verify_credentials"


def _written(cls: type[Plugin], name: str) -> bool:
    return getattr(cls, name) is not getattr(Plugin, name)


def _connect_errors(plugin: Plugin) -> list[str]:
    """An OAuth flow has three parts, since its tokens expire: a plugin writes all of
    them or none. ``auth`` decides which flow: ``oauth2`` writes the three,
    ``db_credentials`` writes ``verify_credentials`` alone, a ``fallback_auth`` beside
    ``oauth2`` writes the three and ``verify_credentials`` (ADR 0019 §1), and no other
    auth writes ``verify_credentials``."""
    cls = type(plugin)
    name, auth = cls.__name__, plugin.manifest.auth
    fallback = plugin.manifest.fallback_auth
    written = [n for n in _CONNECT_FLOW if _written(cls, n)]
    errors: list[str] = []
    if written and len(written) < len(_CONNECT_FLOW):
        missing = sorted(set(_CONNECT_FLOW) - set(written))
        errors.append(f"{name} writes {written} of the connect flow but not {missing}")
    verifies = _written(cls, _CREDENTIALS)
    if auth is Auth.DB_CREDENTIALS:
        if not verifies:
            errors.append(f"auth is db_credentials: write {name}.verify_credentials")
        if written:
            errors.append(f"auth is db_credentials, but {name} writes {written}")
    elif fallback is not None:
        if not verifies:
            errors.append(
                f"fallback_auth is {fallback}: write {name}.verify_credentials"
            )
    elif verifies:
        errors.append(f"{name}.verify_credentials is written but auth is {auth}")
    if auth is Auth.OAUTH2 and not written:
        errors.append(f"auth is oauth2: write {name}'s connect flow")
    return errors


def _identity_errors(manifest: Manifest, entry_point: EntryPoint) -> list[str]:
    errors: list[str] = []
    if manifest.id != entry_point.name:
        errors.append(f"manifest id {manifest.id!r} isn't the entry-point name")
    if entry_point.dist is None:
        errors.append("the entry point has no installed distribution")
    elif entry_point.dist.version != manifest.version:
        errors.append(
            f"manifest version {manifest.version} isn't the installed "
            f"version {entry_point.dist.version}"
        )
    return errors


def validate_plugin(plugin: Plugin, *, entry_point: EntryPoint) -> None:
    """Check a plugin against the SDK contract before core uses it.

    Raises:
        PluginContractError: Every problem found, in one message.
    """
    connection_class: type[Connection] | None = getattr(
        type(plugin), "connection_class", None
    )
    errors = (
        _identity_errors(plugin.manifest, entry_point)
        + _model_errors(plugin)
        + _connect_errors(plugin)
    )
    if connection_class is None:
        errors.append("connection_class isn't set")
    else:
        errors += _verb_errors(plugin, connection_class)
    if errors:
        raise PluginContractError("; ".join(errors))
