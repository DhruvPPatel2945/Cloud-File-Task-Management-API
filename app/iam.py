from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from . import db_models
from .security import get_current_user


router = APIRouter(prefix="/iam", tags=["iam"])

ROLE_POLICIES: dict[str, set[str]] = {
    "readonly": {
        "tasks:read",
        "files:read",
        "files:download",
        "iam:inspect",
    },
    "member": {
        "tasks:create",
        "tasks:read",
        "tasks:update",
        "tasks:delete",
        "files:upload",
        "files:read",
        "files:download",
        "files:delete",
        "iam:inspect",
    },
    "admin": {
        "tasks:create",
        "tasks:read",
        "tasks:update",
        "tasks:delete",
        "files:upload",
        "files:read",
        "files:download",
        "files:delete",
        "iam:inspect",
        "iam:audit",
    },
}


class PolicyStatement(BaseModel):
    effect: str
    actions: list[str]
    resource: str
    condition: str


class PrincipalPolicyResponse(BaseModel):
    principal: str
    role: str
    statements: list[PolicyStatement]


def authorize_action(
    user: db_models.User,
    action: str,
    *,
    resource_owner_id: Optional[int] = None,
) -> None:
    """Enforce least-privilege action permissions and resource ownership."""
    allowed_actions = ROLE_POLICIES.get(user.role, set())
    if action not in allowed_actions:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{user.role}' is not authorized to perform '{action}'",
        )

    if resource_owner_id is not None and resource_owner_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resource not found",
        )


def build_principal_policy(user: db_models.User) -> PrincipalPolicyResponse:
    actions = sorted(ROLE_POLICIES.get(user.role, set()))
    statements = [
        PolicyStatement(
            effect="Allow",
            actions=[a for a in actions if not a.startswith("iam:audit")],
            resource=f"urn:task-api:user:{user.id}:*",
            condition="StringEquals(resource.owner_id, principal.id)",
        )
    ]
    if "iam:audit" in actions:
        statements.append(
            PolicyStatement(
                effect="Allow",
                actions=["iam:audit"],
                resource="urn:task-api:system:policies",
                condition="RoleEquals(admin)",
            )
        )
    return PrincipalPolicyResponse(
        principal=f"urn:task-api:user:{user.id}",
        role=user.role,
        statements=statements,
    )


@router.get("/me", response_model=PrincipalPolicyResponse)
def get_my_iam_policy(
    current_user: Annotated[
        db_models.User,
        Depends(get_current_user),
    ],
):
    authorize_action(current_user, "iam:inspect")
    return build_principal_policy(current_user)


@router.get("/policies")
def get_system_policy_definitions(
    current_user: Annotated[
        db_models.User,
        Depends(get_current_user),
    ],
):
    authorize_action(current_user, "iam:audit")
    return {
        role: sorted(actions)
        for role, actions in sorted(ROLE_POLICIES.items())
    }
