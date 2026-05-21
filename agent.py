# agent.py
from langchain_core.messages import HumanMessage
from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain_ollama import *
from tools import sql_query, generate_report

# 1️⃣ LLM that will orchestrate the tools – we can keep it larger for better reasoning
llm = ChatOllama(model="llama3:8b", temperature=0.0)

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