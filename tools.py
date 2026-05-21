# tools.py
import pandas as pd
from langchain_core.tools import tool
from db import query_sql, engine

@tool
def sql_query(prompt: str) -> str:
    """
    Convert a natural‑language bookkeeping request into a SQL SELECT statement,
    execute it, and return the result as a markdown table.
    Example prompt: "total expense for March 2024 by category"
    """
    # 1️⃣ Use a small LLM (phi3) to generate the SQL – we keep it deterministic
    from langchain_community.llms import Ollama
    from langchain.prompts import PromptTemplate

    sql_prompt = PromptTemplate.from_template(
        """You are a SQL generator for a SQLite table named `transactions` with columns:
        id, date (YYYY-MM-DD), description, amount, type, category.

        Write a **single** valid SQLite SELECT statement that answers the user's request.
        Do NOT include any semicolons or extra text.

        User request: {request}
        """
    )
    llm = Ollama(model="phi3:mini")
    sql = llm.invoke(sql_prompt.format(request=prompt)).strip()
    # Safety: allow only SELECT statements
    if not sql.lower().startswith("select"):
        raise ValueError("Generated non‑SELECT SQL – rejected for safety.")
    # 2️⃣ Execute
    df = pd.read_sql_query(sql, con=engine)
    return df.to_markdown()