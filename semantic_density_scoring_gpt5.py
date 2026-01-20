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

def build_prompt(id, rare_disease_name, abstract):
    """
    Builds the English prompt for semantic density and relevance scoring.
    """
    return (
        "# 1. Task Description\n"
        "Task Type: Rare Disease and Literature Abstract Relevance Scoring\n"
        "Role: You are an expert peer reviewer in rare disease literature, specialized in evaluating the relevance between a given disease name and a manuscript abstract.\n"
        "Objective: Score the relevance based ONLY on the input disease name (including aliases/abbreviations) and the abstract provided. Do not use external knowledge.\n\n"
        "# 2. Task Input\n"
        f"Task ID: {id}\n"
        f"Rare Disease Name: {rare_disease_name}\n"
        f"Abstract: {abstract}\n\n"
        "# 3. Scoring Criteria (Integer 0-5)\n"
        "- Score 0: No mention of the disease; or ambiguous abbreviations referring to other entities (e.g., proteins/genes only); or no valid content.\n"
        "- Score 1: Mentioned only as background/comparison; subject is clearly another topic; no specific details provided.\n"
        "- Score 2: Limited discussion with ≥1 specific detail (genes, proteins, symptoms, etc.), but the disease is not the main focus.\n"
        "- Score 3: Substantial discussion as one of the primary subjects; ≥1 specific detail provided; significant portion of the results relates to this disease.\n"
        "- Score 4: Core focus of the abstract; ≥2 categories of specific details (e.g., 'mutation + symptoms'); other topics are secondary.\n"
        "- Score 5: Highly focused and in-depth; ≥3 categories of specific details (e.g., gene/pathway, drug/treatment, clinical phenotype, prognosis); almost no diversion to other diseases.\n\n"
        "Note: Specific details include (1) Gene/Mutation, (2) Protein/Pathway, (3) Drug/Treatment, (4) Symptom/Phenotype/Biomarker, (5) Diagnosis/Prognosis/Epidemiology.\n\n"
        "# 4. Scoring Process\n"
        "1) Identify fragments directly matching the disease name/alias.\n"
        "2) Determine if the central theme is the target rare disease.\n"
        "3) Count the categories of specific clinical/biological information mentioned.\n"
        "4) Select the score based on the matching level (0-5).\n"
        "5) Feedback Requirement: Provide 1-3 sentences justifying the score using key phrases from the abstract. If downgraded, state why (e.g., 'Only mentioned as background').\n\n"
        "# 5. Output Format Requirements\n"
        f"Task ID: {id}\n"
        "<score>Resulting Score (0/1/2/3/4/5)</score>\n"
        "<feedback>Your brief justification (1-3 sentences)</feedback>\n"
        "Constraints: No additional text, only the tags above. Use integers for scores.\n"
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
        # Using json.dumps to ensure the abstract text is safely escaped for the prompt
        prompt = build_prompt(item['PMID'], item['disease_name'], json.dumps(item['abstract']))
        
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
