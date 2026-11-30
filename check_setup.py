"""
check_setup.py  ->  Verifies Groq API and sample_data.sql database loading.
Run with: python check_setup.py
"""

import os
from dotenv import load_dotenv

load_dotenv()

print("1) Checking .env configuration...")
api_key = os.getenv("GROQ_API_KEY")
if api_key and "your-groq-key-here" not in api_key:
    print("   ✅ OK - GROQ_API_KEY found")
else:
    print("   ❌ PROBLEM - GROQ_API_KEY missing or not set in .env")
    raise SystemExit

print("\n2) Checking Groq API connection...")
try:
    from ai import MODEL, get_client

    reply = get_client().chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": "Say OK"}],
        max_tokens=10,
    )
    print(f"   ✅ OK - Groq model '{MODEL}' replied: {reply.choices[0].message.content.strip()}")
except Exception as e:
    print(f"   ❌ PROBLEM - Groq API error: {e}")
    raise SystemExit

print("\n3) Testing Database file loading (sample_data.sql)...")
try:
    from db import create_db_from_sql, get_schema, run_query

    with open("sample_data.sql", "r") as f:
        sql_content = f.read()

    engine = create_db_from_sql(sql_content)
    schema = get_schema(engine)
    df = run_query(engine, "SELECT COUNT(*) AS total_customers FROM customers")
    print(f"   ✅ OK - Database loaded successfully from sample_data.sql ({df.iloc[0]['total_customers']} customers found)")
    print(f"      Schema: {schema.replace(chr(10), ' | ')}")
except Exception as e:
    print(f"   ❌ PROBLEM loading sample_data.sql: {e}")

print("\n4) Optional: Checking local MySQL Server...")
try:
    from db import connect_mysql
    mysql_engine = connect_mysql("localhost", "3306", "root", "", "shop_demo")
    print("   ✅ OK - MySQL connected to 'shop_demo'")
except Exception as e:
    print(f"   ℹ️  Note: Direct MySQL server check: {e}")

print("\n🎉 Ready! Run the app with:\n   streamlit run app.py")
