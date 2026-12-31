# HDN-Rare data construction and reconstruction

## Restore the annotated corpus

Download the release and locate the directory containing `manifest.json`. Run the command below from this repository with Python 3.9 or later. Only the standard library is required for reconstruction.

```bash
python3 reconstruct_dataset.py --data-dir /path/to/HDN-Rare --output-dir /path/to/HDN-Rare-reconstructed
```

The command requests the 1,200 annotated records by PMID from NCBI EFetch. It verifies the title and abstract text and uses the saved sentence, token and entity offsets. It checks all six annotation files and seven linking files against the original checksums before publishing the output locally. Use an output folder that does not already exist. Keep all recovered text outside public repositories.

For repeated downloads, add `--cache-dir /path/to/private-cache`. For offline reconstruction, use `--xml-dir` with EFetch XML files or `--source-json` with an authorized local list of PubMed records containing `PMID`, `title` and `abstract`. These options are mutually exclusive. See `python3 reconstruct_dataset.py --help` and the dataset README for details.

A mismatch indicates that the retrieved record or source formatting differs from the annotation snapshot. Obtain a matching version before using the offsets. Do not rerun the segmentation model to align existing annotations.

## Build an offset release from the private snapshot

This step is for dataset maintainers. Readers can skip it.

```bash
python3 prepare_release.py --source-dir /path/to/private-snapshot --output-dir /path/to/new-release
```

The private snapshot must include `pubmed_rare_disease_abstracts_2025_9.json`, both sentence annotation directories with source fields, the seven `HDN-Rare_Linked` files with occurrence provenance, and `ORDO.csv`. The builder checks that the full set of output annotations and links can be reconstructed byte for byte. Add the dataset README to the resulting release. Keep the private source material outside the repository.

## Other project resources

- `pubmed_abstract_retrieval.py` retrieves literature candidates for corpus construction.
- `semantic_density_scoring_gpt5.py` scores candidate abstracts.
- `entity_validation_medgemma.py` reviews candidate entities.
- `abstract_segmentation.py` segments input for new annotation work.
- `prompts/` contains the scoring and review templates.
- [Annotation guidelines](guidelines/annotation_guidelines.md) describe the seven categories and nested spans.
- `ORDO.csv` supplies disease names and synonyms.

The original records come from [PubMed, U.S. National Library of Medicine](https://pubmed.ncbi.nlm.nih.gov/). The annotation snapshot may differ from current records. NLM does not endorse this project. See the [NLM data terms](https://www.nlm.nih.gov/databases/download.html) and [NCBI policies](https://www.ncbi.nlm.nih.gov/home/about/policies/) before using or redistributing retrieved material.
