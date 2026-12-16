"""Assistant identity resolution and configuration."""
import uuid

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistants.models import Assistant, AssistantType
from app.shared.credentials import encrypt
from app.shared.errors import NotFoundError


async def resolve_assistants(
    db: AsyncSession, team_id: uuid.UUID, user_id: uuid.UUID,
) -> list[Assistant]:
    """Return the two assistants for this user+team, creating on first access."""
    # Check for existing
    result = await db.execute(
        select(Assistant).where(
            and_(
                Assistant.team_id == team_id,
                (
                    (Assistant.type == AssistantType.SHARED)
                    | (
                        (Assistant.type == AssistantType.PERSONAL)
                        & (Assistant.user_id == user_id)
                    )
                ),
            )
        )
    )
    existing = list(result.scalars().all())

    has_shared = any(a.type == AssistantType.SHARED for a in existing)
    has_personal = any(a.type == AssistantType.PERSONAL for a in existing)

    if not has_shared:
        shared = Assistant(
            team_id=team_id,
            type=AssistantType.SHARED,
            user_id=None,
            display_name="Shared Agent",
        )
        db.add(shared)
        existing.append(shared)

    if not has_personal:
        personal = Assistant(
            team_id=team_id,
            type=AssistantType.PERSONAL,
            user_id=user_id,
            display_name="My Assistant",
        )
        db.add(personal)
        existing.append(personal)

    if not has_shared or not has_personal:
        await db.commit()
        for a in existing:
            await db.refresh(a)

    return existing


async def get_assistant(db: AsyncSession, assistant_id: uuid.UUID) -> Assistant:
    result = await db.execute(select(Assistant).where(Assistant.id == assistant_id))
    assistant = result.scalar_one_or_none()
    if assistant is None:
        raise NotFoundError("Assistant not found")
    return assistant


async def update_configuration(
    db: AsyncSession,
    assistant_id: uuid.UUID,
    configuration: dict,
) -> Assistant:
    assistant = await get_assistant(db, assistant_id)
    config = dict(configuration)
    # Clients never receive encrypted credentials and cannot submit their own.
    config.pop("api_key_encrypted", None)
    config.pop("api_key_set", None)
    if "api_key" not in config and config.get("provider") == assistant.configuration.get("provider"):
        if assistant.configuration.get("api_key_encrypted"):
            config["api_key_encrypted"] = assistant.configuration["api_key_encrypted"]
            config["api_key_set"] = True
    if "api_key" in config:
        raw_key = config.pop("api_key")
        if raw_key:
            config["api_key_encrypted"] = encrypt(raw_key)
            config["api_key_set"] = True
        else:
            config.pop("api_key_encrypted", None)
            config["api_key_set"] = False
    assistant.configuration = config
    await db.commit()
    await db.refresh(assistant)
    return assistant


async def delete_assistant(db: AsyncSession, assistant_id: uuid.UUID) -> None:
    assistant = await get_assistant(db, assistant_id)
    await db.delete(assistant)
    await db.commit()


def safe_configuration(assistant: Assistant) -> dict:
    """Return configuration with secrets stripped for client responses."""
    config = dict(assistant.configuration)
    config.pop("api_key_encrypted", None)
    return config
