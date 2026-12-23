"""The database plugin (ADR 0013): one manifest, four engines; it connects by
credentials (``verify_credentials``), never by OAuth."""

from pydantic import SecretStr

from inceptiq_sdk import (
    ConfigError,
    ConnectRefused,
    ConnectResult,
    DatabaseError,
    Mode,
    Plugin,
    RecordedSource,
    UploadSource,
)
from iq_database.config import (
    FIELDS,
    DatabaseConfig,
    DatabaseCredentials,
    Engine,
    engine_of,
    password,
)
from iq_database.connection import DatabaseConnection
from iq_database.engines import KINDS, Checked, EngineBase
from iq_database.engines.sqlite import file_problem, fingerprint

PACKAGE = __name__.partition(".")[0]


async def _file(engine: Engine, upload: UploadSource | None) -> bytes | None:
    """A SQLite upload's bytes, checked; ``None`` for a server engine.

    Raises:
        ConfigError: No file came (``file``).
        ConnectRefused: ``bad_file``, with its code.
    """
    if engine is not Engine.SQLITE:
        return None
    if upload is None:
        raise ConfigError("file: required", fields=("file",))
    content = await upload()
    if problem := file_problem(content):
        raise ConnectRefused("bad_file", code=problem)
    return content


async def _checked(
    kind: EngineBase,
    config: DatabaseConfig,
    credentials: SecretStr | None,
    content: bytes | None,
) -> Checked:
    """Open, run the privilege check, close: a driver error as a fixed reason."""
    try:
        db = await kind.open(config, credentials, content)
        try:
            return await kind.check(db)
        finally:
            await db.aclose()
    except DatabaseError as exc:
        refused = kind.refusal(exc)
    finally:
        await kind.close()
    raise refused


class DatabasePlugin(Plugin):
    connection_class = DatabaseConnection
    modes = frozenset(Mode)
    config_model = DatabaseConfig
    connection_fields = FIELDS
    credentials_model = DatabaseCredentials
    connection_secrets = frozenset({"password"})

    async def verify_credentials(
        self,
        config: DatabaseConfig,
        credentials: DatabaseCredentials | None,
        *,
        upload: UploadSource | None = None,
    ) -> ConnectResult:
        """Open with the admin's details, refuse a user that can write, and say who
        and what it connected to."""
        engine = engine_of(config)
        content = await _file(engine, upload)
        kind = KINDS[engine]()
        checked = await _checked(kind, config, password(engine, credentials), content)
        if checked.refused:
            raise ConnectRefused("role_can_write", privileges=checked.refused)
        tenant = kind.tenant(config)
        external = (
            f"sqlite:{fingerprint(content)}" if content else f"{checked.user}@{tenant}"
        )
        return ConnectResult(
            external_id=external,
            account=checked.user,
            tenant=tenant,
            server_version=checked.version,
            warnings=checked.warnings,
        )

    async def open(
        self, config: DatabaseConfig, credentials: DatabaseCredentials | None
    ) -> DatabaseConnection:
        if config.mode is Mode.RECORDED:
            return DatabaseConnection(
                config.mode, config, None, RecordedSource(PACKAGE)
            )
        engine = engine_of(config)
        return DatabaseConnection(config.mode, config, password(engine, credentials))
