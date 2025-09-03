import os
import re
import json
import time
from copy import deepcopy
from dotenv import load_dotenv
from groq import Groq

# ------------------------------
# Setup
# ------------------------------
load_dotenv()
MODEL_NAME = "llama-3.3-70b-versatile"
client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

# ------------------------------
# Schema (73 fields total)
# ------------------------------
SCHEMA = {
    "Environment": {
        "scope1_tco2e": None,
        "scope2_tco2e": None,
        "scope3_tco2e": None,
        "ghg_total_tco2e": None,
        "ghg_intensity_tco2e_per_revenue": None,
        "energy_consumption_total_mwh": None,
        "energy_from_renewables_mwh": None,
        "renewable_energy_percent": None,
        "water_withdrawal_kl": None,
        "water_consumption_kl": None,
        "water_discharge_kl": None,
        "water_recycled_percent": None,
        "water_intensity_kl_per_unit": None,
        "carbon_emissions": {
            "baseline_year": None,
            "target_year": None,
            "target_reduction_percent": None,
            "achieved_reduction_percent": None,
        },
        "water_consumption_reduction": {
            "baseline_year": None,
            "target_year": None,
            "target_reduction_percent": None,
            "achieved_reduction_percent": None,
        },
        "waste_hazardous_generated_tonnes": None,
        "waste_hazardous_recycled_percent": None,
        "waste_hazardous_disposed_percent": None,
        "waste_non_hazardous_generated_tonnes": None,
        "waste_non_hazardous_recycled_percent": None,
        "waste_co_processed_percent": None,
        "nox_tonnes": None,
        "sox_tonnes": None,
        "pm_tonnes": None,
        "effluent_treated_percent": None,
        "sites_in_protected_areas_count": None,
    },
    "Social": {
        "total_employees": None,
        "permanent_employees": None,
        "contract_workers": None,
        "male_percent": None,
        "female_percent": None,
        "women_in_board_percent": None,
        "women_in_senior_mgmt_percent": None,
        "pwd_employees_percent": None,
        "new_hires_count": None,
        "new_hires_female_percent": None,
        "attrition_rate_percent": None,
        "attrition_rate_female_percent": None,
        "training_hours_total": None,
        "training_hours_per_employee": None,
        "training_coverage_percent": None,
        "fatalities_employees_count": None,
        "fatalities_contractors_count": None,
        "ltifr_employees": None,
        "trir_employees": None,
        "lost_days_count": None,
        "min_wage_coverage_percent": None,
        "avg_salary_ratio_male_to_female": None,
        "parental_leave_return_rate_percent": None,
        "csr_spend_million_inr": None,
        "csr_beneficiaries_count": None,
        "community_investment_percent_of_profit": None,
    },
    "Governance": {
        "board_size_count": None,
        "independent_directors_count": None,
        "independent_directors_percent": None,
        "women_directors_count": None,
        "women_directors_percent": None,
        "esg_board_committee_exists": None,
        "audit_committee_exists": None,
        "risk_committee_exists": None,
        "board_meetings_count": None,
        "whistleblower_complaints_filed": None,
        "whistleblower_complaints_pending": None,
        "whistleblower_complaints_resolved": None,
        "anti_corruption_training_coverage_percent": None,
        "data_privacy_breaches_count": None,
        "regulatory_penalties_count": None,
        "regulatory_penalties_amount_in_inr": None,
        "political_contributions_in_inr": None,
        "standards_and_certifications": [],
    },
}

# ------------------------------
# Utilities
# ------------------------------
def chunk_text(text, max_chars=6000):
    """Split text into safe chunks for LLaMA (avoid 413 error)."""
    return [text[i:i+max_chars] for i in range(0, len(text), max_chars)]

def deep_merge(base, update):
    for k, v in update.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            base[k] = deep_merge(base[k], v)
        else:
            if v not in (None, "", []):  # only overwrite if value found
                base[k] = v
    return base

def postprocess_numbers(data):
    """Convert % strings, yes/no, and numbers with commas into clean numbers."""
    if isinstance(data, dict):
        return {k: postprocess_numbers(v) for k, v in data.items()}
    if isinstance(data, list):
        return [postprocess_numbers(x) for x in data]
    if isinstance(data, str):
        v = data.strip().lower()
        if v in {"yes", "true"}: return 1
        if v in {"no", "false"}: return 0
        v = v.replace(",", "").replace("%", "")
        try:
            num = float(v)
            return int(num) if num.is_integer() else num
        except:
            return data
    return data

NUMERIC_RE = re.compile(r"^-?\d+(\.\d+)?$")

def sanitize_json(data, schema):
    """Enforce numeric-or-null values strictly according to schema."""
    if isinstance(data, dict) and isinstance(schema, dict):
        cleaned = {}
        for k, v in schema.items():
            if k in data:
                cleaned[k] = sanitize_json(data[k], v)
            else:
                cleaned[k] = None
        return cleaned

    if isinstance(data, list):
        return [sanitize_json(x, schema[0] if schema else None) for x in data]

    if data is None:
        return None

    if isinstance(data, (int, float)):
        return data

    if isinstance(data, str):
        val = data.strip().replace(",", "").replace("%", "")
        if NUMERIC_RE.match(val):
            try:
                return float(val) if "." in val else int(val)
            except:
                return None
        return None
    return None


SECTION_SYSTEM = (
    "You are an ESG/BRSR data extractor. "
    "Output ONLY strict JSON. "
    "All values must be numbers or null. "
    "Never output formulas, percentages with % signs, or explanations. "
    "If unsure, always output null."
)

def extract_section_json(section_name: str, section_text: str, sub_schema: dict) -> dict:
    def fmt_schema(d: dict, indent: int = 2) -> str:
        lines = ["{"]
        for k, v in d.items():
            pad = " " * indent
            if isinstance(v, dict):
                lines.append(f'{pad}"{k}": {fmt_schema(v, indent+2)}')
            elif isinstance(v, list):
                lines.append(f'{pad}"{k}": [number or null]')
            else:
                lines.append(f'{pad}"{k}": number or null')
        lines.append("}")
        return "\n".join(lines)

    schema_text = fmt_schema(sub_schema)

    prompt = (
        f"Extract ONLY numeric ESG/BRSR values for the {section_name} pillar.\n"
        f"Schema to follow:\n{schema_text}\n\n"
        f"Rules:\n"
        f"- JSON only, no markdown.\n"
        f"- Numbers (int/float) or null only.\n"
        f"- Do not output text or formulas.\n\n"
        f"Text:\n{section_text}"
    )

    resp = client.chat.completions.create(
        model=MODEL_NAME,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SECTION_SYSTEM},
            {"role": "user", "content": prompt},
        ],
        temperature=0,
        max_tokens=1500,
    )

    raw = resp.choices[0].message.content
    try:
        parsed = json.loads(raw)
        return sanitize_json(parsed, sub_schema)
    except:
        return deepcopy(sub_schema)

# ------------------------------
# LLM Call with retry
# ------------------------------
def call_llm(prompt):
    while True:
        try:
            resp = client.chat.completions.create(
                model=MODEL_NAME,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": "You are an ESG/BRSR data extractor. Output strict JSON only."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0,
                max_tokens=1200,
            )
            return json.loads(resp.choices[0].message.content)
        except Exception as e:
            if "rate_limit_exceeded" in str(e).lower():
                print("⚠️ Rate limit hit. Waiting 60s...")
                time.sleep(60)
                continue
            else:
                print("⚠️ LLM error:", e)
                return {}

def split_into_esg_blocks(text: str):
    """Roughly split text into Environment, Social, Governance sections."""
    sections = {"Environment": "", "Social": "", "Governance": ""}
    markers = {
        "Environment": ["environment", "climate", "emission", "energy", "waste", "water"],
        "Social": ["social", "employees", "labour", "workers", "training", "diversity", "csr", "community"],
        "Governance": ["governance", "board", "audit", "risk", "whistleblower", "ethics", "compliance"]
    }

    lower = text.lower()
    for section, keys in markers.items():
        for k in keys:
            idx = lower.find(k)
            if idx != -1:
                # Take ~10k chars from the first match onwards (safe slice)
                sections[section] = text[idx: idx + 10000]
                break
    return sections

# ------------------------------
# Extraction
# ------------------------------
def extract_brsr(text):
    result = deepcopy(SCHEMA)
    esg_blocks = split_into_esg_blocks(text)

    for section in ["Environment", "Social", "Governance"]:
        print(f"   🔹 Extracting {section}")
        section_result = deepcopy(SCHEMA[section])

        # Work only on that pillar’s block, not the full text
        block = esg_blocks.get(section, "")
        if not block:
            print(f"⚠️ No block found for {section}, filling with nulls.")
            result[section] = section_result
            continue

        # Break into safe chunks (<6000 tokens, ~2200 chars)
        chunks = chunk_text(block, max_chars=2200)
        for i, chunk in enumerate(chunks):
            print(f"      ➡️ {section} chunk {i+1}/{len(chunks)}")
            try:
                chunk_result = extract_section_json(section, chunk, SCHEMA[section])
                section_result = deep_merge(section_result, chunk_result)
            except Exception as e:
                print(f"⚠️ Error in {section} chunk {i+1}: {e}")

        result[section] = section_result

    # Postprocess numbers
    result = postprocess_numbers(result)

    # Coverage stats
    s = json.dumps(result)
    nulls = s.count(": null")
    total = s.count(":")
    print(f"   ✅ Coverage: {total-nulls}/{total} fields filled ({100*(total-nulls)/total:.1f}%)")

    return result

# ------------------------------
# Main (single file at a time)
# ------------------------------
def extract_brsr_from_file(path):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    company = os.path.splitext(os.path.basename(path))[0]
    print(f"\n➡️ Processing {company}")
    data = extract_brsr(text)

    os.makedirs("extracted3", exist_ok=True)
    out_path = os.path.join("extracted3", f"{company}_metrics.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

    print(f"   💾 Saved {out_path}")

# Example usage:
extract_brsr_from_file("cleaned_input_txt/CIPLA_2024-25_ESG.txt")
