#!/usr/bin/env python3
"""Restore HDN-Rare locally from PubMed or an authorized local snapshot (Python 3.9+)."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen
import xml.etree.ElementTree as ET


SPLITS = ("train", "dev", "test")
TYPES = ("chemical", "disease", "gene", "mutation", "protein", "rare_disease", "symptom")
SCHEMA = "hdn-rare-offsets-v1"
EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_file(path):
    with path.open(encoding="utf-8") as f:
        if path.suffix == ".jsonlines":
            return [json.loads(line) for line in f if line.strip()]
        return json.load(f)


def write_file(path, data, *, original=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".jsonlines":
        text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data)
    else:
        text = json.dumps(data, ensure_ascii=False, indent=2)
        if not original or path.parent.name == "HDN-Rare_Linked":
            text += "\n"
    path.write_bytes(text.encode("utf-8"))


def formats(split):
    return (Path("HDN-Rare_Entity_List", split + ".json"),
            Path("HDN-Rare_Mention_Span", split + ".jsonlines"))


def document_text(title, abstract, meta):
    text = title + " " + abstract
    if (len(title) == meta["title_length"] and len(abstract) == meta["abstract_length"]
            and digest(text.encode("utf-8")) == meta["text_sha256"]):
        return title, abstract
    return None


def decode_article(article, meta):
    """Accept a rendering only when it matches the exact source document hash."""
    title = article.find("ArticleTitle")
    parts = article.findall("Abstract/AbstractText")
    if title is None or not parts:
        return None
    # Some historical titles stopped at the first inline XML tag.
    titles = {"".join(title.itertext()), title.text or ""}
    titles.update(t[:meta["title_length"]] for t in list(titles))
    # The original collector traversed node.text and node.tail in preorder.
    # Standard XML order differs for some nested superscripts and subscripts.
    abstracts = {
        "\n".join("".join(node.itertext()).strip() for node in parts),
        "\n".join("".join((child.text or "") + (child.tail or "")
                          for child in node.iter()).strip() for node in parts),
    }
    for ti in titles:
        for ab in abstracts:
            restored = document_text(ti, ab, meta)
            if restored:
                return restored
    # Two historical records differ from EFetch in section heading layout.
    # Do not allow any change that fails to recreate the original hash.
    for ti in titles:
        for ab in abstracts:
            if meta["PMID"] == "35061553" and ab.startswith("Purpose"):
                ab = ab[len("Purpose"):]
                for heading in ("Methods", "Results", "Conclusion"):
                    ab = ab.replace(heading, "\n", 1)
            elif meta["PMID"] == "38551323":
                ab = "SUMMARY" + ab
            else:
                continue
            restored = document_text(ti, ab, meta)
            if restored:
                return restored
    return None


def parse_xml(raw, metadata):
    root = ET.fromstring(raw)
    require(root.tag == "PubmedArticleSet", "Unexpected PubMed response")
    results = {}
    for citation in root.findall("PubmedArticle/MedlineCitation"):
        pmid = citation.findtext("PMID")
        if pmid in metadata:
            article = citation.find("Article")
            results[pmid] = decode_article(article, metadata[pmid]) if article is not None else None
    return results


def fetch_batch(ids, email=None):
    params = {"db": "pubmed", "id": ",".join(ids), "retmode": "xml",
              "tool": "hdn_rare_reconstruction"}
    if email:
        params["email"] = email
    url = EFETCH + "?" + urlencode(params, safe=",")
    for attempt in range(4):
        time.sleep(0.45 if attempt == 0 else 2 ** attempt)
        try:
            try:
                with urlopen(url, timeout=50) as response:
                    raw = response.read()
            except URLError as exc:
                # Use the platform trust store via curl if Python has no matching CA.
                if not isinstance(exc.reason, ssl.SSLCertVerificationError) or not shutil.which("curl"):
                    raise
                raw = subprocess.run(
                    ["curl", "-q", "--compressed", "-fsSL", "--proto", "=https",
                     "--proto-redir", "=https", "--max-time", "50", "--", url],
                    stdout=subprocess.PIPE, check=True,
                ).stdout
            require(ET.fromstring(raw).tag == "PubmedArticleSet", "Unexpected EFetch response")
            return raw
        except (OSError, subprocess.CalledProcessError, ET.ParseError, ValueError) as exc:
            if attempt == 3:
                raise RuntimeError(f"PubMed request failed for batch starting at {ids[0]}: {exc}") from exc


def load_documents(metadata, args):
    docs = {}
    if args.source_json:
        for row in read_file(args.source_json):
            pmid = str(row["PMID"])
            if pmid in metadata:
                docs[pmid] = document_text(row["title"], row["abstract"], metadata[pmid])
    elif args.xml_dir:
        for path in sorted(args.xml_dir.glob("*.xml")):
            docs.update(parse_xml(path.read_bytes(), metadata))
    else:
        pmids = sorted(metadata, key=int)
        for start in range(0, len(pmids), 60):
            batch = pmids[start:start + 60]
            cache = None
            if args.cache_dir:
                args.cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
                cache = args.cache_dir / (digest(",".join(batch).encode()) + ".xml")
            if cache and cache.is_file():
                raw = cache.read_bytes()
            else:
                raw = fetch_batch(batch, args.email)
                if cache:
                    cache.write_bytes(raw)
            found = parse_xml(raw, metadata)
            # Retry a record omitted from a batch once on its own.
            for pmid in batch:
                if pmid not in found:
                    found.update(parse_xml(fetch_batch([pmid], args.email), metadata))
            docs.update(found)
            print(f"PubMed: {start + len(batch)}/{len(pmids)}", flush=True)

    missing = sorted(set(metadata) - docs.keys())
    mismatched = sorted(k for k, v in docs.items() if v is None)
    if missing or mismatched:
        raise ValueError(
            f"Missing PMIDs ({len(missing)}): {', '.join(missing)}\n"
            f"Changed source PMIDs ({len(mismatched)}): {', '.join(mismatched)}\n"
            "No output written. Check the source version or use a matching local snapshot."
        )
    return docs


def slice_text(text, start, end):
    require(0 <= start < end <= len(text), f"Invalid character span [{start}, {end})")
    return text[start:end]


def display_text(text, mention):
    """Preserve original annotation spelling without storing any source strings."""
    chars = list(text)
    for i in mention.get("swap_case", []):
        chars[i] = chars[i].swapcase()
    for i in reversed(mention.get("omit_spaces", [])):
        require(chars[i] == " ", "Invalid space adjustment")
        del chars[i]
    return "".join(chars) + " " * mention.get("trailing_spaces", 0)


def sentence(row, docs):
    title, abstract = docs[row["source_pmid"]]
    return slice_text(title + " " + abstract, row["sentence_start"], row["sentence_end"])


def restore_list(row, docs):
    text = sentence(row, docs)
    entities = []
    for ent in row["entities"]:
        surface = slice_text(text, ent["start"], ent["end"])
        entities.append({"entity": display_text(surface, ent), "entity_type": ent["entity_type"]})
    return {"text": text, "orig_id": row["orig_id"], "source_pmid": row["source_pmid"],
            "source_doi": row["source_doi"], "entities": entities}


def restore_spans(row, docs, lookup):
    text = sentence(row, docs)
    offsets = row["token_offsets"]
    tokens = [slice_text(text, a, b) for a, b in offsets]
    mentions = []
    for ent in row["entity_mentions"]:
        i, j = ent["start"], ent["end"]
        require(0 <= i < j <= len(tokens), f"Invalid token span in {row['sent_id']}")
        raw = slice_text(text, offsets[i][0], offsets[j - 1][1])
        name = display_text(raw, ent)
        tag = ent["entity_type"]
        mentions.append({"start": i, "end": j, "entity_type": tag, "text": name})
        lookup[(row["source_pmid"], row["sent_id"], i, j, tag, len(mentions) - 1)] = name
    return {"tokens": tokens, "doc_id": row["doc_id"], "sent_id": row["sent_id"],
            "source_pmid": row["source_pmid"], "source_doi": row["source_doi"],
            "entity_mentions": mentions}


def restore_links(rows, entity_type, lookup):
    for row in rows:
        names = {
            lookup[(src["source_pmid"], loc["sent_id"], loc["start"], loc["end"],
                    entity_type, loc.pop("mention_index"))]
            for src in row["sources"] for loc in src["occurrences"]
        }
        require(len(names) == 1, f"Inconsistent provenance for {entity_type} link")
        yield {"original_text": names.pop(), **row}


def restore(root, output, metadata, docs, manifest):
    lookup = {}
    for split in SPLITS:
        a, b = formats(split)
        write_file(output / a, [restore_list(r, docs) for r in read_file(root / a)], original=True)
        write_file(output / b, [restore_spans(r, docs, lookup) for r in read_file(root / b)], original=True)
    for kind in TYPES:
        path = Path("HDN-Rare_Linked", kind + ".json")
        rows = restore_links(read_file(root / path), kind.replace("_", " "), lookup)
        write_file(output / path, list(rows), original=True)

    for name, expected in manifest["restored_sha256"].items():
        require(digest((output / name).read_bytes()) == expected, f"Reconstruction mismatch: {name}")
    write_file(output / "pubmed_annotated.json", [
        {"PMID": pid, "DOI": r["DOI"], "title": docs[pid][0], "abstract": docs[pid][1],
         "disease_name": r["disease_name"], "doc_id": r["doc_id"], "split": r["split"]}
        for pid, r in metadata.items()
    ])
    shutil.copyfile(root / "ORDO.csv", output / "ORDO.csv")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("."), help="Directory containing manifest.json")
    parser.add_argument("--output-dir", type=Path, help="New directory, default is a sibling of the release")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--source-json", type=Path, help="Local PubMed JSON list with PMID, title and abstract")
    inputs.add_argument("--xml-dir", type=Path, help="Directory of previously downloaded EFetch XML batches")
    inputs.add_argument("--cache-dir", type=Path, help="Private XML cache outside the published dataset")
    parser.add_argument("--email", default=os.environ.get("NCBI_EMAIL"), help="Contact email for NCBI")
    args = parser.parse_args()
    root = args.data_dir.resolve()
    out = (args.output_dir or root.parent / "HDN-Rare-reconstructed").resolve()
    require(not out.exists(), f"Choose a new output directory. Already exists: {out}")
    require(root not in out.parents, "Keep reconstructed text outside the release directory")
    if args.cache_dir:
        require(not args.cache_dir.resolve().is_relative_to(root), "Keep the XML cache outside the release")
    manifest = read_file(root / "manifest.json")
    require(manifest["schema"] == SCHEMA, "Unsupported dataset layout")
    for name, checksum in manifest["release_sha256"].items():
        require(digest((root / name).read_bytes()) == checksum, f"Damaged release file: {name}")
    metadata = {r["PMID"]: r for r in read_file(root / "literature_metadata.json") if r["is_annotated"]}
    require(len(metadata) == manifest["counts"]["annotated_documents"], "PMID count mismatch")
    docs = load_documents(metadata, args)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as work:
        stage = Path(work) / "restored"
        restore(root, stage, metadata, docs, manifest)
        stage.rename(out)
    print(f"Verified {len(docs)} articles and {len(manifest['restored_sha256'])} files: {out}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, RuntimeError, ET.ParseError) as exc:
        sys.exit(f"Reconstruction failed: {exc}")
