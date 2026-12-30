# HDN-Rare entity annotation guidelines

Use these guidelines to identify biomedical mentions in rare disease literature, assign one of seven entity types to each span and preserve nested mentions. Read the full abstract for context. Record each mention where it occurs in the text, including repeated occurrences.

## Annotation workflow

1. **Read the full abstract independently.** Both annotators see the same machine-generated suggestions and work without seeing each other’s decisions. Read passages with no suggestions as closely as passages with highlighted text.
2. **Check each candidate against the text.** Remove false positives, correct span boundaries and labels, and add missed mentions. Look for abbreviated names, nonstandard spellings, complex modifiers and nested entities.
3. **Compare the two annotations.** A mention matches only if its boundaries and type agree. Review mentions identified by only one annotator as well as differences in boundaries or type. Each annotator explains the decision using the text, the guidelines and relevant biomedical evidence.
4. **Resolve disagreements.** Keep decisions reached by consensus. A senior expert in biomedical text mining reviews the remaining cases, considers both interpretations and the supporting evidence, and decides which spans and labels to retain.

Entity normalization follows annotation. A database identifier can help a reader interpret a mention, but a missing identifier alone does not justify deleting it or changing its boundaries.

## Entity types

Use the exact lowercase labels shown in the `entity_type` column. The space in `rare disease` is part of the label.

| `entity_type` | What to annotate | Examples |
| --- | --- | --- |
| `rare disease` | An independent diagnosis that meets the corpus definition of a rare disease | Duchenne muscular dystrophy, common variable immunodeficiency |
| `disease` | Other independent diagnoses and pathological conditions, including general disease categories | breast cancer, cardiomyopathy |
| `symptom` | A clinical manifestation, including a subjective symptom, objective sign, laboratory abnormality or other phenotypic finding | fatigue, hypotonia, thrombocytopenia |
| `gene` | A named gene or genetic locus, including references to the gene in the context of its sequence, transcript or regulatory regions | BRCA1, SCN8A |
| `protein` | A protein product, enzyme, antibody, protein family, complex or functional substructure | adenosine deaminase, parathyroid hormone |
| `mutation` | A sequence variant or an explicit description of a genetic alteration or its functional class | c.610-2A>G, p.T286M, BRCA1 mutations |
| `chemical` | A chemical or biochemical compound, small-molecule drug, metabolite, ion or named drug class | calcium, glucose, crizotinib |

## Choosing a label in context

### Diagnosis or clinical manifestation

First decide what the mention denotes in the passage. A term can represent a diagnosis in one abstract and a feature of another condition in the next.

1. Use `symptom` when the authors describe a manifestation of another condition. This includes signs, symptoms and abnormal findings within the scope of the Human Phenotype Ontology (HPO). For example, `epilepsy` can describe a clinical feature accompanying microcephaly and other findings.
2. For an independent diagnosis, identify the specific condition or subtype described. HDN-Rare uses the European criterion of a prevalence below 1 in 2,000 people. Use `rare disease` when the condition meets this criterion and `disease` otherwise. Assess a specific hereditary subtype separately from its broader disease category.
3. Use the Orphanet Rare Disease Ontology (ORDO) to help identify names and synonyms. Dictionary matching proposes candidates. Check their meaning in context, including ambiguous abbreviations. A mention may qualify as `rare disease` even when ORDO has no matching entry.
4. For an unmatched name, examine the surrounding text and check biomedical databases, authoritative medical resources and published studies. Consider synonyms, nonstandard names, abbreviations and diseases absent from ORDO. Refer unresolved classifications for discussion.

**Special cases**

- Annotate a negated mention. In the illustrative phrase “no fever”, mark `fever` as `symptom` and leave `no` outside the span. The entity label records the mention independently of assertion status.
- In “mouse model of colitis”, mark `colitis` as `disease`. Exclude the words describing the experimental model.
- A cell line name alone does not identify a disease mention. Exclude metaphorical disease terms.
- A general word such as “disease” needs a specific biomedical referent to qualify as a mention.

### Gene or protein

Identify what the symbol refers to in the sentence. If the sentence is ambiguous, check how the authors use the symbol elsewhere in the abstract.

| Evidence in context | Preferred label |
| --- | --- |
| Sequence variation, an allele, inheritance, transcription, a promoter or mRNA expression | `gene` |
| Binding, catalytic activity, receptor function, protein localization or phosphorylation | `protein` |

For example, `CFTR` in “CFTR gene” refers to the gene. In “CFTR Modulators”, `CFTR` identifies the protein target. Both uses occur in the same abstract (PMID 32153386). Classify each occurrence separately.

### Mutation

Include standard Human Genome Variation Society (HGVS) expressions, explicit variant identifiers and natural-language descriptions such as “frameshift variant” and “exon skipping” when they describe a genetic change. Include a functional phrase such as “loss-of-function mutation” when it denotes a variant. A statement about reduced activity alone does not establish a mutation mention.

- Preserve meaningful notation, including the period, digits and substitution symbols in `c.610-2A>G`.
- Keep a gene or protein name inside the full variant description when it forms part of that description. Annotate that inner name separately.
- Do not label individual amino acid letters within a variant code as chemicals.
- The adjective “mutant” alone is insufficient. If “mutant p53” denotes a protein product, label the protein phrase. Mark any explicitly named sequence change separately.

### Chemical or protein

Classify a therapeutic agent according to what the name denotes. Small molecules, metabolites, ions and chemical drug classes are in scope for `chemical`. Use `protein` for a named antibody or replacement enzyme when the mention identifies the protein. Exclude nucleic acids from `chemical`. Generic words such as “drug”, “compound” and “medication” alone do not identify a specific chemical.

## Span boundaries and nesting

1. **Find the outer span.** Select the longest continuous expression that names a medically meaningful entity. Include modifiers that define the entity or subtype. Exclude surrounding prose and punctuation that falls outside the name.
2. **Inspect the inner spans.** Within the outer span, mark each shorter expression that independently denotes one of the seven entity types. Repeat until no additional meaningful entity remains. Inner and outer labels may be identical.
3. **Check each component.** A modifier or a generic head word does not automatically form a separate entity. In “CFTR gene”, mark `CFTR`. In “BRCA1 mutations”, mark both the entire phrase and `BRCA1`.
4. **Check coordinated expressions.** When shared words would otherwise make a mention discontinuous, use one continuous span covering the complete expression. Preserve any independently meaningful inner mentions. Do not insert omitted words into the source text.
5. **Check full names and abbreviations.** When both appear, mark each separately. Leave surrounding parentheses outside the abbreviation span. An outer entity may contain parentheses when they lie inside the complete expression.

### Worked examples from HDN-Rare

Each row shows selected mentions from a sentence. The `sent_id` values identify records in `HDN-Rare_Mention_Span`. The examples illustrate decisions in their original context.

| Split | `sent_id` | PMID | Annotation decision |
| --- | --- | --- | --- |
| train | `608-6` | 30552672 | Mark `familial breast cancers` and the inner `breast cancers` as `disease`. Mark `BRCA1 mutations` as `mutation` and `BRCA1` as `gene`. |
| train | `72-0` | 29690908 | Mark `Adenosine deaminase deficiency` as `rare disease` and the enzyme `Adenosine deaminase` as `protein`. |
| train | `375-0` | 38845412 | Mark `SCN8A self-limited infantile epilepsy` and `self-limited infantile epilepsy` as `rare disease`. Mark `SCN8A` as `gene` and the inner `epilepsy` as `disease`. |
| train | `722-1` | 25439728 | Mark `epilepsy` as `symptom` where it occurs among associated clinical findings. |
| train | `759-3` | 35716351 | Use one `rare disease` span for `Alström and Bardet-Biedl syndromes`, including the shared head word. |
| train | `938-1` | 27749582 | Mark `Common variable immunodeficiency` and `CVID` separately as `rare disease`. |
| train | `295-0` | 32153386 | Mark `CFTR Modulators` as `chemical` and its target `CFTR` as `protein`. |
| train | `295-6` | 32153386 | Mark `CFTR` as `gene` in “CFTR gene” and again inside the `mutation` span `CFTR mutations`. |
| train | `843-1` | 33706890 | Mark `Parathyroid hormone` as `protein` and both `calcium` and `phosphate` as `chemical`. |
| dev | `482-3` | 19370764 | Mark each of `p.T286M`, `p.W111X` and `c.610-2A>G` as a separate `mutation`. |

### Reading token offsets

In `HDN-Rare_Mention_Span`, offsets are token indices. The start is zero-based and the end is exclusive. For training sentence `500-0` (PMID 26615982), the tokens are `["MCM3AP", "and", "POMP", "Mutations"]`.

| Mention | `entity_type` | `start` | `end` |
| --- | --- | ---: | ---: |
| MCM3AP and POMP Mutations | `mutation` | 0 | 4 |
| MCM3AP | `gene` | 0 | 1 |
| POMP | `gene` | 2 | 3 |

The matching record in `HDN-Rare_Entity_List` has `orig_id` equal to `500_sent_1`. `HDN-Rare_Mention_Span` numbers sentences from zero and `HDN-Rare_Entity_List` numbers them from one. Use document and sentence identifiers to align the records, since file order can differ.

## Final review

- Read each sentence again for missed mentions, including passages with no pre-annotations.
- Verify the text, boundaries and type of each mention against the abstract.
- Check ambiguous symbols, disease synonyms and the role of clinical findings in context.
- Inspect long phrases for nested mentions, shared modifiers and separately expressed abbreviations.
- Discuss outstanding differences and refer only unresolved decisions to the expert.
