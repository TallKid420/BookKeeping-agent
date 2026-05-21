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