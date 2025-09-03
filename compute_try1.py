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

    for pillar, p_config in weights.items():
        pillar_score = 0
        pillar_weight = p_config["weight"]

        for subgroup, s_config in p_config["subgroups"].items():
            subgroup_score = 0
            subgroup_weight = s_config["weight"]

            field_weights = 1 / len(s_config["fields"]) if s_config["fields"] else 0

            for field in s_config["fields"]:
                raw_value = company_data.get(pillar, {}).get(field, None)

                # Get benchmark range if available
                bm = benchmarks.get(pillar, {}).get(field, None)
                if bm:
                    norm_value = normalize(raw_value, bm["min"], bm["max"])
                else:
                    norm_value = 1 if raw_value not in (None, "", 0) else 0

                subgroup_score += norm_value * field_weights

            pillar_score += subgroup_score * subgroup_weight

        results[pillar] = round(pillar_score * pillar_weight, 3)
        total_score += results[pillar]
        total_weight += pillar_weight

    # Normalize total score (weighted average)
    results["Total"] = round(total_score / total_weight, 3)
    return results

# -----------------------
# Main function
# -----------------------
def main():
    weights = load_json("weights/pharma_weights.json")
    benchmarks = load_json("weights/benchmarks.json")   # load benchmarks

    input_folder = "extracted3"
    output_folder = "scores"
    os.makedirs(output_folder, exist_ok=True)

    for filename in os.listdir(input_folder):
        if filename.endswith("_metrics.json"):
            company_name = filename.replace("_metrics.json", "")
            company_data = load_json(os.path.join(input_folder, filename))

            print(f"➡️ Computing score for {company_name}...")
            scores = compute_weighted_score(company_data, weights, benchmarks)

            out_path = os.path.join(output_folder, f"{company_name}_scores.json")
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(scores, f, indent=2)

            print(f"   ✅ Saved {out_path} | Total Score: {scores['Total']}")

if __name__ == "__main__":
    main()
