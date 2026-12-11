---
name: scaffold-project-docs
description: Generate a Markdown documentation package for a project before implementation, with a configurable base language and translated editions. Use when the user wants a structured set of project documents and indexes.
---

# Scaffold project documentation

1. Identify the project, its goals and source material, the target directory, the format, and the requested language codes and base language. Inspect the existing docs index or template when present. Reuse that format unless WorkForge's baseline is requested or no format exists. Default the destination to `docs/`; for one language, use it as the base. Ask only for missing choices that affect the package. Use language codes as directory names and reject paths outside the destination.
2. Present the intended file inventory, base and additional languages, collisions, and any blocking information gaps before writing. If the user already asked to generate this scope, proceed with new files. Preserve existing documents unless the user approved updating the specific files. For conflicts, report which files were preserved and which edits need approval.
3. Write the base edition from supplied material. Make requirements observable and give them stable IDs. Mark unconfirmed decisions as open questions and identify which block implementation. Maintain the link from use cases, contracts, and verification criteria to the requirements they support.
4. Generate only the requested language editions from the base text. Translate prose and headings while keeping document and requirement IDs, contract keys, acceptance criteria, and open decisions aligned. Check the index links, local cross-references, and ID parity in each edition. List generated files, preserved files, and implementation blockers.

## WorkForge baseline format

Use one root `README.md` to link editions, name the base language, and map document IDs across languages. Each language directory has a `README.md` index. Localize filenames if useful and keep the document numbers and IDs consistent.

| ID | Document | Include |
| --- | --- | --- |
| DOC-01 | Vision and scope | Problem, users, objectives, and scope boundaries |
| DOC-02 | Software requirements | Observable behavior and acceptance criteria |
| DOC-03 | Use cases | Primary flows, alternatives, and errors |
| DOC-04 | Architecture | Components, responsibilities, decisions, and external effects |
| DOC-05 | Data contracts | Inputs, outputs, schemas, and invariants |
| DOC-06 | Quality and governance | Verification, compatibility, risks, and documentation maintenance |
