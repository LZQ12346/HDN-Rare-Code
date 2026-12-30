import json
import asyncio
from pathlib import Path
from openai import AsyncOpenAI
from tqdm.asyncio import tqdm
import re

def extract_score_feedback(text):
    """
    Extract content from <score> and <feedback> tags using Regex.
    """
    # Extract <score> content (non-greedy)
    score_match = re.search(r"<score>(.*?)</score>", text, re.DOTALL)
    # Extract <feedback> content
    feedback_match = re.search(r"<feedback>(.*?)</feedback>", text, re.DOTALL)

    score = score_match.group(1).strip() if score_match else None
    feedback = feedback_match.group(1).strip() if feedback_match else None

    return score, feedback


SCORING_TEMPLATE = (Path(__file__).resolve().parent / "prompts" / "semantic_density_prompt.txt").read_text(encoding="utf-8")


def build_prompt(id, rare_disease_name, abstract, aliases=None):
    if isinstance(aliases, (list, tuple)):
        aliases = ", ".join(str(alias) for alias in aliases if alias)
    return SCORING_TEMPLATE.format(
        id=id, Rare_name=rare_disease_name, aliases=aliases or "", abstract=abstract or ""
    )


##### API Configuration #####
# For Scientific Data code availability, ensure these are loaded via environment variables or redacted
openai_api_key = "YOUR_API_KEY_HERE"
openai_api_base = "http://127.0.0.1:55101/v1"

client = AsyncOpenAI(
    api_key=openai_api_key,
    base_url=openai_api_base,
)

async def process_text(item, semaphore, index, total):
    async with semaphore:  # Concurrency control
        prompt = build_prompt(item["PMID"], item["disease_name"], item["abstract"], item.get("aliases"))

        try:
            response = await client.chat.completions.create(
                model="gpt-5",  # Adjust to your specific deployment model name
                messages=[
                    {"role": "user", "content": prompt}
                ],
                temperature=0,
                max_tokens=1024
            )
            
            content = response.choices[0].message.content
            score, feedback = extract_score_feedback(content)
            
            item['relativity_score'] = score
            item['relativity_feedback'] = feedback
            print(f"Progress: {index}/{total} - PMID: {item['PMID']}, Score: {score}")

        except Exception as e:
            print(f"Error at {index}/{total} - PMID: {item['PMID']}, Details: {e}")
            item['relativity_score'] = None
            item['relativity_feedback'] = None

    return item

async def main():
    # Load input data
    input_path = 'rare_disease_corpus.json'
    if not Path(input_path).exists():
        print(f"Error: {input_path} not found.")
        return

    with open(input_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Concurrency limit: maximum 200 simultaneous requests
    semaphore = asyncio.Semaphore(200) 

    total = len(data)
    print(f"Starting processing: {total} records identified.")

    # Task creation
    tasks = [process_text(item, semaphore, i + 1, total) for i, item in enumerate(data)]

    # Execute all tasks concurrently
    results = await asyncio.gather(*tasks)

    # Save results
    output_path = "rare_disease_relevance_scored.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print(f"\nProcessing complete. Results saved to {output_path}")

if __name__ == "__main__":
    asyncio.run(main())

# Example Execution Command:
# nohup python 02_semantic_density_scoring_gpt5.py >> processing.log 2>&1 &
