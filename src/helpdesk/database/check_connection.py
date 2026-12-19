from sqlalchemy import text

from .connection import engine


def check_database_connection() -> None:

    with engine.connect() as connection:

        database = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

        pg_version = connection.execute(
            text("SHOW server_version")
        ).scalar_one()

        vector_version = connection.execute(
            text(
                """
                SELECT extversion
                FROM pg_extension
                WHERE extname = 'vector'
                """
            )
        ).scalar_one_or_none()

        distance = connection.execute(
            text(
                """
                SELECT '[1,0,0]'::vector
                <=> '[1,0,0]'::vector
                """
            )
        ).scalar_one()

        print("Database connection successful!")
        print(f"Database: {database}")
        print(f"PostgreSQL version: {pg_version}")
        print(f"pgvector version: {vector_version}")
        print(f"Cosine distance: {distance}")

        assert vector_version is not None
        assert distance == 0

        print("All database checks passed!")


if __name__ == "__main__":
    try:
        check_database_connection()
    finally:
        engine.dispose()