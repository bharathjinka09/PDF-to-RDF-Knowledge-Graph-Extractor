# PDF-to-RDF Knowledge Graph Extractor (with SHACL Validation)

A Python pipeline that chunks PDF documents, extracts RDF triples in **Turtle (`.ttl`)** format using an LLM (OpenAI or local Ollama), validates syntax with `rdflib`, and enforces Closed-World schema rules with **`pyshacl`** before merging triples into a master knowledge graph.

## Features

- **PDF Chunking:** Extracts text with `pypdf` and splits it into overlapping chunks.
- **Ontology-Guided Extraction:** Prompts an LLM to emit RDF triples strictly aligned to `ontology/ontology.ttl`.
- **Two-Stage Validation:**
  1. **Syntax check** via `rdflib` (`Graph.parse()`).
  2. **Structural / SHACL check** via `pyshacl` against `ontology/shapes.ttl` (with `inference="rdfs"`).
- **Safe Chunk Isolation:** Invalid chunks are skipped and logged with the exact SHACL report instead of corrupting the output graph.
- **LLM Agnostic:** Uses the OpenAI-compatible client—works out of the box with local **Ollama** or OpenAI API.

## Project Structure

```text
pdf-to-rdf-shacl/
├── data/
│   └── .gitkeep              # Place your input PDF here (e.g., sample.pdf)
├── ontology/
│   ├── ontology.ttl          # RDF/OWL ontology definitions
│   └── shapes.ttl            # SHACL validation shapes
├── src/
│   ├── __init__.py
│   └── pdf_to_rdf_shacl.py   # Main extraction & validation pipeline
├── .env.example              # Environment variable template
├── .gitignore
├── README.md
└── requirements.txt
```

## Prerequisites

- Python 3.10+
- Either:
  - **Local Ollama** running (e.g., `ollama pull qwen3.5:4b`), **or**
  - An **OpenAI API key** (or any OpenAI-compatible endpoint).

## Setup & Installation

1. **Clone or extract this repository** and navigate into it:
   ```bash
   cd pdf-to-rdf-shacl
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv .venv
   # Windows (PowerShell):
   .venv\Scripts\Activate.ps1
   # macOS / Linux:
   source .venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables:**
   Copy `.env.example` to `.env` (or export them in your shell):

   **Option A — Local Ollama (default):**
   ```bash
   export LLM_BASE_URL="http://localhost:11434/v1"
   export LLM_API_KEY="ollama"
   export LLM_MODEL="qwen3.5:4b"
   ```

   **Option B — OpenAI:**
   ```bash
   export LLM_BASE_URL="https://api.openai.com/v1"
   export LLM_API_KEY="sk-your-api-key"
   export LLM_MODEL="gpt-4o-mini"
   ```

## Usage

1. Place a PDF file in the `data/` folder (for example, `data/sample.pdf`).
2. Run the pipeline:
   ```bash
   python src/pdf_to_rdf_shacl.py --pdf data/sample.pdf --output output_graph.ttl
   ```

Optional CLI flags:
- `--ontology` — Path to the ontology Turtle file (default: `ontology/ontology.ttl`)
- `--shapes` — Path to the SHACL shapes Turtle file (default: `ontology/shapes.ttl`)
- `--chunk-size` — Character length per chunk (default: `1200`)
- `--overlap` — Character overlap between chunks (default: `200`)

## Customizing the Ontology & SHACL Shapes

- Edit `ontology/ontology.ttl` to add your own classes, object properties, and datatype properties.
- Edit `ontology/shapes.ttl` to enforce required fields (`sh:minCount`), datatypes (`sh:datatype`), or valid target classes (`sh:class`).

## Next Steps for GraphRAG

Once `output_graph.ttl` is generated, you can:
1. Load it into an RDF triple store (e.g., **AWS Neptune**, **Ontotext GraphDB**, or **Apache Jena Fuseki**).
2. Add an embedding-based entity resolution pass to merge near-duplicate URIs (e.g., `res:AWS_Neptune` vs. `res:Amazon_Neptune`).
3. Pair **SPARQL** queries with vector search over entity labels/descriptions and source PDF chunks for hybrid GraphRAG retrieval.
