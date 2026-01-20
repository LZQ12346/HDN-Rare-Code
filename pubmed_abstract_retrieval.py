import requests
import time
import json
import os
import pandas as pd
from xml.etree import ElementTree as ET
from datetime import datetime

def parse_pubmed_article(xml_element, disease_name=None):
    """Parses XML data for a single PubMed article."""
    root = xml_element
    rec = {'query_disease': disease_name}

    # PMID
    pmid_elem = root.find('.//PMID')
    rec['PMID'] = pmid_elem.text if pmid_elem is not None else None

    # Title
    title_elem = root.find('.//ArticleTitle')
    rec['Title'] = title_elem.text if title_elem is not None else None

    # Abstract (Handling multiple AbstractText sections)
    abs_elems = root.findall('.//Abstract/AbstractText')
    if abs_elems:
        abs_texts = []
        for a in abs_elems:
            text_parts = []
            for t in a.iter():
                if t.text:
                    text_parts.append(t.text)
                if t.tail:
                    text_parts.append(t.tail)
            abs_text = ''.join(text_parts).strip()
            abs_texts.append(abs_text)
        rec['Abstract'] = "\n".join(abs_texts)
    else:
        rec['Abstract'] = None

    # DOI
    doi_elem = root.find('.//ArticleIdList/ArticleId[@IdType="doi"]')
    rec['DOI'] = doi_elem.text if doi_elem is not None else None

    # Authors
    authors = []
    for au in root.findall('.//AuthorList/Author'):
        last = au.find('LastName')
        fore = au.find('ForeName')
        initials = au.find('Initials')
        orcid = au.find('Identifier[@Source="ORCID"]')
        affs = [aff.text for aff in au.findall('AffiliationInfo/Affiliation')]
        author_dict = {
            'LastName': last.text if last is not None else None,
            'ForeName': fore.text if fore is not None else None,
            'Initials': initials.text if initials is not None else None,
            'ORCID': orcid.text if orcid is not None else None,
            'Affiliations': affs
        }
        authors.append(author_dict)
    rec['Authors'] = authors

    # Journal Info
    journal_elem = root.find('.//Journal/Title')
    rec['Journal'] = journal_elem.text if journal_elem is not None else None
    iso_abbrev = root.find('.//Journal/ISOAbbreviation')
    rec['Journal_ISOAbbreviation'] = iso_abbrev.text if iso_abbrev is not None else None

    # Publication Date
    pubdate = root.find('.//PubDate')
    if pubdate is not None:
        y = pubdate.find('Year')
        m = pubdate.find('Month')
        d = pubdate.find('Day')
        rec['PubDate'] = {
            'Year': y.text if y is not None else None,
            'Month': m.text if m is not None else None,
            'Day': d.text if d is not None else None
        }
    else:
        rec['PubDate'] = None

    # Keywords
    keywords = [kw.text for kw in root.findall('.//KeywordList/Keyword')]
    rec['Keywords'] = keywords

    # Publication Types
    pubtypes = [pt.text for pt in root.findall('.//PublicationTypeList/PublicationType')]
    rec['PublicationTypes'] = pubtypes

    # Language
    lang_elem = root.find('.//Language')
    rec['Language'] = lang_elem.text if lang_elem is not None else None

    return rec


def search_and_fetch_pubmed(disease_name, max_articles=100, api_key=None):
    """Searches and fetches metadata for specified diseases via NCBI E-utilities."""

    print(f"Processing disease: {disease_name}")
    BASE_ES = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    BASE_FETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"

    try:
        # Construct search query
        term = f'"{disease_name}"[tiab] AND (protein*[tiab] OR mutation*[tiab] OR "mutant"[tiab] OR "mutations"[tiab] OR drug*[tiab])'

        # ESearch: Get PMIDs
        params_es = {
            "db": "pubmed",
            "term": term,
            "retmode": "json",
            "retmax": max_articles,
            "sort": "relevance",
            "mindate": '2000',
            "maxdate": "2025/09"
        }

        if api_key:
            params_es["api_key"] = api_key

        print(f"  Searching literature...")
        resp_es = requests.get(BASE_ES, params=params_es, timeout=30)
        resp_es.raise_for_status()

        data_es = resp_es.json()
        pmids = data_es["esearchresult"]["idlist"]

        if not pmids:
            print(f"  No relevant literature found.")
            return []

        print(f"  Found {len(pmids)} articles. Fetching details...")

        # EFetch: Pull metadata
        params_fetch = {
            "db": "pubmed",
            "id": ",".join(pmids),
            "rettype": "abstract",
            "retmode": "xml"
        }

        if api_key:
            params_fetch["api_key"] = api_key

        resp_fetch = requests.post(BASE_FETCH, data=params_fetch, timeout=60)
        resp_fetch.raise_for_status()

        # Parse XML
        root = ET.fromstring(resp_fetch.text)
        articles = []

        for article in root.findall(".//PubmedArticle"):
            article_data = parse_pubmed_article(article, disease_name=disease_name)
            articles.append(article_data)

        print(f"  Successfully retrieved {len(articles)} articles.")
        return articles

    except requests.exceptions.RequestException as e:
        print(f"  Network request error: {e}")
        return None
    except ET.ParseError as e:
        print(f"  XML parsing error: {e}")
        return None
    except Exception as e:
        print(f"  Unexpected error during processing: {e}")
        return None


def load_csv_data(file_path):
    """Loads CSV data with multiple encoding support."""
    try:
        encodings = ['utf-8', 'gbk', 'utf-8-sig', 'latin-1']
        df = None

        for encoding in encodings:
            try:
                print(f"Attempting to read CSV with {encoding} encoding...")
                df = pd.read_csv(file_path, encoding=encoding)
                print(f"Success. Loaded {len(df)} rows.")
                break
            except UnicodeDecodeError:
                continue
        
        if df is None:
            raise Exception("Failed to read CSV with supported encodings.")
        return df
    except Exception as e:
        print(f"Error loading CSV: {e}")
        return None


def check_existing_files(output_dir):
    """Checks for existing JSON result files for resuming tasks."""
    existing_files = {}
    if os.path.exists(output_dir):
        json_files = [f for f in os.listdir(output_dir) if f.endswith('.json') and f != 'all_results.json']
        for json_file in json_files:
            disease_key = json_file.replace('.json', '')
            existing_files[disease_key] = os.path.join(output_dir, json_file)
        print(f"Found {len(existing_files)} existing result files.")
    return existing_files


def load_existing_results(existing_files):
    """Loads data from existing result files."""
    results = {}
    for disease_key, file_path in existing_files.items():
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, dict):
                    disease_name = list(data.keys())[0]
                    results[disease_name] = data[disease_name]
                    print(f"  Loaded: {disease_name} ({len(results[disease_name])} articles)")
        except Exception as e:
            print(f"  Failed to load {disease_key}: {e}")
    return results


def create_safe_filename(name):
    """Sanitizes strings for safe filenames."""
    return "".join([c if c.isalnum() else "_" for c in name])


def main():
    print("=" * 60)
    print("PubMed Batch Retrieval Tool (E-utilities API)")
    print("=" * 60)

    csv_file = '../ORDO.csv'
    if not os.path.exists(csv_file):
        print(f"Error: File {csv_file} not found.")
        return

    df = load_csv_data(csv_file)
    if df is None: return

    print("\nCSV Columns identified:")
    for i, col in enumerate(df.columns):
        print(f"  {i}: {col}")

    # Column configuration
    disease_col = df.columns[1]
    count_col = df.columns[2]

    api_key = None # Set your NCBI API Key here
    if not api_key:
        print("Warning: No API Key provided. Request rate will be limited.")

    max_articles = 100
    valid_diseases = df[pd.to_numeric(df[count_col], errors='coerce') > 0]
    print(f"\nFiltered {len(valid_diseases)} diseases for processing.")

    # Directory Management
    existing_dirs = [d for d in os.listdir('.') if d.startswith('pubmed_results_ORDO_') and os.path.isdir(d)]
    if existing_dirs:
        existing_dirs.sort(reverse=True)
        print("Existing result directories found:")
        for i, d in enumerate(existing_dirs[:5]):
            print(f"  {i}: {d}")
        
        choice = input("\nUse existing directory to resume? (Enter ID or press Enter for new): ").strip()
        if choice.isdigit() and int(choice) < len(existing_dirs):
            output_dir = existing_dirs[int(choice)]
        else:
            output_dir = f"pubmed_results_ORDO_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            os.makedirs(output_dir, exist_ok=True)
    else:
        output_dir = f"pubmed_results_ORDO_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        os.makedirs(output_dir, exist_ok=True)

    print(f"Output directory: {output_dir}")
    existing_files = check_existing_files(output_dir)
    results = load_existing_results(existing_files) if existing_files else {}

    success_count = len(results)
    processed_diseases = set(results.keys())

    try:
        for idx, (_, row) in enumerate(valid_diseases.iterrows()):
            disease_name = row[disease_col]
            if disease_name in processed_diseases:
                continue

            safe_name = create_safe_filename(disease_name)
            single_result_file = os.path.join(output_dir, f"{safe_name}.json")

            articles = search_and_fetch_pubmed(disease_name, max_articles, api_key)

            if articles is not None:
                results[disease_name] = articles
                processed_diseases.add(disease_name)
                success_count += 1
                with open(single_result_file, 'w', encoding='utf-8') as f:
                    json.dump({disease_name: articles}, f, indent=2, ensure_ascii=False)
            
            # API Throttle Control
            time.sleep(0.3 if not api_key else 0.1)

    except KeyboardInterrupt:
        print("\nProcess interrupted by user.")
    except Exception as e:
        print(f"\nCritical Error: {e}")
    finally:
        if results:
            final_output = os.path.join(output_dir, "all_results.json")
            with open(final_output, 'w', encoding='utf-8') as f:
                json.dump(results, f, indent=2, ensure_ascii=False)
            print(f"\nFinished. Results saved to: {final_output}")
            print(f"Successfully processed {success_count}/{len(valid_diseases)} diseases.")
        else:
            print("\nNo data retrieved.")

if __name__ == "__main__":
    main()
