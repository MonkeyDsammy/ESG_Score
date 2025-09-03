import os
import json
from groq import Groq
from dotenv import load_dotenv

load_dotenv()
client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

MODEL_NAME = "llama-3.3-70b-versatile"

def extract_brsr_metrics(text, filename):
    resp = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        response_format={"type": "json_object"},   # ✅ strict JSON
        messages=[
            {
                "role": "system",
                "content": "You are an ESG data extractor. Your task is to extract ALL requested metrics from BRSR reports and output ONLY valid JSON with no explanations or markdown. If a value is not available in the report, set it to null. Never skip keys."
            },
            {
                "role": "user",
                "content": f"""
Extract the following ESG fields in JSON. Always include all fields, even if null:

{{
  "Environment": {{
    "carbon_emissions": {{
      "baseline_year": int or null,
      "target_year": int or null,
      "target_reduction_percent": float or null,
      "achieved_reduction_percent": float or null
    }},
    "renewable_energy_percent": float or null,
    "energy_consumption_total_mwh": float or null,
    "water_consumption_reduction": {{
      "baseline_year": int or null,
      "target_year": int or null,
      "target_reduction_percent": float or null,
      "achieved_reduction_percent": float or null
    }},
    "waste_management": {{
      "hazardous_waste_generated_tonnes": float or null,
      "hazardous_waste_recycled_percent": float or null,
      "hazardous_waste_disposed_percent": float or null,
      "non_hazardous_waste_recycled_percent": float or null
    }}
  }},
  "Social": {{
    "total_employees": int or null,
    "male_percent": float or null,
    "female_percent": float or null,
    "women_in_board_percent": float or null,
    "diversity_targets": {{
      "target_percent": float or null,
      "target_year": int or null
    }},
    "employee_attrition_rate_percent": float or null,
    "csr_spend_in_million_inr": float or null,
    "csr_beneficiaries_count": int or null,
    "training_hours_per_employee": float or null,
    "health_and_safety_incidents_count": int or null
  }},
  "Governance": {{
    "board_committees_on_esg": [string or null],
    "whistleblower_complaints": {{
      "filed_count": int or null,
      "pending_count": int or null,
      "resolved_count": int or null
    }},
    "regulatory_penalties": {{
      "penalty_count": int or null,
      "penalty_amount_in_inr": float or null
    }},
    "standards_and_certifications": [string or null]
  }}
}}

Report:
{text[:8000]}
"""
            }
        ],
        temperature=0,
        max_tokens=1600
    )

    data = json.loads(resp.choices[0].message.content)

    # Save JSON
    os.makedirs("extracted", exist_ok=True)
    path = os.path.join("extracted", f"{filename}_metrics.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

    print(f"✅ Extracted metrics saved to {path}")
    return data



if __name__ == "__main__":
    input_folder = "cleaned_input_txt"
    for fname in os.listdir(input_folder):
        if fname.endswith(".txt"):
            with open(os.path.join(input_folder, fname), "r", encoding="utf-8") as f:
                text = f.read()
            extract_brsr_metrics(text, fname.replace(".txt", ""))
