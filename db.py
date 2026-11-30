"""
db.py  ->  Database connections, schema extraction, and query execution.
Provides rich schema information including table relationships (JOIN keys) and sample values.
"""

import os
import re
import tempfile
from urllib.parse import quote_plus

import pandas as pd
from sqlalchemy import create_engine, inspect, text


def connect_mysql(host, port, user, password, database=None):
    """Connect to MySQL and return an engine."""
    db_part = f"/{database}" if database else ""
    url = f"mysql+pymysql://{user}:{quote_plus(password)}@{host}:{port}{db_part}"
    engine = create_engine(url, connect_args={"connect_timeout": 5})

    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return engine


def execute_sql_on_mysql(engine, sql_script):
    """Execute a multi-statement SQL script (like sample_data.sql) on MySQL."""
    statements = []
    current = []
    for line in sql_script.splitlines():
        trimmed = line.strip()
        if trimmed.startswith("--") or trimmed.startswith("/*") or not trimmed:
            continue
        current.append(line)
        if trimmed.endswith(";"):
            statements.append("\n".join(current))
            current = []

    if current and "\n".join(current).strip():
        statements.append("\n".join(current))

    with engine.connect() as conn:
        for stmt in statements:
            cleaned = stmt.strip()
            if cleaned:
                conn.execute(text(cleaned))
        conn.commit()


def connect_sqlite(db_path):
    """Connect to an existing SQLite database file."""
    url = f"sqlite:///{os.path.abspath(db_path)}"
    engine = create_engine(url)
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return engine


def create_db_from_sql(sql_content):
    """
    Parse and load a .sql file (e.g. sample_data.sql or any SQL dump) into a local database.
    Cleans MySQL-specific administration commands so it can run anywhere.
    """
    import sqlite3

    temp_dir = tempfile.gettempdir()
    db_file = os.path.join(temp_dir, f"uploaded_sql_{os.getpid()}.db")

    if os.path.exists(db_file):
        try:
            os.remove(db_file)
        except Exception:
            pass

    lines = []
    for line in sql_content.splitlines():
        stripped = line.strip().lower()
        if (
            stripped.startswith("create database")
            or stripped.startswith("use ")
            or stripped.startswith("create user")
            or stripped.startswith("grant ")
            or stripped.startswith("flush ")
        ):
            continue

        # Convert auto-increment syntax for SQLite
        line = re.sub(
            r"\bINT\s+PRIMARY\s+KEY\s+AUTO_INCREMENT\b",
            "INTEGER PRIMARY KEY AUTOINCREMENT",
            line,
            flags=re.IGNORECASE,
        )
        line = re.sub(
            r"\bINT\s+AUTO_INCREMENT\b",
            "INTEGER PRIMARY KEY AUTOINCREMENT",
            line,
            flags=re.IGNORECASE,
        )
        line = re.sub(
            r"\bAUTO_INCREMENT\b",
            "AUTOINCREMENT",
            line,
            flags=re.IGNORECASE,
        )
        lines.append(line)

    cleaned_sql = "\n".join(lines)

    conn = sqlite3.connect(db_file)
    try:
        conn.executescript(cleaned_sql)
    finally:
        conn.close()

    engine = create_engine(f"sqlite:///{db_file}")
    return engine


def create_db_from_csvs(uploaded_files):
    """Convert one or more uploaded CSV files into a database."""
    temp_dir = tempfile.gettempdir()
    db_file = os.path.join(temp_dir, f"uploaded_csv_{os.getpid()}.db")

    if os.path.exists(db_file):
        try:
            os.remove(db_file)
        except Exception:
            pass

    engine = create_engine(f"sqlite:///{db_file}")

    for uploaded_file in uploaded_files:
        name = uploaded_file.name
        table_name = re.sub(r"[^a-zA-Z0-9_]", "_", os.path.splitext(name)[0]).lower()
        if table_name and table_name[0].isdigit():
            table_name = f"t_{table_name}"

        df = pd.read_csv(uploaded_file)
        df.to_sql(table_name, engine, if_exists="replace", index=False)

    return engine


def get_schema(engine, database=None):
    """
    Return rich database structure including:
    1. Table names and column types
    2. Sample distinct values for text columns (helps AI know exact spellings/formats)
    3. Foreign keys & table relationships (tells AI how to JOIN tables)
    """
    inspector = inspect(engine)
    table_names = inspector.get_table_names()

    lines = ["Tables:"]
    relationships = []

    for table in table_names:
        cols = inspector.get_columns(table)
        col_desc = []
        for col in cols:
            col_name = col["name"]
            col_type = str(col["type"])
            sample_str = ""

            # Extract a few sample values for text columns so the AI knows real values
            type_lower = col_type.lower()
            if any(t in type_lower for t in ["char", "text", "string", "varchar"]):
                try:
                    with engine.connect() as conn:
                        q = text(f'SELECT DISTINCT `{col_name}` FROM `{table}` WHERE `{col_name}` IS NOT NULL LIMIT 4')
                        # For SQLite, backticks or double quotes work
                        res = conn.execute(q).fetchall()
                        vals = [repr(str(r[0])) for r in res if r[0] is not None]
                        if vals:
                            sample_str = f" [examples: {', '.join(vals)}]"
                except Exception:
                    pass

            col_desc.append(f"{col_name} {col_type}{sample_str}")
        lines.append(f"- {table}({', '.join(col_desc)})")

        # Explicit foreign keys
        try:
            fks = inspector.get_foreign_keys(table)
            for fk in fks:
                if fk.get("constrained_columns") and fk.get("referred_table"):
                    for c_col, r_col in zip(fk["constrained_columns"], fk.get("referred_columns", ["id"])):
                        relationships.append(f"{table}.{c_col} = {fk['referred_table']}.{r_col}")
        except Exception:
            pass

    # Infer relationships based on column naming (e.g. orders.customer_id = customers.id)
    for table in table_names:
        cols = inspector.get_columns(table)
        for col in cols:
            cname = col["name"].lower()
            if cname.endswith("_id") and cname != "id":
                base_entity = cname[:-3]
                for target_table in table_names:
                    t_lower = target_table.lower()
                    if t_lower in [base_entity, f"{base_entity}s", f"{base_entity}es"]:
                        rel_str = f"{table}.{col['name']} = {target_table}.id"
                        if rel_str not in relationships:
                            relationships.append(rel_str)

    if relationships:
        lines.append("\nTable Relationships (how to JOIN):")
        for rel in sorted(set(relationships)):
            lines.append(f"- {rel}")

    return "\n".join(lines)


# Words that change data. Blocked during chat questions.
BLOCKED_WORDS = [
    "insert", "update", "delete", "drop", "alter", "truncate",
    "create", "replace", "grant", "revoke", "rename"
]


def is_safe(sql):
    """Return (True, '') if the SQL is a read-only SELECT, else (False, reason)."""
    cleaned = sql.strip().rstrip(";").lower()

    if not (cleaned.startswith("select") or cleaned.startswith("with")):
        return False, "Only SELECT queries are allowed."

    if ";" in cleaned:
        return False, "Multiple statements are not allowed."

    for word in BLOCKED_WORDS:
        if re.search(rf"\b{word}\b", cleaned):  # \b = whole word only
            return False, f"The word '{word}' is not allowed."

    return True, ""


def run_query(engine, sql):
    """Run the SQL and return the result as a pandas table."""
    return pd.read_sql(text(sql), engine)
