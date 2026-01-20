import json
import os
import pandas as pd
from tqdm import tqdm
import stanza

# --- 1. Initialize Stanza Pipeline ---
# This step loads the biomedical model (CRAFT package is excellent for PubMed)
# We specify 'tokenize' which includes sentence segmentation (ssplit)
print("Loading Stanza Pipeline (Biomedical/CRAFT package)...")
# use_gpu=True is recommended for processing thousands of abstracts
nlp_stanza = stanza.Pipeline('en', package='craft', processors='tokenize', use_gpu=True) 
print("Stanza Pipeline loaded successfully.")

# --- 2. Configuration ---
input_file = 'rare_disease_relevance_scored_filtered.json'
output_file = 'rare_disease_segmented_sentences.json'

# --- 3. Processing ---
if not os.path.exists(input_file):
    print(f"Error: Input file {input_file} not found.")
else:
    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)

    data_list = []

    for tiab in tqdm(data, desc="Segmenting Abstracts"):
        # Record 0: The Title is treated as the first sentence (sent_0)
        data_list.append({
            'text': tiab['title'],
            'disease_name': tiab['disease_name'],
            'orig_id': f"{tiab['PMID']}_sent_0"
        })
        
        # Segment the Abstract text into individual sentences
        doc = nlp_stanza(tiab['abstract'])
        sentences = [sentence.text for sentence in doc.sentences]
        
        for i, sentence in enumerate(sentences):
            # Abstract sentences start from index 1 (sent_1, sent_2, ...)
            data_list.append({
                'text': sentence,
                'disease_name': tiab['disease_name'],
                'orig_id': f"{tiab['PMID']}_sent_{i+1}"
            })

    print(f"Total sentences extracted: {len(data_list)}")

    # --- 4. Save Output ---
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(data_list, f, ensure_ascii=False, indent=2)
    
    print(f"Processing complete. Segmented data saved to {output_file}")

# Example Execution:
# python 04_abstract_segmentation.py
