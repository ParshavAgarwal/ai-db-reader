"""
app.py  ->  Streamlit UI for Talk to your Database.
Connect to a live MySQL database or upload your database file (.sql, .db, .csv).
Provides natural-language answers and interactive data tables with multi-table JOIN support.
"""

import os
import tempfile
import streamlit as st

from ai import question_to_sql, explain_results
from db import (
    connect_mysql,
    connect_sqlite,
    create_db_from_sql,
    create_db_from_csvs,
    execute_sql_on_mysql,
    get_schema,
    is_safe,
    run_query,
)

st.set_page_config(page_title="Talk to your Database", page_icon="💬", layout="wide")
st.title("💬 Talk to your Database")
st.caption("Ask questions in plain English or Hinglish about your uploaded database or live MySQL database.")

# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []

# ---------- SIDEBAR: CONNECT OR UPLOAD DATABASE ----------
with st.sidebar:
    st.header("🗄️ Database Source")

    if "engine" in st.session_state:
        st.success(f"Connected: **{st.session_state.get('source_name', 'Database')}**")
        st.caption(f"Dialect: {st.session_state.get('dialect', 'SQL')}")
        if st.button("🔌 Disconnect / Switch Database", use_container_width=True):
            del st.session_state["engine"]
            if "schema" in st.session_state:
                del st.session_state["schema"]
            st.session_state.messages = []
            st.rerun()

        # If connected to MySQL, allow running a .sql script to initialize/update tables
        if st.session_state.get("dialect") == "MySQL":
            with st.expander("📥 Run .sql script on this MySQL DB"):
                sql_upload = st.file_uploader("Upload .sql file to run", type=["sql"], key="mysql_sql_uploader")
                if sql_upload and st.button("Execute on MySQL"):
                    try:
                        content = sql_upload.getvalue().decode("utf-8")
                        execute_sql_on_mysql(st.session_state.engine, content)
                        st.session_state.schema = get_schema(st.session_state.engine)
                        st.success("Script executed successfully! Schema refreshed.")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Execution error: {e}")
    else:
        source_type = st.radio(
            "Select how you want to connect:",
            ["📁 Upload Database File", "🔌 Connect MySQL Database"],
            index=0,
        )

        st.divider()

        # OPTION 1: UPLOAD DATABASE FILE (.sql, .db, .csv)
        if source_type == "📁 Upload Database File":
            st.subheader("Upload your database")
            st.write("Upload your database dump (**`.sql`** like `sample_data.sql`), SQLite file (**`.db`**, **`.sqlite`**), or table spreadsheets (**`.csv`**):")

            uploaded_files = st.file_uploader(
                "Choose files",
                type=["sql", "db", "sqlite", "sqlite3", "csv"],
                accept_multiple_files=True,
                help="Upload sample_data.sql or any SQL dump, SQLite DB, or CSV files."
            )

            if uploaded_files:
                if st.button("🚀 Load Database", type="primary", use_container_width=True):
                    try:
                        sql_files = [f for f in uploaded_files if f.name.endswith(".sql")]
                        sqlite_files = [f for f in uploaded_files if f.name.endswith((".db", ".sqlite", ".sqlite3"))]
                        csv_files = [f for f in uploaded_files if f.name.endswith(".csv")]

                        engine = None
                        source_name = ""

                        # 1. If SQL dump file uploaded (e.g. sample_data.sql)
                        if sql_files:
                            first_sql = sql_files[0]
                            content = first_sql.getvalue().decode("utf-8", errors="replace")
                            engine = create_db_from_sql(content)
                            source_name = f"SQL Script: {first_sql.name}"

                        # 2. If SQLite db uploaded
                        elif sqlite_files:
                            first_sqlite = sqlite_files[0]
                            temp_dir = tempfile.gettempdir()
                            save_path = os.path.join(temp_dir, first_sqlite.name)
                            with open(save_path, "wb") as f:
                                f.write(first_sqlite.getbuffer())
                            engine = connect_sqlite(save_path)
                            source_name = f"SQLite: {first_sqlite.name}"

                        # 3. If CSV files uploaded
                        elif csv_files:
                            engine = create_db_from_csvs(csv_files)
                            names = ", ".join(os.path.splitext(f.name)[0] for f in csv_files)
                            source_name = f"CSV: {names}"

                        if engine:
                            schema = get_schema(engine)
                            if not schema:
                                st.warning("Database loaded, but no tables were found in the file.")
                            else:
                                st.session_state.engine = engine
                                st.session_state.schema = schema
                                st.session_state.dialect = "SQLite"
                                st.session_state.source_name = source_name
                                st.session_state.messages = []
                                st.success(f"Connected to {source_name}!")
                                st.rerun()

                    except Exception as e:
                        st.error(f"Failed to load database: {e}")

        # OPTION 2: CONNECT TO MYSQL DATABASE
        elif source_type == "🔌 Connect MySQL Database":
            st.subheader("Connect to MySQL Server")
            host = st.text_input("Host", value="localhost")
            port = st.text_input("Port", value="3306")
            user = st.text_input("Username", value="root", help="Often 'root' on local MySQL, or your custom user like 'ai_reader'")
            password = st.text_input("Password", type="password")
            database = st.text_input("Database name", value="shop_demo", help="Name of the database in MySQL (e.g. shop_demo)")

            if st.button("🔗 Connect to MySQL", type="primary", use_container_width=True):
                try:
                    engine = connect_mysql(host, port, user, password, database)
                    schema = get_schema(engine, database)
                    st.session_state.engine = engine
                    st.session_state.schema = schema
                    st.session_state.dialect = "MySQL"
                    st.session_state.source_name = f"MySQL: {database}"
                    st.session_state.messages = []
                    st.success(f"Connected to MySQL database '{database}'!")
                    st.rerun()
                except Exception as e:
                    st.error(f"Could not connect: {e}")
                    with st.expander("💡 Troubleshooting Tips"):
                        st.markdown("""
                        - **Access denied (using password: NO)**: The password field was empty. Enter your MySQL password.
                        - **Access denied for user**: Verify your MySQL username and password. If connecting as `root`, enter your root password.
                        - **Unknown database**: Create the database in MySQL first, or upload `sample_data.sql` in the **📁 Upload Database File** tab.
                        - **Can't connect to MySQL server**: Make sure MySQL service is running on your machine.
                        """)


# If not connected yet, display instructions
if "engine" not in st.session_state:
    st.info("👈 Please **Upload your database file** (`sample_data.sql`, `.db`, `.csv`) or **Connect your MySQL database** in the sidebar to get started.")
    st.stop()

# Show active database structure
with st.expander(f"📚 Database structure - {st.session_state.get('source_name', '')}", expanded=True):
    st.code(st.session_state.schema, language="sql")


# ---------- CHAT HISTORY ----------
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            st.write(msg["text"])
        else:
            if msg.get("error"):
                st.error(msg["error"])

            # 1. Natural language conversational answer
            if msg.get("text_answer"):
                st.markdown(msg["text_answer"])

            # 2. SQL query in expander
            if msg.get("sql"):
                with st.expander("🔍 Show SQL Query"):
                    st.code(msg["sql"], language="sql")

            # 3. Interactive Data table
            if msg.get("df") is not None and len(msg["df"]) > 0:
                df = msg["df"]
                st.dataframe(df, use_container_width=True)
                col1, col2 = st.columns([1, 4])
                with col1:
                    st.caption(f"{len(df)} row(s) returned")
                with col2:
                    csv_data = df.to_csv(index=False).encode("utf-8")
                    st.download_button(
                        label="📥 Download CSV",
                        data=csv_data,
                        file_name="query_results.csv",
                        mime="text/csv",
                        key=f"dl_{hash(msg.get('sql', ''))}"
                    )


# ---------- ASK A QUESTION ----------
question = st.chat_input("Ask a question about your database (e.g., 'sabse zyada sales kiski hui?' or 'which customer bought laptop and what is their city')")

if question:
    st.session_state.messages.append({"role": "user", "text": question})
    answer = {"role": "assistant"}

    try:
        with st.spinner("Analyzing question & writing SQL..."):
            dialect = st.session_state.get("dialect", "SQL")
            sql = question_to_sql(question, st.session_state.schema, dialect=dialect)

        if sql == "CANNOT_ANSWER":
            answer["error"] = "I cannot answer that question with the tables and columns available in this database."
        else:
            answer["sql"] = sql
            ok, reason = is_safe(sql)
            if not ok:
                answer["error"] = f"Query blocked for safety: {reason}"
            else:
                with st.spinner("Running query & analyzing results..."):
                    df = run_query(st.session_state.engine, sql)
                    answer["df"] = df
                    answer["text_answer"] = explain_results(question, sql, df)

    except Exception as e:
        answer["error"] = f"Error: {e}"

    st.session_state.messages.append(answer)
    st.rerun()
