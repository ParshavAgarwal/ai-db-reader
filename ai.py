"""
ai.py  ->  The "brain". Turns questions into SQL and generates plain-language answers.
"""

import os
from datetime import date

from dotenv import load_dotenv
from groq import Groq

# Reads GROQ_API_KEY and MODEL_NAME from the .env file
load_dotenv()

# Model is read from .env. If missing, we use default.
MODEL = os.getenv("MODEL_NAME", "llama-3.3-70b-versatile")


def get_client():
    """Create the Groq connection. Gives a clear error if the key is missing."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY not found. Add it to your .env file.")
    return Groq(api_key=api_key)


def question_to_sql(question, schema, dialect="SQL"):
    """Take a question + schema, return a SQL string."""

    date_instruction = (
        "use DATE('now')" if "sqlite" in dialect.lower() else "use CURDATE()"
    )

    system_prompt = f"""You are an expert {dialect} database analyst.
Convert the user's question into ONE valid {dialect} SELECT query.

Today's date is {date.today()}. For words like "today", "last month", "this year",
calculate dates from today's date (or {date_instruction}).

Database structure:
{schema}

CRITICAL RULES FOR JOINS:
- If a question asks about details from multiple tables (e.g., customer names AND what they bought or how much they spent), you MUST write a JOIN query using the Table Relationships (how to JOIN) listed in the structure above.
- Always use explicit JOIN syntax with table aliases (e.g. FROM customers c JOIN orders o ON o.customer_id = c.id).
- NEVER say CANNOT_ANSWER if the question can be resolved by joining the tables.

CRITICAL RULES FOR TEXT & FILTERS:
- Always make string comparisons case-insensitive. Use `LOWER(column) = LOWER('value')` or `LIKE 'value'` so that case variations (e.g. 'laptop' vs 'Laptop') always match.
- City and name spellings may vary (e.g. "Dilli" = "Delhi", "Bombay" = "Mumbai"). Use the standard spelling shown in the schema examples.

OTHER RULES:
- Reply with ONLY the SQL query. No explanation, no markdown formatting.
- Use only the tables and columns listed above.
- Only write SELECT queries. Never modify data.
- Add LIMIT 100 unless the user asks for a specific number of rows or aggregate total.
- If the question genuinely cannot be answered with these tables, reply exactly: CANNOT_ANSWER

Examples:
Q: Delhi ke customers dikhao
A: SELECT * FROM customers WHERE LOWER(city) = 'delhi' LIMIT 100

Q: sabse zyada paisa kisne kharch kiya?
A: SELECT c.name, SUM(o.amount) AS total_spent FROM customers c JOIN orders o ON o.customer_id = c.id GROUP BY c.id, c.name ORDER BY total_spent DESC LIMIT 1

Q: which customer bought laptop and what is their city
A: SELECT c.name, c.city, o.product, o.amount FROM customers c JOIN orders o ON o.customer_id = c.id WHERE LOWER(o.product) = 'laptop' LIMIT 100

Q: har city ki total sales batao
A: SELECT c.city, SUM(o.amount) AS total_sales FROM customers c JOIN orders o ON o.customer_id = c.id GROUP BY c.city ORDER BY total_sales DESC LIMIT 100

Q: show customers with their ordered items
A: SELECT c.name, c.city, o.product, o.amount, o.order_date FROM customers c JOIN orders o ON o.customer_id = c.id LIMIT 100
"""

    client = get_client()
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question},
        ],
        temperature=0,
        max_tokens=1000,
    )

    sql = response.choices[0].message.content.strip()

    # Clean up formatting if AI wrapped SQL in markdown block
    if sql.startswith("```"):
        lines = sql.split("\n")
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        sql = "\n".join(lines).strip()

    sql = sql.replace("```sql", "").replace("```", "").strip()
    return sql


def explain_results(question, sql, df):
    """
    Generate a friendly, natural language answer (in English or Hinglish)
    summarizing the query findings alongside the data table.
    """
    if df is None:
        return ""

    if len(df) == 0:
        return "No matching records were found for your query."

    # Prepare preview of data (up to 10 rows for context)
    preview = df.head(10).to_string(index=False)
    row_count = len(df)

    prompt = f"""You are a helpful and concise database analyst.
The user asked: "{question}"
SQL query executed: {sql}
Result rows ({row_count} total):
{preview}

Instructions:
1. Provide a direct, natural-language answer in 1 to 2 clear sentences.
2. Match the language style of the user (if user asked in Hindi/Hinglish, reply in friendly Hinglish; if in English, reply in English).
3. Mention key figures, top names, or totals directly.
4. Do not mention "SQL", "query", or "database". Talk directly to the user like a human colleague.
"""

    try:
        client = get_client()
        response = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=250,
        )
        return response.choices[0].message.content.strip()
    except Exception:
        # Fallback if explanation generation fails
        if row_count == 1 and len(df.columns) <= 2:
            val = df.iloc[0].values
            return f"Result: {', '.join(str(v) for v in val)}"
        return f"Found {row_count} matching result(s):"
