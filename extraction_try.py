"""
Section-wise BRSR extractor (Groq + LLaMA) – robust JSON with numeric fields
Optimized for rate limits + resume mode + logging.

What this script does
---------------------
1) Loads every cleaned .txt file from cleaned_input/
2) Builds targeted section contexts (Environment / Social / Governance + smart keyword windows)
3) Calls Groq LLaMA per section with STRICT JSON output
4) Merges the section JSONs into one complete schema per company
5) Re-tries once for only the missing fields using a compact prompt
6) Saves to extracted/<Company>_metrics.json
7) Skips files already processed (resume mode) and writes extraction_log.txt

Setup
-----
- pip install groq python-dotenv
- Create .env with: GROQ_API_KEY=your_key
- Put cleaned reports in cleaned_input/

Notes
-----
- The schema below covers a broad, practical set of BRSR numeric indicators commonly reported.
- You can extend SCHEMA["Environment"/"Social"/"Governance"] safely; the prompts pick it up automatically.
- The script avoids depending on line breaks; it uses regex anchors and keyword windows.
"""
from __future__ import annotations
import os
import re
import json
import time
import random
from copy import deepcopy
from typing import Dict, Any, List, Optional
from dotenv import load_dotenv
from groq import Groq

# Try to import the SDK's specific RateLimitError across versions
try:
    from groq._exceptions import RateLimitError  # current versions
except ImportError:
    try:
        from groq import RateLimitError  # fallback (older builds)
    except Exception:
        class RateLimitError(Exception):
            """Fallback RateLimitError"""
            pass

# ------------------------------
# Config: model + tokens + folders
# ------------------------------
load_dotenv()
MODEL_NAME = os.environ.get("GROQ_MODEL", "meta-llama/llama-4-maverick-17b-128e-instruct")
INPUT_FOLDER = os.environ.get("BRSR_INPUT_DIR", "cleaned_input_txt")
OUTPUT_FOLDER = os.environ.get("BRSR_OUTPUT_DIR", "extracted")
LOG_FILE = os.environ.get("BRSR_LOG_FILE", "extraction_log.txt")

# Token/Context tuning to reduce quota usage
MAX_TOKENS_SECTION = int(os.environ.get("MAX_TOKENS_SECTION", "700"))
MAX_TOKENS_RETRY = int(os.environ.get("MAX_TOKENS_RETRY", "550"))
WINDOW_SIZE = int(os.environ.get("WINDOW_SIZE", "250"))
MAX_CHARS = int(os.environ.get("MAX_CHARS", "6000"))

client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

# ------------------------------
# Core BRSR-style schema (expand as needed)
# ------------------------------
SCHEMA: Dict[str, Any] = {
    "Environment": {
        # Emissions
        "scope1_tco2e": None,
        "scope2_tco2e": None,
        "scope3_tco2e": None,
        "ghg_total_tco2e": None,
        "ghg_intensity_tco2e_per_revenue": None,
        # Energy
        "energy_consumption_total_mwh": None,
        "energy_from_renewables_mwh": None,
        "renewable_energy_percent": None,
        # Water
        "water_withdrawal_kl": None,
        "water_consumption_kl": None,
        "water_discharge_kl": None,
        "water_recycled_percent": None,
        "water_intensity_kl_per_unit": None,
        # Targets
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
        # Waste
        "waste_hazardous_generated_tonnes": None,
        "waste_hazardous_recycled_percent": None,
        "waste_hazardous_disposed_percent": None,
        "waste_non_hazardous_generated_tonnes": None,
        "waste_non_hazardous_recycled_percent": None,
        "waste_co_processed_percent": None,
        # Air emissions (optional but common)
        "nox_tonnes": None,
        "sox_tonnes": None,
        "pm_tonnes": None,
        # Effluent, ETP
        "effluent_treated_percent": None,
        # Biodiversity
        "sites_in_protected_areas_count": None,
    },
    "Social": {
        # Workforce
        "total_employees": None,
        "permanent_employees": None,
        "contract_workers": None,
        "male_percent": None,
        "female_percent": None,
        "women_in_board_percent": None,
        "women_in_senior_mgmt_percent": None,
        "pwd_employees_percent": None,
        # Hiring & Attrition
        "new_hires_count": None,
        "new_hires_female_percent": None,
        "attrition_rate_percent": None,
        "attrition_rate_female_percent": None,
        # Training & Safety
        "training_hours_total": None,
        "training_hours_per_employee": None,
        "training_coverage_percent": None,
        "fatalities_employees_count": None,
        "fatalities_contractors_count": None,
        "ltifr_employees": None,
        "trir_employees": None,
        "lost_days_count": None,
        # Pay & Benefits
        "min_wage_coverage_percent": None,
        "avg_salary_ratio_male_to_female": None,
        "parental_leave_return_rate_percent": None,
        # CSR
        "csr_spend_million_inr": None,
        "csr_beneficiaries_count": None,
        "community_investment_percent_of_profit": None,
    },
    "Governance": {
        # Board
        "board_size_count": None,
        "independent_directors_count": None,
        "independent_directors_percent": None,
        "women_directors_count": None,
        "women_directors_percent": None,
        "esg_board_committee_exists": None,  # 1/0
        "audit_committee_exists": None,      # 1/0
        "risk_committee_exists": None,       # 1/0
        "board_meetings_count": None,
        # Ethics & Compliance
        "whistleblower_complaints_filed": None,
        "whistleblower_complaints_pending": None,
        "whistleblower_complaints_resolved": None,
        "anti_corruption_training_coverage_percent": None,
        "data_privacy_breaches_count": None,
        "regulatory_penalties_count": None,
        "regulatory_penalties_amount_in_inr": None,
        "political_contributions_in_inr": None,
        # Certifications / Standards
        "standards_and_certifications": [],
    },
}

# Keywords used to build targeted contexts per pillar
PILLAR_KEYWORDS = {
    "Environment": [
        "environment", "emission", "ghg", "scope 1", "scope1", "scope 2", "scope2", "scope 3", "scope3",
        "tco2e", "co2e", "energy", "electricity", "mwh", "gj", "renewable", "water", "kl",
        "effluent", "waste", "hazardous", "non-hazardous", "coprocessed", "co-processed", "recycle",
        "nox", "sox", "pm", "biodiversity", "protected areas"
    ],
    "Social": [
        "social", "employee", "workforce", "gender", "women", "board", "hiring", "new hires", "attrition",
        "training", "safety", "fatality", "ltifr", "trir", "lost days", "minimum wage", "parental",
        "csr", "beneficiaries", "community"
    ],
    "Governance": [
        "governance", "board", "independent", "committee", "audit", "risk", "esg", "whistleblower",
        "anti-corruption", "privacy", "data breach", "penalt", "fine", "political contribution", "iso",
        "certification", "standards"
    ],
}

# ------------------------------
# Utilities
# ------------------------------

def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()

def smart_windows(text: str, keywords: List[str], window: int = WINDOW_SIZE, max_chars: int = MAX_CHARS) -> str:
    """Collect several context windows around keyword hits to keep prompts focused."""
    text_low = text.lower()
    hits: List[int] = []
    for kw in keywords:
        start = 0
        kw_low = kw.lower()
        while True:
            idx = text_low.find(kw_low, start)
            if idx == -1:
                break
            hits.append(idx)
            start = idx + len(kw_low)
    if not hits:
        return text[:max_chars]
    hits = sorted(set(hits))
    chunks: List[str] = []
    # fewer windows to save tokens
    for idx in hits[:40]:
        s = max(0, idx - window)
        e = min(len(text), idx + window)
        chunks.append(text[s:e])
    joined = " ... ".join(chunks)
    return joined[:max_chars]

def deep_merge(base: Dict[str, Any], update: Dict[str, Any]) -> Dict[str, Any]:
    for k, v in update.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            base[k] = deep_merge(base[k], v)
        else:
            base[k] = v
    return base

NUM_RE = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")

def to_number(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return val
    if isinstance(val, str):
        v = val.strip()
        # Map booleans/yes-no to 1/0
        if v.lower() in {"yes", "y", "true"}:
            return 1
        if v.lower() in {"no", "n", "false"}:
            return 0
        v = v.replace(",", "").replace("%", "")
        m = NUM_RE.search(v)
        if m:
            try:
                num = float(m.group())
                return int(num) if num.is_integer() else num
            except Exception:
                return None
    return val

def postprocess_numbers(data: Any) -> Any:
    if isinstance(data, dict):
        return {k: postprocess_numbers(v) for k, v in data.items()}
    if isinstance(data, list):
        return [postprocess_numbers(x) for x in data]
    return to_number(data)

def count_nulls(d: Dict[str, Any]) -> int:
    return json.dumps(d).count(": null")

# ------------------------------
# Rate-limit safe API call
# ------------------------------

def safe_chat_completion(**kwargs):
    retries = 5
    base_backoff = 15  # seconds
    for i in range(retries):
        try:
            return client.chat.completions.create(**kwargs)
        except RateLimitError as e:
            wait_time = base_backoff * (2 ** i) + random.uniform(0, 3)
            print(f"⚠️ Rate limit hit, retrying in {wait_time:.1f}s ...")
            time.sleep(wait_time)
        except Exception as e:
            # Non-rate-limit errors: bubble up immediately
            raise
    raise RuntimeError("Exceeded retry attempts due to rate limits.")

# ------------------------------
# LLM calls
# ------------------------------

SECTION_SYSTEM = (
    "You are an ESG/BRSR data extractor. Output ONLY strict JSON. "
    "Fill every key; use null if not found. Do not include markdown or commentary."
)

def _fmt_schema_for_prompt(d: Dict[str, Any], indent: int = 2) -> str:
    lines = ["{"]
    for k, v in d.items():
        pad = " " * indent
        if isinstance(v, dict):
            lines.append(f'{pad}"{k}": {_fmt_schema_for_prompt(v, indent+2)}')
        elif isinstance(v, list):
            lines.append(f'{pad}"{k}": [string or null]')
        else:
            lines.append(f'{pad}"{k}": float|int|string or null')
    lines.append("}")
    return "\n".join(lines)

def extract_section_json(section_name: str, section_text: str, sub_schema: Dict[str, Any]) -> Dict[str, Any]:
    schema_text = _fmt_schema_for_prompt(sub_schema)
    prompt = (
        f"Extract the following fields for the {section_name} pillar from the provided BRSR text.\n"
        f"Return ONLY a JSON object with EXACTLY these keys and structure.\n\n"
        f"Schema to fill:\n{schema_text}\n\nBRSR text:\n{section_text}"
    )
    resp = safe_chat_completion(
        model=MODEL_NAME,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SECTION_SYSTEM},
            {"role": "user", "content": prompt},
        ],
        temperature=0,
        max_tokens=MAX_TOKENS_SECTION,
    )
    try:
        return json.loads(resp.choices[0].message.content)
    except Exception:
        # Return empty structure with nulls if JSON parse fails
        return deepcopy(sub_schema)

def retry_fill_only_missing(full_text: str, accumulator: Dict[str, Any], sub_schema: Dict[str, Any], section_name: str) -> Dict[str, Any]:
    """Second pass: only ask for the missing keys to reduce failure rate and tokens."""
    # Identify missing keys path
    missing: Dict[str, Any] = {}

    def collect_missing(template: Dict[str, Any], collected: Dict[str, Any], actual: Dict[str, Any]):
        for k, v in template.items():
            if isinstance(v, dict):
                sub_actual = actual.get(k, {}) if isinstance(actual.get(k), dict) else {}
                sub_collected: Dict[str, Any] = {}
                collect_missing(v, sub_collected, sub_actual)
                if sub_collected:
                    collected[k] = sub_collected
            else:
                if actual.get(k) in (None, "", []):
                    collected[k] = None

    collect_missing(sub_schema, missing, accumulator)
    if not missing:
        return accumulator

    schema_text = _fmt_schema_for_prompt(missing)
    # Build a compact, keyword-focused context
    context = smart_windows(full_text, PILLAR_KEYWORDS.get(section_name, []), window=WINDOW_SIZE, max_chars=MAX_CHARS)
    prompt = (
        f"Fill ONLY the missing fields for {section_name} as per the schema below.\n"
        f"Return ONLY JSON with these keys. Do not add any extra keys.\n\n"
        f"Missing schema:\n{schema_text}\n\nRelevant BRSR text:\n{context}"
    )
    resp = safe_chat_completion(
        model=MODEL_NAME,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SECTION_SYSTEM},
            {"role": "user", "content": prompt},
        ],
        temperature=0,
        max_tokens=MAX_TOKENS_RETRY,
    )
    try:
        upd = json.loads(resp.choices[0].message.content)
        return deep_merge(accumulator, upd)
    except Exception:
        return accumulator

# ------------------------------
# Extraction per report
# ------------------------------

def extract_report(full_text: str) -> Dict[str, Any]:
    full_text = normalize_space(full_text)
    results = deepcopy(SCHEMA)

    # Build per-pillar contexts
    env_ctx = smart_windows(full_text, PILLAR_KEYWORDS["Environment"], window=WINDOW_SIZE, max_chars=MAX_CHARS)
    soc_ctx = smart_windows(full_text, PILLAR_KEYWORDS["Social"],      window=WINDOW_SIZE, max_chars=MAX_CHARS)
    gov_ctx = smart_windows(full_text, PILLAR_KEYWORDS["Governance"],  window=WINDOW_SIZE, max_chars=MAX_CHARS)

    # First pass per pillar
    results["Environment"] = extract_section_json("Environment", env_ctx, deepcopy(SCHEMA["Environment"]))
    results["Social"]      = extract_section_json("Social",      soc_ctx, deepcopy(SCHEMA["Social"]))
    results["Governance"]  = extract_section_json("Governance",  gov_ctx, deepcopy(SCHEMA["Governance"]))

    # Second pass: fill nulls per pillar with targeted prompt
    results["Environment"] = retry_fill_only_missing(full_text, results["Environment"], SCHEMA["Environment"], "Environment")
    results["Social"]      = retry_fill_only_missing(full_text, results["Social"],      SCHEMA["Social"],      "Social")
    results["Governance"]  = retry_fill_only_missing(full_text, results["Governance"],  SCHEMA["Governance"],  "Governance")

    # Post-process numbers: cast strings with %, commas, yes/no -> numeric
    results = postprocess_numbers(results)
    return results

# ------------------------------
# Main batching (resume mode + logging)
# ------------------------------

def main():
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)

    files = [f for f in os.listdir(INPUT_FOLDER) if f.lower().endswith(".txt")]
    files.sort()

    for fname in files:
        company = os.path.splitext(fname)[0]
        out_path = os.path.join(OUTPUT_FOLDER, f"{company}_metrics.json")

        # ✅ Resume mode: skip already extracted
        if os.path.exists(out_path):
            print(f"⏩ Skipping {company}, already extracted.")
            with open(LOG_FILE, "a", encoding="utf-8") as log:
                log.write(f"{company}: SKIPPED (already exists)\n")
            continue

        path = os.path.join(INPUT_FOLDER, fname)
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()

        print(f"\n➡️  Processing {company} ...")
        try:
            data = extract_report(text)
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            nulls = count_nulls(data)
            print(f"✅ Saved: {out_path} | null fields: {nulls}")
            with open(LOG_FILE, "a", encoding="utf-8") as log:
                log.write(f"{company}: OK, nulls={nulls}\n")
        except Exception as e:
            print(f"❌ Failed: {company} -> {e}")
            with open(LOG_FILE, "a", encoding="utf-8") as log:
                log.write(f"{company}: ERROR {e}\n")

if __name__ == "__main__":
    main()
