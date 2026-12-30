import json
import asyncio
from pathlib import Path
from openai import AsyncOpenAI
from tqdm.asyncio import tqdm
import re
import ast
from datetime import datetime

def extract_json_from_text(text):
    """
    Extracts entity information in JSON format from raw text using multiple patterns.
    """
    # Patterns for standard JSON and single-quoted pseudo-JSON
    patterns = [
        r'\{[^{}]*"entity"[^{}]*"entity_type"[^{}]*\}',  # Standard JSON
        r"\{[^{}]*'entity'[^{}]*'entity_type'[^{}]*\}",  # Single-quote format
    ]

    for pattern in patterns:
        matches = re.findall(pattern, text, flags=re.DOTALL)
        for match in matches:
            try:
                # Try literal evaluation
                obj = ast.literal_eval(match)
                if isinstance(obj, dict) and 'entity' in obj and 'entity_type' in obj:
                    return obj
            except:
                try:
                    # Try standard JSON parsing
                    obj = json.loads(match)
                    if isinstance(obj, dict) and 'entity' in obj and 'entity_type' in obj:
                        return obj
                except:
                    continue
    return None


REVIEW_TEMPLATE = (Path(__file__).resolve().parent / "prompts" / "medgemma_review_prompt.txt").read_text(encoding="utf-8")


def build_entity_validation_prompt(rare_name, abstract, text, entity, entity_type):
    fields = {
        "rare_name": rare_name or "",
        "abstract": abstract or text,
        "initial_entities": json.dumps(
            [{"entity": entity, "entity_type": entity_type}], ensure_ascii=False
        ),
    }
    # Leave the literal dictionary braces in the template's output example intact.
    return re.sub(r"\{(\w+)\}", lambda match: fields[match[1]], REVIEW_TEMPLATE)


##### API Configuration #####
openai_api_key = "EMPTY"  # Replace with your actual key or use env variables
openai_api_base = "http://127.0.0.1:55101/v1"

client = AsyncOpenAI(
    api_key=openai_api_key,
    base_url=openai_api_base,
)

async def validate_single_entity(rare_name, text, entity, entity_type, semaphore, abstract, retry_count=3):
    """
    Validates a single entity via the LLM API.
    """
    async with semaphore:
        prompt = build_entity_validation_prompt(rare_name, abstract, text, entity, entity_type)

        for attempt in range(retry_count):
            try:
                response = await client.chat.completions.create(
                    model="medgemma-27b-it",
                    messages=[
                        # Preserve the single-candidate response expected by this script.
                        {"role": "system", "content": (
                            "Review only the supplied candidate in the target sentence using the abstract for context. "
                            "Return one JSON object with valid (boolean), entity and entity_type. "
                            "Set valid to false if removed. Include original_type if the type changes. "
                            f"Target sentence: {text}"
                        )},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0,
                    max_tokens=4096
                )

                content = response.choices[0].message.content.strip()
                result = extract_json_from_text(content)

                if result is None:
                    try:
                        result = json.loads(content)
                    except:
                        result = ast.literal_eval(content)

                if result and isinstance(result, dict):
                    return result

            except Exception as e:
                if attempt == retry_count - 1:
                    print(f"  ✗ Validation Failed (Tried {retry_count} times): '{entity}' - {str(e)}")
                    return {"valid": False, "entity": entity, "reason": f"API error: {str(e)}"}
                await asyncio.sleep(0.5)

        return {"valid": False, "entity": entity, "reason": "Max retries exceeded"}

async def process_sentence(item, semaphore, sent_index, total_sents, ab_dict):
    """
    Processes all entities within a single sentence.
    """
    orig_id = item.get('orig_id', f'sent_{sent_index}')
    rare_name = item.get('disease_name', 'Unknown')
    text = item.get('text', '')
    entities = item.get('entities', [])
    abstract = ab_dict.get(orig_id.split('_')[0], "")

    print(f"\n[{sent_index}/{total_sents}] Processing Sentence {orig_id} ({len(entities)} entities)")

    validation_tasks = []
    for entity_info in entities:
        entity = entity_info.get('entity', '')
        entity_type = entity_info.get('entity_type', '')

        if entity and entity_type:
            task = validate_single_entity(rare_name, text, entity, entity_type, semaphore, abstract)
            validation_tasks.append(task)

    results = await asyncio.gather(*validation_tasks) if validation_tasks else []

    valid_entities = []
    invalid_count = 0
    corrected_count = 0

    for result in results:
        if result.get('valid', False):
            entity_dict = {
                'entity': result['entity'],
                'entity_type': result['entity_type']
            }

            if 'original_type' in result:
                entity_dict['corrected_from'] = result['original_type']
                entity_dict['correction_reason'] = result.get('reason', '')
                corrected_count += 1
                print(f"  ✓ Corrected: '{result['entity']}' ({result['original_type']} -> {result['entity_type']}) Reason: {result.get('reason', '')}")

            valid_entities.append(entity_dict)
        else:
            invalid_count += 1
            print(f"  ✗ Invalid: '{result['entity']}' - {result.get('reason', 'Unknown')}")

    # De-duplication based on entity text and type
    unique_entities = []
    seen = set()
    for entity_dict in valid_entities:
        key = (entity_dict['entity'].lower(), entity_dict['entity_type'].lower())
        if key not in seen:
            seen.add(key)
            unique_entities.append({'entity': entity_dict['entity'], 'entity_type': entity_dict['entity_type']})

    item['check_entities'] = unique_entities
    item['entity_validation_stats'] = {
        'original_count': len(entities),
        'valid_count': len(valid_entities),
        'unique_count': len(unique_entities),
        'invalid_count': invalid_count,
        'corrected_count': corrected_count,
        'duplicates_removed': len(valid_entities) - len(unique_entities)
    }

    print(f"  Finished: {sent_index}/{total_sents} | Valid: {len(unique_entities)}/{len(entities)} | Corrected: {corrected_count} | Invalid: {invalid_count}")
    return item

def load_checkpoint(checkpoint_path):
    if Path(checkpoint_path).exists():
        with open(checkpoint_path, 'r', encoding='utf-8') as f:
            checkpoint = json.load(f)
        print(f"✓ Checkpoint Loaded: Completed {checkpoint['completed_count']}/{checkpoint['total_count']} sentences.")
        return checkpoint
    return None

def save_checkpoint(checkpoint_path, processed_data, completed_count, total_count):
    checkpoint = {
        'completed_count': completed_count,
        'total_count': total_count,
        'processed_data': processed_data,
        'timestamp': datetime.now().isoformat()
    }
    with open(checkpoint_path, 'w', encoding='utf-8') as f:
        json.dump(checkpoint, f, indent=2, ensure_ascii=False)
    print(f"✓ Checkpoint Saved: {completed_count}/{total_count} sentences processed.")

def save_batch_results(output_path, all_results, batch_num):
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(all_results, f, indent=2, ensure_ascii=False)
    print(f"✓ Batch {batch_num} saved to {output_path}")

async def main():
    # Parameters
    input_path = 'merged_output.json'
    output_path = "concat_result_validated.json"
    checkpoint_path = "validation_checkpoint.json"
    abstract_file = 'rare_disease_abstracts.json'
    batch_size = 10 

    print(f"Reading Input: {input_path}")
    with open(input_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    print(f"Reading Abstracts: {abstract_file}")
    with open(abstract_file, "r", encoding="utf-8") as f:
        abstract_data = json.load(f)

    ab_dict = {item['PMID']: f"{item['title']} {item['abstract']}" for item in abstract_data}
    total = len(data)

    checkpoint = load_checkpoint(checkpoint_path)
    if checkpoint:
        processed_data = checkpoint['processed_data']
        start_index = checkpoint['completed_count']
        print(f"Resuming from sentence index {start_index + 1}...")
    else:
        processed_data = []
        start_index = 0
        print(f"Starting fresh processing for {total} sentences.\n")

    semaphore = asyncio.Semaphore(100)

    # Batch Processing
    for batch_start in range(start_index, total, batch_size):
        batch_end = min(batch_start + batch_size, total)
        batch_num = batch_start // batch_size + 1
        total_batches = (total + batch_size - 1) // batch_size

        print(f"\n{'=' * 70}")
        print(f"Processing Batch {batch_num}/{total_batches} (Sentences {batch_start + 1}-{batch_end})")
        print(f"{'=' * 70}\n")

        batch_data = data[batch_start:batch_end]
        tasks = [process_sentence(item, semaphore, batch_start + i + 1, total, ab_dict) for i, item in enumerate(batch_data)]
        batch_results = await asyncio.gather(*tasks)
        processed_data.extend(batch_results)

        save_checkpoint(checkpoint_path, processed_data, batch_end, total)
        save_batch_results(output_path, processed_data, batch_num)

        print(f"\n{'=' * 70}")
        print(f"Batch {batch_num}/{total_batches} Completed")
        print(f"Overall Progress: {batch_end}/{total} ({batch_end / total * 100:.2f}%)")
        print(f"{'=' * 70}\n")

    print_overall_statistics(processed_data)

    if Path(checkpoint_path).exists():
        Path(checkpoint_path).unlink()
        print(f"✓ Checkpoint file removed (Processing Finished).")

    print(f"\n✓ All tasks completed. Final results in {output_path}")

def print_overall_statistics(results):
    total_sents = len(results)
    total_original = sum(r['entity_validation_stats']['original_count'] for r in results)
    total_valid = sum(r['entity_validation_stats']['unique_count'] for r in results)
    total_invalid = sum(r['entity_validation_stats']['invalid_count'] for r in results)
    total_corrected = sum(r['entity_validation_stats']['corrected_count'] for r in results)
    total_duplicates = sum(r['entity_validation_stats']['duplicates_removed'] for r in results)

    print(f"\n{'=' * 70}")
    print(f"Global Statistics")
    print(f"{'=' * 70}")
    print(f"Total Sentences:      {total_sents}")
    print(f"Original Entities:    {total_original}")
    print(f"Verified Valid:       {total_valid} ({total_valid / total_original * 100:.2f}%)")
    print(f"Type Corrections:     {total_corrected} ({total_corrected / total_original * 100:.2f}%)")
    print(f"Marked Invalid:       {total_invalid} ({total_invalid / total_original * 100:.2f}%)")
    print(f"Duplicates Removed:   {total_duplicates}")
    print(f"{'=' * 70}")

if __name__ == "__main__":
    asyncio.run(main())

# Run command:
# nohup python 03_entity_validation_medgemma.py >> entity_validation.log 2>&1 &
