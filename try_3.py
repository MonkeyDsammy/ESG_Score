"""
Hybrid Section-wise BRSR extractor (Groq + LLaMA) – JSON with numeric fields
Option B: First pass + missing field retry + targeted critical field retry
"""

from __future__ import annotations
import os
import re
import json
from copy import deepcopy
from typing import Dict, Any, List
from dotenv import load_dotenv
from groq import Groq

# ------------------------------
# Config: model + schema
# ------------------------------
load_dotenv()
MODEL_NAME = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

# ------------------------------
# Schema
# ------------------------------
SCHEMA: Dict[str, Any] = {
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

CRITICAL_FIELDS = [
    "scope1_tco2e", "scope2_tco2e", "scope3_tco2e", "ghg_total_tco2e",
    "energy_consumption_total_mwh", "energy_from_renewables_mwh",
    "water_withdrawal_kl", "water_consumption_kl", "water_discharge_kl",
    "waste_hazardous_generated_tonnes", "waste_non_hazardous_generated_tonnes",
    "total_employees", "male_percent", "female_percent",
    "women_in_board_percent", "attrition_rate_percent",
    "training_hours_total", "fatalities_employees_count",
    "csr_spend_million_inr", "board_size_count", "independent_directors_percent",
    "whistleblower_complaints_filed"
]

PILLAR_KEYWORDS = {
    "Environment": ["emission", "ghg", "scope", "energy", "water", "waste", "nox", "sox", "pm", "biodiversity"],
    "Social": ["employee", "workforce", "gender", "hiring", "attrition", "training", "safety", "fatality", "csr"],
    "Governance": ["board", "independent", "committee", "audit", "risk", "esg", "whistleblower", "corruption", "penalty", "certification"],
}

# ------------------------------
# Utils
# ------------------------------
def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()

def smart_windows(text: str, keywords: List[str], window: int = 250, max_chars: int = 6000) -> str:
    text_low = text.lower()
    hits = []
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
    chunks = []
    for idx in hits[:40]:
        s = max(0, idx - window)
        e = min(len(text), idx + window)
        chunks.append(text[s:e])
    return " ... ".join(chunks)[:max_chars]

def deep_merge(base: Dict[str, Any], update: Dict[str, Any]) -> Dict[str, Any]:
    for k, v in update.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            base[k] = deep_merge(base[k], v)
        else:
            base[k] = v
    return base

NUM_RE = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")

def to_number(val: Any) -> Any:
    if val is None: return None
    if isinstance(val, (int, float)): return val
    if isinstance(val, str):
        v = val.strip().replace(",", "").replace("%", "")
        if v.lower() in {"yes","true"}: return 1
        if v.lower() in {"no","false"}: return 0
        m = NUM_RE.search(v)
        if m:
            try:
                num = float(m.group())
                return int(num) if num.is_integer() else num
            except: return None
    return val

def postprocess_numbers(data: Any) -> Any:
    if isinstance(data, dict): return {k: postprocess_numbers(v) for k,v in data.items()}
    if isinstance(data, list): return [postprocess_numbers(x) for x in data]
    return to_number(data)

# ------------------------------
# LLM calls
# ------------------------------
SECTION_SYSTEM = "You are an ESG/BRSR data extractor. Output ONLY strict JSON."

def extract_section_json(section_name: str, section_text: str, sub_schema: Dict[str, Any]) -> Dict[str, Any]:
    schema_text = json.dumps(sub_schema, indent=2)
    prompt = f"Extract the following {section_name} fields as JSON.\nSchema:\n{schema_text}\n\nText:\n{section_text}"
    resp = client.chat.completions.create(
        model=MODEL_NAME,
        response_format={"type": "json_object"},
        messages=[{"role":"system","content":SECTION_SYSTEM},
                  {"role":"user","content":prompt}],
        temperature=0, max_tokens=600
    )
    try:
        return json.loads(resp.choices[0].message.content)
    except: return deepcopy(sub_schema)

def retry_fill_only_missing(full_text: str, accumulator: Dict[str, Any], sub_schema: Dict[str, Any], section_name: str) -> Dict[str, Any]:
    missing = {k:v for k,v in sub_schema.items() if accumulator.get(k) in (None,[],{})}
    if not missing: return accumulator
    schema_text = json.dumps(missing, indent=2)
    context = smart_windows(full_text, PILLAR_KEYWORDS.get(section_name, []))
    prompt = f"Fill ONLY these missing {section_name} fields:\nSchema:\n{schema_text}\n\nText:\n{context}"
    resp = client.chat.completions.create(
        model=MODEL_NAME,
        response_format={"type":"json_object"},
        messages=[{"role":"system","content":SECTION_SYSTEM},
                  {"role":"user","content":prompt}],
        temperature=0, max_tokens=400
    )
    try:
        return deep_merge(accumulator, json.loads(resp.choices[0].message.content))
    except: return accumulator

def retry_critical_fields(full_text: str, accumulator: Dict[str, Any], section_name: str) -> Dict[str, Any]:
    missing = [f for f in CRITICAL_FIELDS if f in json.dumps(accumulator) and json.dumps(accumulator).find(f+": null")!=-1]
    if not missing: return accumulator
    schema_text = "{\n" + "\n".join([f'  "{f}": float|int|string or null,' for f in missing]) + "\n}"
    context = smart_windows(full_text, PILLAR_KEYWORDS.get(section_name, []))
    prompt = f"Extract ONLY these critical {section_name} fields:\n{schema_text}\n\nText:\n{context}"
    resp = client.chat.completions.create(
        model=MODEL_NAME,
        response_format={"type":"json_object"},
        messages=[{"role":"system","content":SECTION_SYSTEM},
                  {"role":"user","content":prompt}],
        temperature=0, max_tokens=300
    )
    try:
        return deep_merge(accumulator, json.loads(resp.choices[0].message.content))
    except: return accumulator

# ------------------------------
# Main
# ------------------------------
def extract_report(full_text: str) -> Dict[str, Any]:
    full_text = normalize_space(full_text)
    results = deepcopy(SCHEMA)
    env_ctx = smart_windows(full_text, PILLAR_KEYWORDS["Environment"])
    soc_ctx = smart_windows(full_text, PILLAR_KEYWORDS["Social"])
    gov_ctx = smart_windows(full_text, PILLAR_KEYWORDS["Governance"])

    results["Environment"] = extract_section_json("Environment", env_ctx, deepcopy(SCHEMA["Environment"]))
    results["Social"] = extract_section_json("Social", soc_ctx, deepcopy(SCHEMA["Social"]))
    results["Governance"] = extract_section_json("Governance", gov_ctx, deepcopy(SCHEMA["Governance"]))

    results["Environment"] = retry_fill_only_missing(full_text, results["Environment"], SCHEMA["Environment"], "Environment")
    results["Social"] = retry_fill_only_missing(full_text, results["Social"], SCHEMA["Social"], "Social")
    results["Governance"] = retry_fill_only_missing(full_text, results["Governance"], SCHEMA["Governance"], "Governance")

    results["Environment"] = retry_critical_fields(full_text, results["Environment"], "Environment")
    results["Social"] = retry_critical_fields(full_text, results["Social"], "Social")
    results["Governance"] = retry_critical_fields(full_text, results["Governance"], "Governance")

    return postprocess_numbers(results)

def coverage_stats(d: Dict[str, Any]):
    s = json.dumps(d)
    total = s.count(":")
    nulls = s.count(": null")
    filled = total - nulls
    return total, nulls, filled, round((filled/total)*100,1)

def main():
    os.makedirs("extracted", exist_ok=True)
    input_folder = "cleaned_input_txt"

    for fname in os.listdir(input_folder):
        if not fname.endswith(".txt"): continue
        path = os.path.join(input_folder, fname)
        company = os.path.splitext(fname)[0]
        print(f"\n➡️ Processing {company} ...")
        text = open(path,encoding="utf-8").read()
        data = extract_report(text)
        out_path = os.path.join("extracted", f"{company}_metrics.json")
        json.dump(data, open(out_path,"w",encoding="utf-8"), indent=2)
        total,nulls,filled,pct = coverage_stats(data)
        print(f"✅ Saved: {out_path} | Filled: {filled}/{total} ({pct}% coverage)")

if __name__=="__main__":
    main()
