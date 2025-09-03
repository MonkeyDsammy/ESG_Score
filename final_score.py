import os
import json

# -------------------------------
# Utility Functions
# -------------------------------

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def normalize(value, min_val, max_val):
    """Normalize a value between 0-1 based on benchmark."""
    try:
        v = float(value)
        if v < min_val: return 0.0
        if v > max_val: return 1.0
        return (v - min_val) / (max_val - min_val)
    except Exception:
        return 0.0   # if null or invalid, give 0 score

def compute_score(company_data, field_weights, benchmarks, pillar_weights):
    pillar_scores = {pillar: 0 for pillar in pillar_weights}
    pillar_totals = {pillar: 0 for pillar in pillar_weights}

    for pillar, fields in field_weights.items():
        for field, weight in fields.items():
            # Navigate nested fields if needed
            keys = field.split(".")
            val = company_data.get(pillar, {})
            for k in keys:
                if isinstance(val, dict):
                    val = val.get(k, None)

            # Normalization (if benchmark exists)
            if pillar in benchmarks and field in benchmarks[pillar]:
                min_val = benchmarks[pillar][field]["min"]
                max_val = benchmarks[pillar][field]["max"]
                score = normalize(val, min_val, max_val)
            else:
                # If no benchmark → binary scoring (non-null = 1)
                score = 1.0 if val not in (None, "", 0, []) else 0.0

            # Weighted contribution (field level)
            pillar_scores[pillar] += score * weight
            pillar_totals[pillar] += weight

    # Normalize each pillar score to 0–100
    for pillar in pillar_scores:
        if pillar_totals[pillar] > 0:
            pillar_scores[pillar] = (pillar_scores[pillar] / pillar_totals[pillar]) * 100
        else:
            pillar_scores[pillar] = 0

    # Weighted Total Score (using pillar weights, scaled 0–100)
    total_score = sum(pillar_scores[p] * pillar_weights[p] for p in pillar_weights)

    return pillar_scores, total_score

# -------------------------------
# Main (per-company run)
# -------------------------------

def score_company(company_file, field_weights_path, benchmarks_path, pillar_weights_path):
    company_data = load_json(company_file)
    field_weights = load_json(field_weights_path)
    benchmarks = load_json(benchmarks_path)
    pillar_weights = load_json(pillar_weights_path)["Pharma"]  # load Pharma weights

    company_name = os.path.basename(company_file).replace("_metrics.json", "")

    print(f"\nComputing ESG score for {company_name}...")

    pillar_scores, total = compute_score(company_data, field_weights, benchmarks, pillar_weights)

    print(f"Environment: {pillar_scores['Environment']:.2f}")
    print(f"Social:      {pillar_scores['Social']:.2f}")
    print(f"Governance:  {pillar_scores['Governance']:.2f}")
    print(f"Total ESG:   {total:.2f}")

    # Save JSON result
    os.makedirs("scores", exist_ok=True)
    out_path = os.path.join("scores", f"{company_name}_scores.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"pillars": pillar_scores, "total": total}, f, indent=2)

    print(f"Saved {out_path}")


# -------------------------------
# Example Run (one company)
# -------------------------------
if __name__ == "__main__":
    score_company(
        "extracted3/CIPLA_2024-25_ESG_metrics.json",  # 👈 change file here
        "weights/pharma_weights.json",
        "weights/benchmarks.json",
        "weights/pillar_weights.json"
    )
    score_company(
        "extracted3/DivisLab_2024-25_ESG_metrics.json",  # 👈 change file here
        "weights/pharma_weights.json",
        "weights/benchmarks.json",
        "weights/pillar_weights.json"
    )
    score_company(
        "extracted3/Zydus_2024-25_ESG_metrics.json",  # 👈 change file here
        "weights/pharma_weights.json",
        "weights/benchmarks.json",
        "weights/pillar_weights.json"
    )
    score_company(
        "extracted3/SunPharma_2024-25_ESG_metrics.json",  # 👈 change file here
        "weights/pharma_weights.json",
        "weights/benchmarks.json",
        "weights/pillar_weights.json"
    )
    score_company(
        "extracted3/LaurusLabs_2024-25_ESG_metrics.json",  # 👈 change file here
        "weights/pharma_weights.json",
        "weights/benchmarks.json",
        "weights/pillar_weights.json"
    )