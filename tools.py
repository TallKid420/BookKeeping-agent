# tools.py
import pandas as pd
from langchain_core.tools import tool
from db import query_sql, engine
import io, base64
from datetime import datetime
import matplotlib.pyplot as plt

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

@tool
def generate_report(period: str = "last month") -> str:
    """
    Produce a short markdown report (with an embedded PNG chart) for the given period.
    Period can be a natural phrase like "Q1 2024", "January 2023", or "last 30 days".
    """
    # Resolve period → start/end dates (simple heuristic)
    from dateutil import parser, relativedelta
    today = datetime.today().date()
    if period.lower() == "last month":
        start = (today.replace(day=1) - relativedelta.relativedelta(months=1))
        end = today.replace(day=1) - relativedelta.relativedelta(days=1)
    elif period.lower().startswith("q"):
        # e.g., "Q2 2024"
        q, yr = period.split()
        yr = int(yr)
        q = int(q[1])
        start = datetime(yr, 3 * q - 2, 1).date()
        end = (datetime(yr, 3 * q + 1, 1) - relativedelta.relativedelta(days=1)).date()
    else:
        # fallback: try to parse as a single month
        dt = parser.parse(period, fuzzy=True)
        start = dt.replace(day=1).date()
        end = (dt.replace(day=1) + relativedelta.relativedelta(months=1) - relativedelta.relativedelta(days=1)).date()

    # Pull data
    sql = f"""
        SELECT date, amount, category, type
        FROM transactions
        WHERE date BETWEEN '{start}' AND '{end}'
    """
    df = pd.read_sql_query(sql, con=engine)

    # Summaries
    total_income = df.loc[df["type"] == "income", "amount"].sum()
    total_expense = df.loc[df["type"] == "expense", "amount"].sum()
    net = total_income + total_expense

    # Bar chart by category (expenses only)
    exp_by_cat = (
        df.loc[df["type"] == "expense"]
        .groupby("category")["amount"]
        .sum()
        .sort_values()
    )
    fig, ax = plt.subplots(figsize=(6, 4))
    exp_by_cat.plot.barh(ax=ax, color="#d9534f")
    ax.set_title(f"Expenses by Category ({period})")
    ax.set_xlabel("Amount ($)")
    plt.tight_layout()

    # Encode chart as base64 PNG
    buf = io.BytesIO()
    plt.savefig(buf, format="png")
    plt.close(fig)
    img_b64 = base64.b64encode(buf.getvalue()).decode()

    markdown = f"""## 📊 Bookkeeping Report – {period}
| Metric | Amount |
|--------|--------|
| **Income** | ${total_income:,.2f} |
| **Expense** | ${-total_expense:,.2f} |
| **Net** | ${net:,.2f} |

![expenses]data:image/png;base64,{img_b64}
"""
    return markdown