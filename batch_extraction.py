import os
import re
import json
import time
from pathlib import Path
from groq import Groq
from dotenv import load_dotenv
import pandas as pd

# Load environment variables
load_dotenv()

# Configuration
INPUT_DIR = "cleaned_input_txt"  # Directory with cleaned BRSR files
OUTPUT_DIR = "extracted"  # Directory for output JSONs
MODEL_NAME = "llama-3.3-70b-versatile"
MAX_TOKENS = 4096  # Safe for JSON outputs (max 8000)
TEMPERATURE = 0
MAX_RETRIES = 5  # Increased for robustness
RETRY_DELAY = 60  # Increased to 60s for TPM recovery
CHUNK_SIZE = 10000  # ~2,500 tokens to reduce TPM usage
TPM_LIMIT = 6000  # Estimated TPM for free tier
REQUEST_DELAY = 20  # Delay for ~3,000 tokens (2,000 input + 1,000 output)

# Initialize Groq client
client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

# System message (loaded from artifact or defined inline)
SYSTEM_MESSAGE = """
You are an ESG analyst tasked with extracting numerical metrics from a Business Responsibility & Sustainability Report (BRSR) for FY 2024-25, following SEBI’s framework. Your task is to identify and extract all numerical values (e.g., counts, percentages, monetary values in ₹ crores, emissions in tCO₂e, energy in Joules, water in kilolitres) from the provided text, ensuring accuracy and including units. Return results in a valid JSON object with the following structure:

1. A key for the section/principle name (e.g., "Section_A", "Principle_1").
2. Sub-keys:
   - `general_metrics`: For Section A or non-indicator metrics (e.g., turnover, employee counts).
   - `essential_indicators`: For metrics like GHG emissions, POSH complaints.
   - `leadership_indicators`: For metrics like net-zero commitments, training programs.
3. For each metric, include:
   - `value`: The numerical value (or "Not reported" if missing).
   - `unit`: The exact unit as stated (e.g., ₹ crores, tCO₂e, %).
   - `context`: A brief description of the metric (e.g., "Scope 1 emissions").
4. Do not infer or extrapolate values beyond the text. Ensure JSON is valid and includes exact units as stated.

Example output for a section:
```json
{
  "Section_A": {
    "general_metrics": [
      {"value": 19044.85, "unit": "₹ crores", "context": "Total turnover"},
      {"value": 27937, "unit": "count", "context": "Total employees"}
    ],
    "essential_indicators": [
      {"value": "Not reported", "unit": "N/A", "context": "CSR spend"}
    ],
    "leadership_indicators": []
  }
}
```
"""

# User prompt template
USER_PROMPT_TEMPLATE = """
Extract numerical metrics from the following BRSR text for FY 2024-25, adhering to the SEBI BRSR structure (Section A: General Disclosures, Principles 1–9). Return a JSON object as specified in the system prompt.

Text:
{{section_text}}
"""


def estimate_tokens(text):
    """Estimate token count (rough: 4 chars ≈ 1 token)."""
    return len(text) // 4 + len(text) % 4


def merge_section_metrics(chunks_data):
    """Merge metrics from chunked sections into a single section."""
    if not chunks_data:
        return {}

    merged = {"general_metrics": [], "essential_indicators": [], "leadership_indicators": []}
    section_name = chunks_data[0]["section_name"].split("_chunk_")[0]

    for chunk_data in chunks_data:
        data = chunk_data["data"]
        for key in merged:
            if key in data:
                merged[key].extend(data[key])

    # Remove duplicates while preserving order
    for key in merged:
        seen = set()
        unique_metrics = []
        for metric in merged[key]:
            metric_tuple = (metric["value"], metric["unit"], metric["context"])
            if metric_tuple not in seen:
                seen.add(metric_tuple)
                unique_metrics.append(metric)
        merged[key] = unique_metrics

    return {section_name: merged}


def split_file_into_sections(file_path):
    """Split a BRSR file into sections (Section A, Principles 1–9)."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            text = f.read()

        # Split by sections and principles using regex
        sections = []
        section_matches = re.split(r'(SECTION A|PRINCIPLE \d+)', text, flags=re.IGNORECASE)

        for i in range(1, len(section_matches), 2):
            section_name = section_matches[i].replace('SECTION A', 'Section_A').replace('PRINCIPLE ', 'Principle_')
            section_text = section_matches[i] + '\n' + section_matches[i + 1]
            # Chunk text to ~10,000 characters (~2,500 tokens)
            if len(section_text) > CHUNK_SIZE:
                chunks = [section_text[i:i + CHUNK_SIZE] for i in range(0, len(section_text), CHUNK_SIZE)]
                for j, chunk in enumerate(chunks):
                    sections.append({
                        'section_name': f"{section_name}_chunk_{j + 1}",
                        'text': chunk.strip(),
                        'estimated_tokens': estimate_tokens(chunk)
                    })
            else:
                sections.append({
                    'section_name': section_name,
                    'text': section_text.strip(),
                    'estimated_tokens': estimate_tokens(section_text)
                })
        return sections
    except Exception as e:
        print(f"Error splitting file {file_path}: {e}")
        return []


def extract_brsr_metrics(client, section_name, section_text, filename, estimated_tokens):
    """Extract numerical values from a section using Groq API."""
    for attempt in range(MAX_RETRIES):
        try:
            prompt = USER_PROMPT_TEMPLATE.replace('{{section_text}}', section_text)
            resp = client.chat.completions.create(
                model=MODEL_NAME,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": SYSTEM_MESSAGE},
                    {"role": "user", "content": prompt}
                ],
                temperature=TEMPERATURE,
                max_tokens=MAX_TOKENS
            )
            data = json.loads(resp.choices[0].message.content)
            total_tokens = getattr(resp, 'usage', None) and resp.usage.total_tokens or estimated_tokens
            print(f"Tokens used for {filename}, section {section_name}: {total_tokens}")
            return {section_name: data.get(section_name, {}), "data": data.get(section_name, {})}, total_tokens
        except Exception as e:
            if "rate limit" in str(e).lower() or "413" in str(e):
                print(f"Rate limit hit for {filename}, section {section_name}. Retrying {attempt + 1}/{MAX_RETRIES}...")
                time.sleep(RETRY_DELAY)
            else:
                print(f"Error extracting from {filename}, section {section_name}: {e}")
                return {section_name: {"error": str(e)}, "data": {}}, 0
    print(f"Failed to extract from {filename}, section {section_name} after {MAX_RETRIES} attempts.")
    return {section_name: {"error": "Max retries exceeded"}, "data": {}}, 0


def batch_process_files(client, input_dir, output_dir):
    """Process all BRSR files in batch and extract numerical values."""
    Path(output_dir).mkdir(exist_ok=True)
    all_results = {}
    metadata = []

    # List all cleaned BRSR files
    files = [f for f in os.listdir(input_dir) if f.endswith('.txt')]

    for file in files:
        company_name = file.replace('cleaned_', '').replace('_2024-25_ESG.txt', '')
        file_path = os.path.join(input_dir, file)
        output_path = os.path.join(output_dir, f"{company_name}_metrics.json")

        # Split file into sections
        sections = split_file_into_sections(file_path)
        if not sections:
            print(f"No sections found in {file}")
            continue

        # Extract numerical values for each section
        company_results = {}
        total_tokens_used = 0
        section_chunks = {}

        for section in sections:
            section_name = section['section_name']
            base_section_name = section_name.split("_chunk_")[0]
            section_text = section['text']
            estimated_tokens = section['estimated_tokens']
            result, tokens_used = extract_brsr_metrics(client, section_name, section_text, file, estimated_tokens)
            total_tokens_used += tokens_used

            # Group chunks by base section name
            if base_section_name not in section_chunks:
                section_chunks[base_section_name] = []
            section_chunks[base_section_name].append({"section_name": section_name, "data": result[section_name]})

            time.sleep(REQUEST_DELAY)  # Delay to avoid TPM limit

        # Merge chunks for each section
        for base_section_name, chunks in section_chunks.items():
            merged_data = merge_section_metrics(chunks)
            company_results.update(merged_data)

        # Save company results
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(company_results, f, indent=4)

        # Add to consolidated results
        all_results[company_name] = company_results

        # Update metadata
        metadata.append({
            'company_name': company_name,
            'input_file': file_path,
            'output_file': output_path,
            'sections_processed': len(section_chunks),
            'total_tokens_used': total_tokens_used
        })
        print(f"✅ Extracted metrics for {company_name} saved to {output_path}")
        time.sleep(60)  # Wait 60s between files to reset TPM

    # Save consolidated results
    consolidated_path = os.path.join(output_dir, 'consolidated_metrics.json')
    with open(consolidated_path, 'w', encoding='utf-8') as f:
        json.dump(all_results, f, indent=4)

    # Save metadata
    metadata_path = os.path.join(output_dir, 'brsr_metadata.csv')
    pd.DataFrame(metadata).to_csv(metadata_path, index=False)

    print(f"✅ Consolidated results saved to {consolidated_path}")
    print(f"✅ Metadata saved to {metadata_path}")
    return all_results, metadata


def main():
    """Main function to execute batch extraction."""
    if not os.environ.get("GROQ_API_KEY"):
        print("Error: GROQ_API_KEY environment variable not set")
        return

    try:
        results, metadata = batch_process_files(client, INPUT_DIR, OUTPUT_DIR)
        print("Extraction complete. Metadata:")
        print(pd.DataFrame(metadata))
    except Exception as e:
        print(f"Error in batch processing: {e}")


if __name__ == "__main__":
    main()