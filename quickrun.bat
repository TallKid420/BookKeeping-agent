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