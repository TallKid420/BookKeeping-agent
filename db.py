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