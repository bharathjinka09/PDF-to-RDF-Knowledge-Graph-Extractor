import argparse
import os
import re
from pathlib import Path
from typing import List, Tuple

from dotenv import load_dotenv
from openai import OpenAI
from pypdf import PdfReader
from pyshacl import validate
from rdflib import Graph

load_dotenv()

PREFIX_HEADER = """
@prefix ex: <http://example.org/ontology#> .
@prefix res: <http://example.org/resource#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
"""


def build_client() -> Tuple[OpenAI, str]:
    client = OpenAI(
        base_url=os.getenv("LLM_BASE_URL", "http://localhost:11434/v1"),
        api_key=os.getenv("LLM_API_KEY", "ollama"),
    )
    model_name = os.getenv("LLM_MODEL", "qwen3.5:4b")
    return client, model_name


def load_and_chunk_pdf(pdf_path: str, chunk_size: int = 1200, overlap: int = 200) -> List[str]:
    reader = PdfReader(pdf_path)
    full_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    full_text = re.sub(r"\s+", " ", full_text).strip()

    chunks: List[str] = []
    start = 0
    while start < len(full_text):
        end = start + chunk_size
        chunks.append(full_text[start:end])
        start += chunk_size - overlap
    return chunks


def extract_turtle_triples(
    client: OpenAI,
    model_name: str,
    ontology_ttl: str,
    chunk: str,
    chunk_id: int,
) -> str:
    system_prompt = f"""You are a Knowledge Graph Engineer.
Extract facts from the provided text strictly following this RDF/OWL ontology:

{ontology_ttl}

Rules:
1. Output ONLY valid RDF Turtle triples (no markdown fences, no explanations).
2. Do NOT repeat @prefix declarations; assume ex:, res:, rdfs:, xsd: are already defined.
3. Create clean CamelCase or snake_case URIs under `res:` for entities.
4. Always include `a ex:ClassName` and `rdfs:label "Human Readable Name"` (plain string) for EVERY entity—even objects of relationships.
5. Only extract relationships supported by the ontology. Do not invent facts."""

    response = client.chat.completions.create(
        model=model_name,
        temperature=0.0,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Chunk {chunk_id}:\n{chunk}"},
        ],
    )

    raw_output = response.choices[0].message.content or ""
    cleaned = re.sub(r"^```(?:turtle|ttl)?\s*", "", raw_output.strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned.strip())
    return cleaned


def validate_with_shacl(
    data_graph: Graph,
    shacl_graph: Graph,
    ont_graph: Graph,
) -> Tuple[bool, str]:
    conforms, _results_graph, results_text = validate(
        data_graph=data_graph,
        shacl_graph=shacl_graph,
        ont_graph=ont_graph,
        inference="rdfs",
        abort_on_first=False,
        allow_infos=False,
        allow_warnings=False,
        meta_shacl=False,
        advanced=True,
    )
    return conforms, results_text


def pdf_to_rdf(
    pdf_path: str,
    ontology_path: str,
    shapes_path: str,
    output_ttl: str,
    chunk_size: int = 1200,
    overlap: int = 200,
) -> Graph:
    client, model_name = build_client()
    ontology_ttl = Path(ontology_path).read_text(encoding="utf-8")
    shacl_ttl = Path(shapes_path).read_text(encoding="utf-8")

    ont_graph = Graph().parse(data=ontology_ttl, format="turtle")
    shacl_graph = Graph().parse(data=shacl_ttl, format="turtle")

    master_graph = Graph()
    master_graph += ont_graph

    chunks = load_and_chunk_pdf(pdf_path, chunk_size=chunk_size, overlap=overlap)
    print(f"Split '{pdf_path}' into {len(chunks)} chunks (model: {model_name}).")

    for i, chunk in enumerate(chunks, start=1):
        print(f"Processing chunk {i}/{len(chunks)}...")
        ttl_body = extract_turtle_triples(client, model_name, ontology_ttl, chunk, i)
        candidate_ttl = f"{PREFIX_HEADER}\n{ttl_body}"

        chunk_graph = Graph()
        try:
            chunk_graph.parse(data=candidate_ttl, format="turtle")
        except Exception as exc:
            print(f"  ✗ Invalid Turtle syntax in chunk {i}, skipping. Error: {exc}")
            continue

        conforms, report_text = validate_with_shacl(chunk_graph, shacl_graph, ont_graph)
        if not conforms:
            print(f"  ✗ SHACL validation failed for chunk {i}, skipping merge.")
            print(f"    Report:\n{report_text}")
            continue

        master_graph += chunk_graph
        print(f"  ✓ Validated & merged {len(chunk_graph)} triples.")

    master_graph.serialize(destination=output_ttl, format="turtle")
    print(f"\nDone! Saved {len(master_graph)} total triples to '{output_ttl}'.")
    return master_graph


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract RDF triples from a PDF and validate them with SHACL."
    )
    parser.add_argument("--pdf", default="data/sample.pdf", help="Path to input PDF file.")
    parser.add_argument("--ontology", default="ontology/ontology.ttl", help="Path to ontology Turtle file.")
    parser.add_argument("--shapes", default="ontology/shapes.ttl", help="Path to SHACL shapes Turtle file.")
    parser.add_argument("--output", default="output_graph.ttl", help="Output Turtle file path.")
    parser.add_argument("--chunk-size", type=int, default=1200, help="Characters per chunk.")
    parser.add_argument("--overlap", type=int, default=200, help="Character overlap between chunks.")
    args = parser.parse_args()

    if not Path(args.pdf).exists():
        raise FileNotFoundError(f"Input PDF not found: {args.pdf}")

    pdf_to_rdf(
        pdf_path=args.pdf,
        ontology_path=args.ontology,
        shapes_path=args.shapes,
        output_ttl=args.output,
        chunk_size=args.chunk_size,
        overlap=args.overlap,
    )


if __name__ == "__main__":
    main()
