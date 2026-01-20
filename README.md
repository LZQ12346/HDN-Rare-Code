# RareChain Data Construction Pipeline

](https://www.python.org/downloads/)

This repository contains the source code used to construct the **RareChain** dataset, a large-scale Named Entity Recognition (NER) dataset for rare diseases derived from PubMed abstracts.

The pipeline follows a rigorous four-stage process: automated retrieval, LLM-based semantic scoring, expert-level entity validation, and high-precision sentence segmentation.

## 📂 Directory Structure

```text
.
├── pubmed_abstract_retrieval.py        # Fetch raw data from PubMed API
├── semantic_density_scoring_gpt5.py    # Score abstract relevance (GPT-5)
├── entity_validation_medgemma.py       # Validate and correct entities (MedGemma)
├── abstract_segmentation.py            # Segment abstracts into sentences
├── ORDO.csv                            # Input: List of rare diseases (required for pubmed_abstract_retrieval.py)
└── README.md                           # Project documentation
```
