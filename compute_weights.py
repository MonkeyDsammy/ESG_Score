import os
import json

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def compute_weighted_score(company_data, weights):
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
                # get field value from company JSON
                value = company_data.get(pillar, {}).get(field, None)
                if isinstance(value, (int, float)) and value is not None:
                    subgroup_score += value * field_weights

            pillar_score += subgroup_score * subgroup_weight

        results[pillar] = round(pillar_score * pillar_weight, 3)
        total_score += results[pillar]
        total_weight += pillar_weight

    # normalize total score if needed
    results["Total"] = round(total_score / total_weight, 3)
    return results

def main():
    # Load weights
    weights = load_json("weights/pharma_weights.json")

    # Process each extracted ESG report
    input_folder = "extracted3"
    output_folder = "scores"
    os.makedirs(output_folder, exist_ok=True)

    for filename in os.listdir(input_folder):
        if filename.endswith("_metrics.json"):
            company_name = filename.replace("_metrics.json", "")
            company_data = load_json(os.path.join(input_folder, filename))

            print(f"➡️ Computing score for {company_name}...")
            scores = compute_weighted_score(company_data, weights)

            # Save scores
            out_path = os.path.join(output_folder, f"{company_name}_scores.json")
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(scores, f, indent=2)

            print(f"   ✅ Saved {out_path} | Total Score: {scores['Total']}")

if __name__ == "__main__":
    main()
