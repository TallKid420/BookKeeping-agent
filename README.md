# BookKeeping-agent

1. High‑level Architecture
+-------------------+          +-------------------+          +-------------------+
|   Gmail (IMAP)    |  --->    |   Ingestion Layer |  --->    |   Extraction &   |
|   (free account) |          |   (Python)        |          |   Classification |
+-------------------+          +-------------------+          +-------------------+
                                   |                               |
                                   v                               v
                           +-------------------+          +-------------------+
                           |   File Store      |          |   LLM (Ollama)    |
                           |   (local dir)     |          |   (llama3/phi‑3)  |
                           +-------------------+          +-------------------+
                                   |                               |
                                   v                               v
                           +-------------------+          +-------------------+
                           |   Structured DB   |<--------|   LangChain       |
                           |   (SQLite/PG)     |   Tools  |   Agents/Chains   |
                           +-------------------+          +-------------------+
                                   |                               |
                                   v                               v
                           +-------------------+          +-------------------+
                           |   API / CLI / UI  |<--------|   Reporting       |
                           +-------------------+          +-------------------+
Component	What it does	Recommended tech
Gmail Ingestion	Pull new messages, download attachments (PDF, JPG, PNG)	imaplib + email lib, or Gmail API (google‑api‑python‑client)
File Store	Keep raw PDFs/images in a dated folder hierarchy	Simple pathlib + .gitignore
OCR / PDF parsing	Turn PDFs & images into machine‑readable text	pdfplumber (text PDFs) + pytesseract (images) + pdf2image
LLM Classification	Turn each line‑item into a structured record (date, amount, type, category, description)	Ollama model (e.g., llama3:8b, phi3:mini) via LangChain LLMChain
Vector Store (optional)	Fast semantic search for “find the coffee expense from March”	FAISS or Chroma (store the raw OCR text)
Relational DB	Persist the canonical bookkeeping table	SQLite for a single‑user bot, PostgreSQL if you want a server
LangChain Agent	Expose a natural‑language interface (add expense, show me Q1 profit, export CSV)	AgentExecutor, Tools for DB queries, report generation
Reporting / UI	CLI, FastAPI endpoint, or a tiny Streamlit dashboard	pandas, plotly, streamlit
Security / Privacy	Keep everything local, never send data to the cloud	Run Ollama locally, encrypt the DB (sqlcipher) if needed
2. Detailed Implementation Steps
2.1. Set up the environment
# 1️⃣ Create a fresh venv
python -m venv .venv
source .venv/bin/activate

# 2️⃣ Install core deps
pip install \
    langchain==0.2.5 \
    langchain-community==0.2.5 \
    langchain-openai==0.1.5 \   # only for optional OpenAI fallback
    python-dotenv \
    imapclient \
    google-auth google-auth-oauthlib google-auth-httplib2 \
    google-api-python-client \
    pdfplumber pdf2image pytesseract \
    pillow \
    sqlalchemy \
    pandas \
    faiss-cpu \
    streamlit \
    tqdm \
    rich

# 3️⃣ Install Tesseract (system package)
# Ubuntu/Debian
sudo apt-get install tesseract-ocr poppler-utils
# macOS (brew)
brew install tesseract poppler
Create a .env file (never commit it) with Gmail credentials or OAuth tokens:

# .env
GMAIL_USER=your.email@gmail.com
GMAIL_APP_PASSWORD=xxxxxxxxxxxx   # if you use App‑Password (2‑FA)
# OR, if you go the OAuth route, store the token path:
GOOGLE_TOKEN_PATH=./token.json
2.2. Gmail Ingestion
Option A – IMAP (quick & simple)

# gmail_imap.py
import imaplib, email, os, pathlib, base64
from email.header import decode_header
from dotenv import load_dotenv
load_dotenv()

MAILBOX = "INBOX"
ATTACHMENT_DIR = pathlib.Path("./raw_attachments")
ATTACHMENT_DIR.mkdir(exist_ok=True)

def _decode_mime_words(s):
    decoded = decode_header(s)
    return "".join([str(t[0], t[1] or "utf-8") if isinstance(t[0], bytes) else t[0] for t in decoded])

def fetch_unseen():
    user = os.getenv("GMAIL_USER")
    pwd = os.getenv("GMAIL_APP_PASSWORD")
    imap = imaplib.IMAP4_SSL("imap.gmail.com")
    imap.login(user, pwd)
    imap.select(MAILBOX)

    typ, data = imap.search(None, '(UNSEEN)')
    for num in data[0].split():
        typ, msg_data = imap.fetch(num, "(RFC822)")
        raw_email = msg_data[0][1]
        msg = email.message_from_bytes(raw_email)

        subject = _decode_mime_words(msg["Subject"])
        print(f"📧 New mail: {subject}")

        for part in msg.walk():
            if part.get_content_maintype() == "multipart":
                continue
            if part.get("Content-Disposition") is None:
                continue

            filename = part.get_filename()
            if filename:
                filename = _decode_mime_words(filename)
                payload = part.get_payload(decode=True)
                path = ATTACHMENT_DIR / filename
                with open(path, "wb") as f:
                    f.write(payload)
                print(f"   📎 Saved attachment → {path}")

        # mark as seen
        imap.store(num, '+FLAGS', '\\Seen')
    imap.logout()
Run it on a schedule (cron, schedule lib, or a simple while‑loop with time.sleep).

Option B – Gmail API (OAuth)

If you prefer the official API (recommended for long‑term stability), follow the quick‑start guide: https://developers.google.com/gmail/api/quickstart/python. The code will look similar, just replace the IMAP calls with service.users().messages().list() and service.users().messages().get().

2.3. OCR / PDF Text Extraction
# extract.py
import pdfplumber, pytesseract, pathlib, io
from pdf2image import convert_from_path
from PIL import Image
from tqdm import tqdm

RAW_DIR = pathlib.Path("./raw_attachments")
TEXT_DIR = pathlib.Path("./extracted_text")
TEXT_DIR.mkdir(exist_ok=True)

def _pdf_to_text(pdf_path: pathlib.Path) -> str:
    # Try a pure‑text extraction first (fast, works for bank statements that are already searchable)
    try:
        with pdfplumber.open(pdf_path) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
    except Exception:
        pass

    # Fallback to OCR
    images = convert_from_path(pdf_path, dpi=300, fmt="png")
    txt = ""
    for img in images:
        txt += pytesseract.image_to_string(img, lang="eng") + "\n"
    return txt

def _image_to_text(img_path: pathlib.Path) -> str:
    img = Image.open(img_path)
    return pytesseract.image_to_string(img, lang="eng")

def process_all():
    for p in tqdm(list(RAW_DIR.iterdir())):
        if p.suffix.lower() in {".pdf"}:
            txt = _pdf_to_text(p)
        elif p.suffix.lower() in {".png", ".jpg", ".jpeg"}:
            txt = _image_to_text(p)
        else:
            continue

        out_path = TEXT_DIR / (p.stem + ".txt")
        out_path.write_text(txt, encoding="utf-8")
        print(f"✅ Extracted → {out_path}")

if __name__ == "__main__":
    process_all()
Tip: Keep the raw PDFs for auditability. The extracted .txt files are the source for the LLM.

2.4. Prompt Engineering – Turning a blob of text into structured rows
We’ll use a few‑shot prompt that tells the model exactly how a line‑item looks. The prompt is stored in a separate file (prompt.txt) so you can tweak it without touching code.

# prompt.txt
You are a bookkeeping assistant. Your job is to read a raw bank‑statement or receipt text and output a JSON array where each element represents ONE financial transaction.

Each transaction must contain the following fields:
- date: ISO‑8601 date string (YYYY‑MM‑DD). If the source only has month+year, use the first day of the month.
- description: short free‑text (max 80 chars) that captures the merchant or purpose.
- amount: number (positive for income, negative for expense) in the currency of the source.
- type: "income" or "expense"
- category: one of the following (feel free to add a new one if you are 100 % sure):
  * Income > Sales
  * Income > Interest
  * Expense > Office Supplies
  * Expense > Travel
  * Expense > Meals & Entertainment
  * Expense > Utilities
  * Expense > Rent
  * Expense > Payroll
  * Expense > Taxes
  * Expense > Miscellaneous

Rules:
1. Do NOT invent transactions that are not present in the text.
2. If a line contains a total or a balance, ignore it.
3. If the amount is ambiguous (e.g., “$1,200” without a sign), infer the sign from surrounding context (e.g., “payment to” → expense, “deposit” → income).
4. Return **only** valid JSON – no extra commentary.

Example input:
01/03/2024 ACME Corp. -1,200.00
03/03/2024   Payroll      2,500.00 03/03/2024 Starbucks -$5.45

Example output:
```json
[
  {"date":"2024-03-01","description":"ACME Corp.","amount":-1200.00,"type":"expense","category":"Expense > Office Supplies"},
  {"date":"2024-03-03","description":"Payroll","amount":2500.00,"type":"income","category":"Income > Payroll"},
  {"date":"2024-03-03","description":"Starbucks","amount":-5.45,"type":"expense","category":"Expense > Meals & Entertainment"}
]
Now process the following raw text:

{{TEXT}}
### 2.5. LangChain Wrapper for the Prompt  

```python
# llm_classifier.py
import json, pathlib, os
from langchain_community.llms import Ollama
from langchain.prompts import PromptTemplate
from langchain.schema import LLMResult
from tqdm import tqdm

# 1️⃣ Load the prompt template once
PROMPT_PATH = pathlib.Path("./prompt.txt")
PROMPT_TEMPLATE = PromptTemplate(
    input_variables=["TEXT"],
    template=PROMPT_PATH.read_text(encoding="utf-8")
)

# 2️⃣ Connect to the local Ollama model (you must have it running)
#    e.g., `ollama run llama3` or `ollama serve` then use the model name.
LLM = Ollama(model="llama3:8b")   # change to phi3:mini if you need a smaller model

def classify_blob(text: str) -> list[dict]:
    """Send a raw OCR blob to the LLM and parse the JSON response."""
    prompt = PROMPT_TEMPLATE.format(TEXT=text)
    raw = LLM.invoke(prompt)   # returns a string
    # The model may add extra whitespace or markdown fences – clean it
    cleaned = raw.strip()
    # Remove possible markdown fences
    if cleaned.startswith("```json"):
        cleaned = cleaned.split("\n", 1)[1]
    if cleaned.endswith("```"):
        cleaned = cleaned.rsplit("```", 1)[0]

    try:
        data = json.loads(cleaned)
        if not isinstance(data, list):
            raise ValueError("Expected a list")
        return data
    except json.JSONDecodeError as exc:
        # Log the raw output for debugging
        raise RuntimeError(f"LLM returned invalid JSON: {exc}\nRAW: {raw}") from exc

def batch_process(text_dir: pathlib.Path, out_dir: pathlib.Path):
    out_dir.mkdir(exist_ok=True)
    for txt_file in tqdm(list(text_dir.iterdir())):
        if txt_file.suffix != ".txt":
            continue
        raw = txt_file.read_text(encoding="utf-8")
        try:
            rows = classify_blob(raw)
            out_path = out_dir / (txt_file.stem + ".json")
            out_path.write_text(json.dumps(rows, indent=2, ensure_ascii=False))
        except Exception as e:
            print(f"❌ {txt_file.name} failed: {e}")

if __name__ == "__main__":
    batch_process(pathlib.Path("./extracted_text"), pathlib.Path("./structured"))
Why Ollama?

Runs locally → zero data leaving your machine.
You can swap the model (phi3:mini, gemma2:9b, llama3:8b) without code changes.
LangChain’s Ollama wrapper handles streaming, temperature, etc.
2.6. Persisting the Structured Data
We’ll use SQLAlchemy with SQLite (file‑based) – perfect for a single‑user bot.

# db.py
import pathlib
from datetime import datetime
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Float,
    Date,
    Enum,
    MetaData,
    Table,
)
from sqlalchemy.orm import declarative_base, Session

BASE_DIR = pathlib.Path("./db")
BASE_DIR.mkdir(exist_ok=True)
engine = create_engine(f"sqlite:///{BASE_DIR / 'bookkeeping.db'}", echo=False, future=True)

Base = declarative_base()

class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(Date, nullable=False, index=True)
    description = Column(String, nullable=False)
    amount = Column(Float, nullable=False)          # positive = income, negative = expense
    type = Column(Enum("income", "expense", name="type_enum"), nullable=False)
    category = Column(String, nullable=False)

    def __repr__(self):
        return f"<Tx {self.date} {self.amount:+.2f} {self.category}>"

def init_db():
    Base.metadata.create_all(engine)

def insert_many(rows: list[dict]):
    """Rows come from the LLM JSON output."""
    with Session(engine) as sess:
        objs = [
            Transaction(
                date=datetime.strptime(r["date"], "%Y-%m-%d").date(),
                description=r["description"],
                amount=r["amount"],
                type=r["type"],
                category=r["category"],
            )
            for r in rows
        ]
        sess.add_all(objs)
        sess.commit()

def query_sql(sql: str):
    """Utility for ad‑hoc queries (used by LangChain tools)."""
    with Session(engine) as sess:
        result = sess.execute(sql)
        return result.fetchall()
Load the JSON files into the DB

# load_to_db.py
import json, pathlib
from db import init_db, insert_many

def load_all(json_dir: pathlib.Path):
    init_db()
    for f in json_dir.iterdir():
        if f.suffix != ".json":
            continue
        rows = json.loads(f.read_text(encoding="utf-8"))
        insert_many(rows)
        print(f"✅ {f.name} → DB")

if __name__ == "__main__":
    load_all(pathlib.Path("./structured"))
2.7. LangChain Agent – Natural‑Language Interface
We’ll expose two tools to the agent:

Tool	What it does
SQLQueryTool	Takes a plain‑English request, converts it to a safe SQL query (via LLM), runs it, returns a pandas DataFrame.
ReportTool	Generates a quick PDF/CSV/markdown summary (e.g., “Q1 profit = $12,340”).
2.7.1. The SQL‑generation tool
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
2.7.2. The Report tool
# tools.py (continued)
import io, base64
from datetime import datetime
import matplotlib.pyplot as plt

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
2.7.3. Assemble the Agent
# agent.py
from langchain_core.messages import HumanMessage
from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain_community.llms import Ollama
from tools import sql_query, generate_report

# 1️⃣ LLM that will orchestrate the tools – we can keep it larger for better reasoning
llm = Ollama(model="llama3:8b", temperature=0.0)

tools = [sql_query, generate_report]

prompt = """You are a bookkeeping assistant. Use the provided tools when needed.
If the user asks for a simple numeric answer (e.g., "total expense March"), call `sql_query`.
If they ask for a summary or a chart, call `generate_report`.
If the request can be answered directly from the DB without a tool, you may also just respond with the data.

Always return the tool's output directly to the user – do NOT wrap it in extra text."""
agent = create_tool_calling_agent(llm, tools, prompt)

executor = AgentExecutor(agent=agent, tools=tools, verbose=True)

def ask_user(question: str):
    """Convenient wrapper for REPL / API."""
    result = executor.invoke({"input": question})
    print(result["output"])

if __name__ == "__main__":
    # Quick demo
    ask_user("What was my total expense for March 2024?")
    ask_user("Give me a report for Q1 2024")
Result – The agent will automatically decide which tool to call, run the SQL or generate the chart, and return a clean markdown table or report that you can paste into Gmail, Slack, or a Streamlit UI.

2.8. Optional: Streamlit Dashboard
# app.py
import streamlit as st
from agent import ask_user
from tools import generate_report, sql_query

st.title("🧾 My Personal Bookkeeping Bot")

tab1, tab2 = st.tabs(["Ask the Bot", "Live Dashboard"])

with tab1:
    user_q = st.text_input("Ask a question about your finances")
    if st.button("Send"):
        with st.spinner("Thinking…"):
            answer = ask_user(user_q)   # prints to console; modify to return string
            st.markdown(answer)

with tab2:
    period = st.selectbox("Report period", ["last month", "Q1 2024", "January 2024"])
    if st.button("Generate"):
        md = generate_report(period)
        st.markdown(md, unsafe_allow_html=True)
Run with streamlit run app.py.

3. End‑to‑End Workflow (What the user experiences)
Email arrives – a bank statement PDF or a receipt image lands in Gmail.
Ingestion script (cron or background thread) pulls the message, saves the attachment under raw_attachments/.
OCR script extracts raw text → extracted_text/.
LLM classifier reads the text, returns a JSON list of transactions → structured/.
DB loader inserts the rows into SQLite (transactions table).
User interaction – via CLI, Streamlit UI, or a simple HTTP endpoint:
“What was my total expense for March 2024?” → sql_query tool → markdown table.
“Give me a profit‑and‑loss report for Q1 2024.” → generate_report → markdown + chart.
“Add a manual expense of $45 for office supplies on 2024‑04‑12.” → you can expose a tiny add_manual tool that inserts a row directly.
All data stays on your machine; the only network traffic is the initial download of the Ollama model (once) and optional Gmail‑API calls.

4. Security & Privacy Checklist
Concern	Mitigation
Credentials in code	Store Gmail user/password or OAuth token in .env; never commit.
Data leakage	Run Ollama locally, no internet calls. Disable any OpenAI or external LLM fallback in production.
Accidental SQL injection	The sql_query tool only allows SELECT statements and validates the prefix.
Backup	Periodically copy db/bookkeeping.db and the raw_attachments/ folder to an encrypted external drive or cloud (e.g., Google Drive with client‑side encryption).
Compliance	For a small business you’re likely fine, but if you ever handle PCI‑sensitive data, consider redacting card numbers in the OCR step (re.sub(r'\d{12,19}', 'XXXX', text)).
Model updates	Pin the Ollama model version (ollama pull llama3:8b@v1.2.0) and keep a copy of the model file in a version‑controlled folder.
5. Testing & Validation
Unit tests for each module (pytest). Example: feed a known receipt text and assert the JSON matches expected fields.
Integration test: run the whole pipeline on a small sample folder (tests/fixtures/) and verify the DB row count.
Prompt sanity check – print the LLM’s raw output for a few tricky PDFs (e.g., multi‑page statements) and manually correct the prompt if the model hallucinates.
Regression guard – store a hash of each PDF’s OCR text; if the hash changes after a model upgrade, re‑run classification and compare row‑counts.
pytest -v
6. Scaling / Future Enhancements
Feature	How to add it
Multi‑user SaaS	Replace SQLite with PostgreSQL, add a user_id column, and use OAuth for each user’s Gmail.
Automatic categorization learning	Store the LLM’s output as training data, fine‑tune a small classifier (e.g., sklearn or sentence‑transformers) for faster inference.
Bank‑API integration	Use Plaid or Yodlee APIs to pull statements directly, bypassing email.
Voice assistant	Wrap the agent in a FastAPI endpoint and connect to a home‑assistant (e.g., Home Assistant or Alexa).
Tax‑ready exports	Add a export_tax_year(year) tool that emits a CSV in the format required by your accountant.
Audit trail	Keep a raw_json column in the DB that stores the original LLM output for each transaction.
Error correction UI	Build a small Streamlit “review” page that lists rows with a confidence score and lets you edit them manually.
7. Full Minimal Repository Layout
bookkeeping-bot/
│
├─ .env                     # Gmail credentials (never commit)
├─ .gitignore
│
├─ raw_attachments/         # <-- PDFs & images from Gmail
├─ extracted_text/          # <-- OCR output
├─ structured/              # <-- LLM‑generated JSON
│
├─ db/
│   └─ bookkeeping.db       # SQLite file
│
├─ prompt.txt               # LLM prompt (editable)
│
├─ gmail_imap.py            # Pull attachments
├─ extract.py               # OCR / PDF parsing
├─ llm_classifier.py        # Call Ollama + parse JSON
├─ load_to_db.py            # Insert into SQLite
├─ db.py                    # SQLAlchemy models + helpers
├─ tools.py                 # LangChain tool definitions
├─ agent.py                 # Agent executor
├─ app.py                   # Streamlit UI (optional)
│
├─ requirements.txt
└─ README.md
8. Quick “One‑click” Run (for a demo)
# 1️⃣ Clone & cd
git clone https://github.com/yourname/bookkeeping-bot.git
cd bookkeeping-bot

# 2️⃣ Install deps (see section 2.1)
pip install -r requirements.txt

# 3️⃣ Start Ollama & pull a model
ollama serve &
ollama pull llama3:8b   # takes a few minutes

# 4️⃣ Set up .env (copy .env.example)
echo "GMAIL_USER=you@gmail.com" >> .env
echo "GMAIL_APP_PASSWORD=xxxxxx" >> .env

# 5️⃣ Pull a few test PDFs into raw_attachments/ (or let Gmail fetch them)

# 6️⃣ Run the pipeline
python gmail_imap.py          # fetches new attachments
python extract.py             # OCR
python llm_classifier.py      # LLM → JSON
python load_to_db.py          # DB insert

# 7️⃣ Talk to the bot
python agent.py               # interactive REPL (modify ask_user to return string)
# or
streamlit run app.py
You now have a fully functional, privacy‑first bookkeeping assistant that lives in your Gmail inbox, reads your statements, classifies every line‑item, and answers natural‑language queries on demand.
