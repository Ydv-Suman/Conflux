import uuid
from dataclasses import dataclass

import grpc

from app.config import get_settings

# Generated stubs will be at proto/team_authorization_pb2 and _pb2_grpc
# For now, use grpc dynamic invocation until stubs are compiled
_channel: grpc.Channel | None = None


@dataclass(frozen=True)
class TeamMembership:
    is_member: bool
    role: str
    capabilities: list[str]


def _get_channel() -> grpc.Channel:
    global _channel
    if _channel is None:
        settings = get_settings()
        _channel = grpc.insecure_channel(settings.identity_grpc_target)
    return _channel


def _metadata() -> list[tuple[str, str]]:
    settings = get_settings()
    return [("x-conflux-internal-token", settings.internal_grpc_token)]


# Role enum value → name mapping (matches proto TeamRole)
_ROLE_NAMES = {
    0: "UNSPECIFIED",
    1: "ADMIN",
    2: "TEAM_LEAD",
    3: "SENIOR_DEVELOPER",
    4: "DEVELOPER",
    5: "VIEWER",
}

# Capability enum value → name mapping (matches proto TeamCapability)
_CAPABILITY_NAMES = {
    0: "UNSPECIFIED",
    1: "VIEW_PROJECT",
    2: "CREATE_PROJECT",
    3: "CREATE_WORKSTREAM",
    4: "JOIN_WORKSTREAM",
    5: "EDIT_DOCUMENT",
    6: "APPROVE_CHANGE",
    7: "MANAGE_TEAM",
    8: "MANAGE_MEMBERS",
    9: "MANAGE_ROLES",
    10: "MANAGE_PROJECT",
}


def get_membership(team_id: uuid.UUID, user_id: uuid.UUID) -> TeamMembership:
    """Check if user is a member of the team and get their role/capabilities.

    Uses unary gRPC call matching workspace-service's
    GrpcTeamAuthorizationClient.getMembership pattern.
    """
    try:
        # Import generated stubs
        from proto import team_authorization_pb2, team_authorization_pb2_grpc

        channel = _get_channel()
        stub = team_authorization_pb2_grpc.TeamAuthorizationStub(channel)
        request = team_authorization_pb2.GetTeamMembershipRequest(
            user_id=str(user_id),
            team_id=str(team_id),
        )
        response = stub.GetMembership(request, metadata=_metadata(), timeout=3)
        return TeamMembership(
            is_member=response.is_member,
            role=_ROLE_NAMES.get(response.role, "UNSPECIFIED"),
            capabilities=[
                _CAPABILITY_NAMES.get(c, "UNSPECIFIED") for c in response.capabilities
            ],
        )
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.UNAVAILABLE:
            raise ConnectionError("Identity service unavailable") from e
        raise


def list_memberships(user_id: uuid.UUID) -> list[TeamMembership]:
    """List all team memberships for a user."""
    try:
        from proto import team_authorization_pb2, team_authorization_pb2_grpc

        channel = _get_channel()
        stub = team_authorization_pb2_grpc.TeamAuthorizationStub(channel)
        request = team_authorization_pb2.ListTeamMembershipsRequest(
            user_id=str(user_id),
        )
        response = stub.ListMemberships(request, metadata=_metadata(), timeout=3)
        return [
            TeamMembership(
                is_member=True,
                role=_ROLE_NAMES.get(m.role, "UNSPECIFIED"),
                capabilities=[
                    _CAPABILITY_NAMES.get(c, "UNSPECIFIED") for c in m.capabilities
                ],
            )
            for m in response.memberships
        ]
    except grpc.RpcError as e:
        if e.code() == grpc.StatusCode.UNAVAILABLE:
            raise ConnectionError("Identity service unavailable") from e
        raise


async def verify_membership(team_id: uuid.UUID, user_id: uuid.UUID) -> TeamMembership:
    """Verify membership and return it. Raises if not a member.

    Runs the blocking gRPC call; for async contexts, run in executor if
    latency becomes a concern.
    """
    membership = get_membership(team_id, user_id)
    if not membership.is_member:
        raise PermissionError(f"User {user_id} is not a member of team {team_id}")
    return membership
