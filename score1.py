import os
import json

# -----------------------
# Utility functions
# -----------------------
def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def normalize(value, min_val, max_val):
    """Normalize a value between min and max into 0–1 scale."""
    if value is None:
        return 0
    try:
        value = float(value)
        if value < min_val:
            return 0
        if value > max_val:
            return 1
        return (value - min_val) / (max_val - min_val)
    except:
        return 0

# -----------------------
# Scoring logic
# -----------------------
def compute_weighted_score(company_data, weights, benchmarks):
    results = {}
    total_score = 0
    total_weight = 0

    for pillar, fields in weights.items():
        pillar_score = 0
        pillar_weight_sum = sum(fields.values())

        for field, weight in fields.items():
            raw_value = company_data.get(pillar, {}).get(field, None)

            # Benchmark normalization
            bm = benchmarks.get(pillar, {}).get(field, None)
            if bm:
                norm_value = normalize(raw_value, bm["min"], bm["max"])
            else:
                norm_value = 1 if raw_value not in (None, "", 0) else 0

            pillar_score += norm_value * weight

        results[pillar] = round(pillar_score, 3)
        total_score += pillar_score
        total_weight += pillar_weight_sum

    # Normalize total score across pillars
    results["Total"] = round(total_score / total_weight, 3) if total_weight > 0 else 0
    return results

# -----------------------
# Main function
# -----------------------
def score_company(metrics_path, weights_path, benchmarks_path):
    company_name = os.path.basename(metrics_path).replace("_metrics.json", "")
    print(f"Computing score for {company_name}...")

    company_data = load_json(metrics_path)
    weights = load_json(weights_path)
    benchmarks = load_json(benchmarks_path)

    scores = compute_weighted_score(company_data, weights, benchmarks)

    os.makedirs("scores", exist_ok=True)
    out_path = os.path.join("scores", f"{company_name}_scores.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(scores, f, indent=2)

    print(f"    Saved {out_path} | Total Score: {scores['Total']}")


# -----------------------
# Run for one company file
# -----------------------
if __name__ == "__main__":
    score_company(
        "extracted3/CIPLA_2024-25_ESG_metrics.json",  # 👈 change file here
        "weights/pharma_weights.json",
        "weights/benchmarks.json"
    )
    score_company(
        "extracted3/DivisLab_2024-25_ESG_metrics.json",  # 👈 change file here
        "weights/pharma_weights.json",
        "weights/benchmarks.json"
    )
    score_company(
        "extracted3/Zydus_2024-25_ESG_metrics.json",  # 👈 change file here
        "weights/pharma_weights.json",
        "weights/benchmarks.json"
    )
    score_company(
        "extracted3/SunPharma_2024-25_ESG_metrics.json",  # 👈 change file here
        "weights/pharma_weights.json",
        "weights/benchmarks.json"
    )
    score_company(
        "extracted3/LaurusLabs_2024-25_ESG_metrics.json",  # 👈 change file here
        "weights/pharma_weights.json",
        "weights/benchmarks.json"
    )