import os
import re
import csv

# --------------------------
# Config
# --------------------------

RAW_DIR = "cleaned_input_txt"   # input folder with cleaned .txt reports
OUT_DIR = "csv_output"
os.makedirs(OUT_DIR, exist_ok=True)

# Regex to detect sections (A, B, C…)
SECTION_RE = re.compile(r"(SECTION\s+[A-Z][\:\-\s]+[^\n]+)", re.IGNORECASE)

# Regex to capture Q&A: "1. ..." or "20(a) ..." etc.
QA_RE = re.compile(r"^(\d+[a-zA-Z\)]*)[\.\)]\s*(.*)", re.MULTILINE)

# Principle mapping dictionary (expandable)
PRINCIPLE_MAP = {
    "employee": "P3",
    "worker": "P3",
    "labour": "P3",
    "human rights": "P5",
    "csr": "P8",
    "community": "P8",
    "sustainability": "P6",
    "emission": "P6",
    "energy": "P6",
    "water": "P6",
    "waste": "P6",
    "product": "P2",
    "supply chain": "P2",
    "ethics": "P1",
    "whistleblower": "P1",
    "board": "P1",
    "governance": "P1",
    "customer": "P9",
    "consumer": "P9",
}

def guess_principle(question: str, section: str) -> str:
    """Guess the Principle number based on keywords in question/section."""
    text = (question + " " + section).lower()
    for kw, principle in PRINCIPLE_MAP.items():
        if kw in text:
            return principle
    return "Unmapped"

# --------------------------
# Main extractor
# --------------------------

def process_file(path: str):
    company = os.path.splitext(os.path.basename(path))[0]
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    rows = []
    sections = SECTION_RE.split(text)

    current_section = "General"
    for part in sections:
        part = part.strip()
        if not part:
            continue
        if part.lower().startswith("section"):
            current_section = part
            continue

        # Extract Q&A inside this section
        for match in QA_RE.finditer(part):
            q_no = match.group(1).strip()
            rest = match.group(2).strip()

            # Try to split question vs answer at the first ":" or " - "
            if ":" in rest:
                q, a = rest.split(":", 1)
            elif " - " in rest:
                q, a = rest.split(" - ", 1)
            else:
                q, a = rest, ""

            q = q.strip()
            a = a.strip()

            principle = guess_principle(q, current_section)

            rows.append([company, current_section, principle, q_no, q, a])

    return rows


def main():
    all_rows = []
    for fname in os.listdir(RAW_DIR):
        if not fname.lower().endswith(".txt"):
            continue
        path = os.path.join(RAW_DIR, fname)
        print(f"➡️ Processing {fname} ...")
        rows = process_file(path)
        all_rows.extend(rows)

        out_csv = os.path.join(OUT_DIR, fname.replace(".txt", ".csv"))
        with open(out_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Company", "Section", "Principle", "Question_No", "Question", "Answer"])
            writer.writerows(rows)
        print(f"✅ Saved {out_csv} ({len(rows)} rows)")

    '''# Optionally save all combined
    combined_csv = os.path.join(OUT_DIR, "all_reports.csv")
    with open(combined_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Company", "Section", "Principle", "Question_No", "Question", "Answer"])
        writer.writerows(all_rows)
    print(f"\n📊 Combined CSV saved: {combined_csv} ({len(all_rows)} rows)")'''


if __name__ == "__main__":
    main()
