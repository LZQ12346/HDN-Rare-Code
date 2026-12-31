#!/usr/bin/env python3
"""Build the text-free HDN-Rare release from the private project snapshot."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import shutil
import tempfile

from reconstruct_dataset import (SCHEMA, SPLITS, TYPES, digest, formats, read_file,
                                 require, restore, write_file, display_text)


def scan(text, segments, ref):
    """Require exhaustive, ordered coverage of all non-whitespace characters."""
    offset = 0
    for part in segments:
        start = text.find(part, offset)
        require(part and start >= offset and not text[offset:start].strip(),
                f"Cannot align segment at {offset} in {ref}")
        offset = start + len(part)
        yield start, offset
    require(not text[offset:].strip(), f"Uncovered suffix in {ref}")


def spelling(raw, name):
    """Encode case and whitespace differences in the labels as numerical metadata."""
    changes = {}
    flips, skips = [], []
    i = 0
    for pos, c in enumerate(raw):
        if i < len(name) and name[i] == c:
            i += 1
        elif i < len(name) and name[i] == c.swapcase():
            flips.append(pos)
            i += 1
        elif c == " ":
            skips.append(pos)
        else:
            raise ValueError("Unrecognized entity spelling change")
    if flips:
        changes["swap_case"] = flips
    if skips:
        changes["omit_spaces"] = skips
    if i < len(name):
        changes["trailing_spaces"] = len(name) - i
    require(display_text(raw, changes) == name, "Cannot preserve original entity spelling")
    return changes


def encode_pair(row, span, doc, start, end):
    k, n = span["sent_id"].split("-")
    name = row["orig_id"]
    require(name == f"{k}_sent_{int(n)+1}" and span["doc_id"] == k, f"ID mismatch: {name}")
    for key in ("source_pmid", "source_doi"):
        require(row[key] == span[key], f"Provenance mismatch: {name}")
    pid = row["source_pmid"]
    require(pid == doc["PMID"] and row["source_doi"] == doc["DOI"], f"Wrong publication: {name}")
    base = len(doc["title"]) + 1
    offsets = {
        "source_pmid": pid, "source_doi": row["source_doi"],
        "sentence_start": start, "sentence_end": end,
        "abstract_start": max(0, start - base) if end > base else None,
        "abstract_end": end - base if end > base else None,
    }
    text = row["text"]
    tokens = list(scan(text, span["tokens"], name))
    labels = row["entities"]
    mentions = span["entity_mentions"]
    require(len(labels) == len(mentions), f"Inconsistent entity count: {name}")
    entities, spans = [], []
    for label, mention in zip(labels, mentions):
        i, j, tag = mention["start"], mention["end"], mention["entity_type"]
        require(0 <= i < j <= len(tokens) and tag == label["entity_type"], f"Invalid mention: {name}")
        a, b = tokens[i][0], tokens[j - 1][1]
        raw = text[a:b]
        entities.append({"start": a, "end": b, "entity_type": tag, **spelling(raw, label["entity"])})
        spans.append({"start": i, "end": j, "entity_type": tag, **spelling(raw, mention["text"])})
    return ({"orig_id": name, **offsets, "entities": entities},
            {"doc_id": k, "sent_id": span["sent_id"], **offsets,
             "token_offsets": tokens, "entity_mentions": spans})


def encode_split(source, output, split, articles, selected, counts):
    list_path, span_path = formats(split)
    rows, spans = read_file(source / list_path), read_file(source / span_path)
    by_id = {r["sent_id"]: r for r in spans}
    require(len(by_id) == len(spans) == len(rows), f"Sentence count mismatch: {split}")
    docs = defaultdict(list)
    for row in rows:
        doc_id, number = row["orig_id"].rsplit("_sent_", 1)
        docs[doc_id].append((int(number), row))

    encoded, indexed = {}, {}
    for key, sentences in docs.items():
        sentences.sort(key=lambda x: x[0])
        require([n for n, _ in sentences] == list(range(1, len(sentences)+1)), f"Bad sentence IDs: {key}")
        pid = sentences[0][1]["source_pmid"]
        require(pid not in selected, f"Duplicate document or cross-split PMID: {pid}")
        doc = articles[pid]
        text = doc["title"] + " " + doc["abstract"]
        positions = list(scan(text, (r["text"] for _, r in sentences), pid))
        selected[pid] = {
            "doc_id": key, "split": split, "title_length": len(doc["title"]),
            "abstract_length": len(doc["abstract"]), "text_sha256": digest(text.encode("utf-8")),
        }
        for (n, row), (start, end) in zip(sentences, positions):
            sid = f"{key}-{n-1}"
            a, b = encode_pair(row, by_id[sid], doc, start, end)
            encoded[row["orig_id"]] = a
            indexed[sid] = b
            counts["sentences"] += 1
            counts["tokens"] += len(b["token_offsets"])
            counts["mentions"] += len(a["entities"])
    # The two formats can order the documents differently.
    write_file(output / list_path, [encoded[r["orig_id"]] for r in rows])
    write_file(output / span_path, [indexed[r["sent_id"]] for r in spans])
    return [list_path, span_path]


def build(source, output):
    corpus = read_file(source / "pubmed_rare_disease_abstracts_2025_9.json")
    articles = {r["PMID"]: r for r in corpus}
    require(len(articles) == len(corpus), "Duplicate PMID")
    selected, files, counts = {}, [], Counter()
    for split in SPLITS:
        files.extend(encode_split(source, output, split, articles, selected, counts))
    # A span can have more than one annotation with different surface casing.
    mention_index = {}
    for split in SPLITS:
        for r in read_file(source / formats(split)[1]):
            for i, m in enumerate(r["entity_mentions"]):
                mention_index[(r["sent_id"], m["start"], m["end"], m["entity_type"], m["text"])] = i
    for kind in TYPES:
        rel = Path("HDN-Rare_Linked", kind + ".json")
        rows = read_file(source / rel)
        for row in rows:
            require(row.get("sources"), f"Missing provenance in {rel}")
            surface = row.pop("original_text")
            for src in row["sources"]:
                for occ in src["occurrences"]:
                    key = (occ["sent_id"], occ["start"], occ["end"], kind.replace("_", " "), surface)
                    occ["mention_index"] = mention_index[key]
        write_file(output / rel, rows)
        counts["normalization_records"] += len(rows)
        files.append(rel)

    metadata = []
    for pid, row in articles.items():
        fields = {k: row[k] for k in ("PMID", "DOI", "PubDate", "disease_name", "relativity_score")}
        fields["citation_count"] = row["citation_info"]["citationCount"]
        fields["is_annotated"] = pid in selected
        fields.update(selected.get(pid, {}))
        metadata.append(fields)
    write_file(output / "literature_metadata.json", metadata)
    shutil.copyfile(source / "ORDO.csv", output / "ORDO.csv")
    counts.update({"candidate_documents": len(corpus), "annotated_documents": len(selected)})
    manifest = {
        "schema": SCHEMA, "counts": dict(counts),
        "coordinate_system": "Zero-based Unicode code points, end exclusive. Document = title + U+0020 + abstract.",
        "release_sha256": {p.relative_to(output).as_posix(): digest(p.read_bytes())
                           for p in sorted(output.rglob("*")) if p.is_file()},
        "restored_sha256": {p.as_posix(): digest((source / p).read_bytes()) for p in files},
    }
    write_file(output / "manifest.json", manifest)
    # Reject any release that changes a sentence, token, label, order or link.
    with tempfile.TemporaryDirectory(dir=output.parent) as check:
        subset = {r["PMID"]: r for r in metadata if r["is_annotated"]}
        docs = {p: (articles[p]["title"], articles[p]["abstract"]) for p in subset}
        restore(output, Path(check), subset, docs, manifest)
    print("Verified round trip:", dict(counts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    src, out = args.source_dir.resolve(), args.output_dir.resolve()
    require(not out.exists() and src not in out.parents, "Choose a new directory outside the source")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "release"
        build(src, stage)
        stage.rename(out)


if __name__ == "__main__":
    main()
