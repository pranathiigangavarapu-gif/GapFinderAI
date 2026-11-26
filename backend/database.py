from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# SQLite database file
DATABASE_URL = "sqlite:///./gapfinder.db"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()


def ensure_sqlite_compatibility():
    """Add columns introduced after the original scaffold without deleting existing data."""
    with engine.begin() as connection:
        students = connection.exec_driver_sql("PRAGMA table_info(students)").fetchall()
        if students:
            student_columns = {row[1] for row in students}
            if "password_hash" not in student_columns:
                connection.exec_driver_sql("ALTER TABLE students ADD COLUMN password_hash VARCHAR")
            if "created_at" not in student_columns:
                connection.exec_driver_sql("ALTER TABLE students ADD COLUMN created_at DATETIME")

        topics = connection.exec_driver_sql("PRAGMA table_info(topics)").fetchall()
        if topics:
            topic_columns = {row[1] for row in topics}
            for name, sql_type in (
                ("unit", "VARCHAR"),
                ("subtopic", "VARCHAR"),
                ("description", "TEXT"),
                ("question_count", "INTEGER DEFAULT 0"),
            ):
                if name not in topic_columns:
                    connection.exec_driver_sql(f"ALTER TABLE topics ADD COLUMN {name} {sql_type}")

        chunks = connection.exec_driver_sql("PRAGMA table_info(document_chunks)").fetchall()
        if chunks:
            chunk_columns = {row[1] for row in chunks}
            for name, declaration in (
                ("document_id", "INTEGER DEFAULT 0"),
                ("student_id", "INTEGER DEFAULT 0"),
                ("document_type", "VARCHAR DEFAULT ''"),
            ):
                if name not in chunk_columns:
                    connection.exec_driver_sql(f"ALTER TABLE document_chunks ADD COLUMN {name} {declaration}")


# Database session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()