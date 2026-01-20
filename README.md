# RareChain Data Construction Pipeline

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)

This repository contains the source code used to construct the **RareChain** dataset, a large-scale Named Entity Recognition (NER) dataset for rare diseases derived from PubMed abstracts. 



The pipeline follows a rigorous four-stage process: automated retrieval, LLM-based semantic scoring, expert-level entity validation, and high-precision sentence segmentation.

## 📂 Directory Structure

```text
.
├── 01_pubmed_abstract_retrieval.py        # Step 1: Fetch raw data from PubMed API
├── 02_semantic_density_scoring_gpt5.py    # Step 2: Score abstract relevance (GPT-5)
├── 03_entity_validation_medgemma.py       # Step 3: Validate and correct entities (MedGemma)
├── 04_abstract_segmentation.py            # Step 4: Segment abstracts into sentences
├── ORDO.csv                               # Input: List of rare diseases (required for Step 1)
├── requirements.txt                       # Dependencies
└── README.md                              # Project documentation
