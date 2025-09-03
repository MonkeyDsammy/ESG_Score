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

def compute_score(company_data, weights, benchmarks):
    pillar_scores = {"Environment": 0, "Social": 0, "Governance": 0}
    pillar_weights = {"Environment": 0, "Social": 0, "Governance": 0}

    for pillar, fields in weights.items():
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

            # Weighted contribution
            pillar_scores[pillar] += score * weight
            pillar_weights[pillar] += weight

    # Normalize each pillar to 100
    for pillar in pillar_scores:
        if pillar_weights[pillar] > 0:
            pillar_scores[pillar] = (pillar_scores[pillar] / pillar_weights[pillar]) * 100
        else:
            pillar_scores[pillar] = 0

    total_score = sum(pillar_scores.values()) / 3  # equal weight across 3 pillars

    return pillar_scores, total_score

# -------------------------------
# Main
# -------------------------------

def main():
    weights = load_json("weights/pharma_weights.json")
    benchmarks = load_json("weights/benchmarks.json")

    extracted_dir = "extracted3"
    for file in os.listdir(extracted_dir):
        if not file.endswith(".json"):
            continue

        company_path = os.path.join(extracted_dir, file)
        company_data = load_json(company_path)

        pillar_scores, total = compute_score(company_data, weights, benchmarks)

        print(f"\n📊 {file.replace('_metrics.json','')}")
        print(f"   🌍 Environment: {pillar_scores['Environment']:.2f}")
        print(f"   👥 Social:      {pillar_scores['Social']:.2f}")
        print(f"   🏛️ Governance:  {pillar_scores['Governance']:.2f}")
        print(f"   ⭐ Total ESG:   {total:.2f}")

if __name__ == "__main__":
    main()
