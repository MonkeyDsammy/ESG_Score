import os
import re
import csv

# -------------------------
# Config
# -------------------------
INPUT_FOLDER = "cleaned_input_txt"
OUTPUT_FOLDER = "csv_output"
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

# Principle keyword mapping (expandable)
PRINCIPLE_MAP = {
    "ethics": "P1",
    "governance": "P1",
    "regulatory": "P1",
    "supply chain": "P2",
    "supplier": "P2",
    "product responsibility": "P2",
    "employee": "P3",
    "labour": "P3",
    "wage": "P3",
    "safety": "P3",
    "training": "P3",
    "customer": "P4",
    "stakeholder": "P4",
    "human rights": "P5",
    "diversity": "P5",
    "inclusion": "P5",
    "environment": "P6",
    "emission": "P6",
    "ghg": "P6",
    "greenhouse": "P6",
    "air emission": "P6",
    "waste": "P6",
    "water": "P6",
    "energy": "P6",
    "policy": "P7",
    "advocacy": "P7",
    "public": "P7",
    "csr": "P8",
    "community": "P8",
    "development": "P8",
    "customer grievance": "P9",
    "data privacy": "P9",
    "consumer": "P9",
}

# -------------------------
# Helpers
# -------------------------
def guess_principle(question: str) -> str:
    qlow = question.lower()
    for kw, p in PRINCIPLE_MAP.items():
        if kw in qlow:
            return p
    return "Unmapped"

def clean_answer(val: str):
    """Convert answers into clean numeric/boolean where possible"""
    v = val.strip()
    if not v:
        return ""
    low = v.lower()
    if low in {"yes", "y", "true"}:
        return 1
    if low in {"no", "n", "false"}:
        return 0
    v = v.replace(",", "").replace("%", "")
    # Try numeric
    try:
        if "." in v:
            return float(v)
        return int(v)
    except Exception:
        return val

def split_sections(text: str):
    """Split text into sections using Q&A style patterns"""
    # Matches "Q1.", "1.", etc.
    pattern = re.compile(r"(?:^|\n)(Q?\d+[\.\)])", re.IGNORECASE)
    parts = pattern.split(text)
    results = []
    section = "General"
    for i in range(1, len(parts), 2):
        qnum = parts[i].strip()
        content = parts[i + 1] if i + 1 < len(parts) else ""
        # Split into question and answer heuristically
        qa_split = re.split(r"[:\-]\s*", content, maxsplit=1)
        question = qa_split[0].strip()
        answer = qa_split[1].strip() if len(qa_split) > 1 else ""
        results.append((section, qnum, question, answer))
    return results

# -------------------------
# Main
# -------------------------
def process_file(path: str, company: str, writer: csv.writer):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    sections = split_sections(text)
    for section, qnum, q, a in sections:
        principle = guess_principle(q)
        a_clean = clean_answer(a)
        writer.writerow([company, section, principle, qnum, q, a, a_clean])

def main():
    out_path = os.path.join(OUTPUT_FOLDER, "brsr_extracted.csv")
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["Company", "Section", "Principle", "Question_No", "Question", "Answer", "Answer_Clean"]
        )
        for fname in os.listdir(INPUT_FOLDER):
            if not fname.endswith(".txt"):
                continue
            company = os.path.splitext(fname)[0]
            path = os.path.join(INPUT_FOLDER, fname)
            print(f"➡️ Processing {company} ...")
            process_file(path, company, writer)
    print(f"\n✅ CSV saved to {out_path}")

if __name__ == "__main__":
    main()
