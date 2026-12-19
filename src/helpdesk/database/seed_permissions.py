from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from src.helpdesk.database.connection import SessionLocal
from src.helpdesk.database.models import (
    Permission,
    Role,
    RolePermission,
)
from src.helpdesk.security.permissions import (
    PERMISSION_DESCRIPTIONS,
    ROLE_PERMISSIONS,
)


def seed_permissions() -> None:
    with SessionLocal.begin() as db:

        roles = db.scalars(
            select(Role)
        ).all()

        role_map = {
            role.name: role.id
            for role in roles
        }

        missing_roles = (
            set(ROLE_PERMISSIONS) - set(role_map)
        )

        if missing_roles:
            raise RuntimeError(
                f"Missing roles: {sorted(missing_roles)}"
            )

        # Insert permission definitions.
        for code, description in (
            PERMISSION_DESCRIPTIONS.items()
        ):
            statement = (
                insert(Permission)
                .values(
                    code=code.value,
                    description=description,
                )
                .on_conflict_do_nothing(
                    index_elements=["code"]
                )
            )

            db.execute(statement)

        # Assign permissions to each role.
        for role_name, permissions in (
            ROLE_PERMISSIONS.items()
        ):
            role_id = role_map[role_name]

            for permission in permissions:
                statement = (
                    insert(RolePermission)
                    .values(
                        role_id=role_id,
                        permission_code=permission.value,
                    )
                    .on_conflict_do_nothing(
                        index_elements=[
                            "role_id",
                            "permission_code",
                        ]
                    )
                )

                db.execute(statement)

    print("Permission seeding completed successfully.")
    print(
        f"Permissions configured: "
        f"{len(PERMISSION_DESCRIPTIONS)}"
    )

    for role_name, permissions in (
        ROLE_PERMISSIONS.items()
    ):
        print(
            f"{role_name}: "
            f"{len(permissions)} default permissions"
        )


if __name__ == "__main__":
    seed_permissions()