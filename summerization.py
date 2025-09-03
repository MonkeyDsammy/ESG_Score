import os
from groq import Groq
from dotenv import load_dotenv

# Load API key from .env file
load_dotenv()
client = Groq(api_key=os.environ.get("GROQ_API_KEY"))

# Use the updated model
MODEL_NAME = "llama-3.3-70b-versatile"
# For structured JSON, you can switch to "llama-3.3-70b-specdec"

def summarize_brsr(text, filename):
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": "You are an expert in sustainability reporting. Provide concise section-wise summaries."},
            {"role": "user", "content": f"""
Summarize the following BRSR report into three parts:
1. Environmental initiatives
2. Social initiatives
3. Governance practices

Report:
{text[:8000]}
"""}
        ],
        temperature=0.2,
        max_tokens=800
    )
    summary = response.choices[0].message.content

    # Print
    print(f"\n--- Summary for {filename} ---\n")
    print(summary)

    # Save
    os.makedirs("summaries", exist_ok=True)
    output_path = os.path.join("summaries", f"{filename}_summary.txt")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(summary)

    print(f"\n✅ Saved summary to {output_path}\n")
    return summary


if __name__ == "__main__":
    input_folder = "cleaned_input_txt"
    for filename in os.listdir(input_folder):
        if filename.endswith(".txt"):
            input_path = os.path.join(input_folder, filename)

            with open(input_path, "r", encoding="utf-8") as f:
                text = f.read()

            summarize_brsr(text, filename.replace(".txt", ""))
