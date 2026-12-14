---
name: explore-okf-knowledge
description: Systematically explore, search, navigate, retrieve, and synthesize knowledge from Open Knowledge Format (OKF) v0.1 bundles. Use when answering questions, analyzing system architecture, tracing dependencies across concepts, identifying knowledge gaps, or finding domain rules within an OKF knowledge bundle. Do not use for modifying or creating OKF documents.
---

# Explore OKF Knowledge (OKF v0.1 Retrieval & Synthesis Runbook)

Use this skill to systematically navigate, query, traverse, and synthesize knowledge from Open Knowledge Format (OKF) v0.1 bundles with minimal context consumption and maximum grounding.

---

## 1. Retrieval Philosophy & Principles

- **Progressive Disclosure**: Never bulk-load every Markdown file in a bundle. Move methodically from Index ➜ Frontmatter Metadata ➜ Target Section ➜ Outbound Links.
- **Context Budgeting**: Read only the specific sections (`# Specification`, `# Structure`, etc.) required to answer the query.
- **Grounded Attribution**: Anchor all factual answers directly to OKF Concept references (`[Title](./path/to/concept.md)`) and underlying `# Citations`.
- **Knowledge Gap Awareness**: Explicitly detect and communicate missing concepts, forward links, or undocumented logic to the user.

---

## 2. Exploration Protocol (5-Phase Workflow)

```
[User Question]
       │
       ▼
Phase 1: Classify Query Strategy (Lookup / Relational / Impact / Timeline)
       │
       ▼
Phase 2: Index Scan & Fast Search (scripts/search_okf.py / root index.md)
       │
       ▼
Phase 3: Frontmatter Inspection & Selective Section Reading (Context Budgeting)
       │
       ▼
Phase 4: Graph Traversal & Dependency Tracking (Outbound / Backlinks)
       │
       ▼
Phase 5: Grounded Synthesis & Concept Citation
```

---

### Phase 1: Query Classification & Strategy

Identify the intent of the user's query:

| Query Type             | Intent Example                                               | Strategy                                                                                           |
| :--------------------- | :----------------------------------------------------------- | :------------------------------------------------------------------------------------------------- |
| **Direct Lookup**      | "What is the token expiration duration?"                     | Fast metadata search ➜ Read targeted concept's `# Specification` section.                          |
| **Relational / Flow**  | "How does user registration trigger notifications?"          | Multi-hop graph traversal: start at core concept ➜ follow internal relative links across 2–3 hops. |
| **Impact / Backlink**  | "What components will be affected if we change auth schema?" | Backlink search (`--links-to`) to find all inbound references to the target concept.               |
| **Timeline / History** | "Why was the payment gateway switched last month?"           | Read target concept + consult `log.md` reverse-chronological change entries.                       |

---

### Phase 2: Index Scan & Fast Search

Locate the bundle root (the directory containing root `index.md` and `log.md`).

#### Method A: Fast Search CLI (Recommended)

Use the bundled CLI helper to query metadata and filter candidate concepts without opening files:

```bash
# Keyword search across title, description, tags, concept IDs, and body snippets
uv run --no-cache --script <skill-dir>/scripts/search_okf.py <bundle-root> -q "<keyword>"

# Filter by ConceptType or tag
uv run --no-cache --script <skill-dir>/scripts/search_okf.py <bundle-root> -t Architecture --tag auth

# Print visual hierarchical sitemap
uv run --no-cache --script <skill-dir>/scripts/search_okf.py <bundle-root> --sitemap

# JSON format for structured analysis
uv run --no-cache --script <skill-dir>/scripts/search_okf.py <bundle-root> -q "<keyword>" --json
```

#### Method B: Manual Index Traversal

1. Read the bundle root `index.md`.
2. Locate relevant category headings (`# Category Name`).
3. If sub-indexes exist (`subsystem/index.md`), follow the index chain to reach candidate concept lists.

---

### Phase 3: Pinpoint Selective Loading & Context Budgeting

Once candidate concepts are identified:

1. **Frontmatter Check**: Verify `type`, `title`, `description`, `tags`, and `timestamp`. Exclude non-matching concepts early.
2. **Selective Body Read**: Do not dump the entire file if only one section is needed. Look specifically for:
   - `# Structure` or `# Specification` for data schemas and rules.
   - `# Examples` or `# Use Cases` for workflows and usage.
   - `# Citations` for authoritative external references.

---

### Phase 4: Knowledge Graph Traversal & Dependency Tracking

1. **Follow Outbound Links**:
   - Inspect internal links (`[Related](./rules.md)` or `[Related](../references/rules.md)`) within the concept body.
   - Follow relevant links (up to 2–3 hops) to resolve cross-concept relationships.
2. **Track Inbound References (Backlinks)**:
   - When assessing impact or discovering what references a concept, run:
     ```bash
     uv run --no-cache --script <skill-dir>/scripts/search_okf.py <bundle-root> --links-to <concept-path>
     ```
3. **Detect Forward Links & Knowledge Gaps**:
   - If an internal link points to a concept that does not yet exist on disk, recognize it as an intentional _Forward Link_.
   - If the answer to the user's question relies on missing documentation, explicitly point out the gap: _"This concept is referenced as [Concept Title](./path.md) in the bundle, but has not yet been authored."_

---

### Phase 5: Grounded Synthesis & Response Formatting

Synthesize the final answer following these attribution rules:

1. **Cite Concept References**:
   - Every key architectural decision, rule, or mechanism explained must be linked to its source concept:
     - Example: `According to [Session Management](./security/session-management.md), tokens expire after 24 hours.`
2. **Surface Underlying External Citations**:
   - If the concept references external standards (e.g. `[1] [OAuth 2.1 RFC](https://...)`), include or mention the relevant external citation if the user needs primary sources.
3. **Timeline Context**:
   - If `log.md` reveals recent updates or deprecations, mention the context (e.g., _"Updated on 2026-08-15 to deprecate legacy tokens"_).

---

## 3. CLI Reference Summary (`scripts/search_okf.py`)

| Command / Option                             | Description                                                |
| :------------------------------------------- | :--------------------------------------------------------- |
| `search_okf.py <bundle> -q <text>`           | Full-text & metadata keyword search                        |
| `search_okf.py <bundle> -t <type>`           | Filter by frontmatter `type`                               |
| `search_okf.py <bundle> --tag <tag>`         | Filter by frontmatter `tags`                               |
| `search_okf.py <bundle> --links-to <target>` | Find all inbound backlinks pointing to `<target>`          |
| `search_okf.py <bundle> --sitemap`           | Print visual hierarchical tree of all indexes and concepts |
| `search_okf.py <bundle> --json`              | Output machine-readable JSON array of results              |
