import os
import re

def clean_brsr_text(raw_text: str) -> str:
    """Cleans raw BRSR text while keeping structure useful for ESG extraction."""
    text = raw_text

    # Remove multiple spaces/newlines
    text = re.sub(r"\s+", " ", text)

    # Remove headers/footers
    text = re.sub(r"(Statutory Reports\s+Corporate Overview.*?Business Responsibility and Sustainability Report\s+\d+)", " ", text, flags=re.IGNORECASE)

    # Fix broken words split across lines
    text = re.sub(r"(\w+)\s*-\s+(\w+)", r"\1\2", text)

    # Normalize symbols
    text = text.replace("`", "₹").replace(" %", "%")

    # Remove stray bullets/artifacts
    text = re.sub(r"[•▪■♦]", " ", text)
    text = re.sub(r"\s*\|\s*", " ", text)

    # Collapse spaces
    text = re.sub(r"\s+", " ", text).strip()

    return text


def split_into_esg_blocks(text: str):
    """Split cleaned text into Environment, Social, Governance blocks."""
    sections = {"Environment": "", "Social": "", "Governance": ""}

    # Normalize keywords for regex splitting
    patterns = {
        "Environment": r"(?:environment|ecological|climate|emission|energy|waste|water)",
        "Social": r"(?:social|employees|labour|workers|training|diversity|csr|community)",
        "Governance": r"(?:governance|board|audit|risk|whistleblower|ethics|compliance)"
    }

    lower_text = text.lower()

    for section, pattern in patterns.items():
        match = re.search(pattern, lower_text)
        if match:
            start = match.start()
            # Take block until next section or end
            next_starts = [re.search(p, lower_text[start+1:]) for p in patterns.values()]
            next_starts = [m.start()+start+1 for m in next_starts if m]
            end = min(next_starts) if next_starts else len(text)
            sections[section] = text[start:end]

    return sections


if __name__ == "__main__":
    input_file = "raw_input_txt/CIPLA_2024-25_ESG.txt"
    output_file = "cleaned_input_txt/CIPLA_2024-25_ESG.txt"

    with open(input_file, "r", encoding="utf-8") as f:
        raw_text = f.read()

    cleaned = clean_brsr_text(raw_text)
    sections = split_into_esg_blocks(cleaned)

    os.makedirs("cleaned_input_txt", exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(cleaned)

    # Save ESG blocks separately (optional, for model input)
    for sec, txt in sections.items():
        sec_path = f"cleaned_input_txt/CIPLA_{sec}.txt"
        with open(sec_path, "w", encoding="utf-8") as f:
            f.write(txt)

    print(f"✅ Cleaned {input_file} -> {output_file}")
    print(f"🔹 ESG Blocks saved separately for Environment, Social, Governance")
