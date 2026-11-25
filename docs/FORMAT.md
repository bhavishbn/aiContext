# `.aic` Format Specification

## Status

The format is **not frozen**. This page is the entry point for the format proposal; the current design and wire-layout tables are in [AIC_FORMAT_DRAFT.md](../AIC_FORMAT_DRAFT.md).

No reader or writer should advertise stable v1 compatibility until the open decisions are resolved and normative schemas, golden byte vectors, and cross-language conformance requirements are published.

## Proposed design

- Fixed file header with magic, explicit format version, project identifier, and active-generation pointers.
- Independently addressable section records and a deterministic-CBOR index.
- Deterministic CBOR section payloads with public typed schemas.
- Optional per-section Zstandard compression.
- CRC-32C for fast corruption detection and SHA-256 digests for section/index integrity.
- Append-only committed generations for incremental updates, history, and recovery.

## Normative language

The words **MUST**, **MUST NOT**, **SHOULD**, and **MAY** are intended to carry their usual standards-document meanings. This draft uses them informally in places and is not yet a normative specification.

## Compatibility promise

No compatibility promise is made while the design is a draft. Once v1 is frozen, published files must remain readable under the compatibility policy defined by that version. Numeric identifiers and codec IDs must not be reassigned.

## Review process

Proposed format changes should update the draft and [design decisions](DESIGN_DECISIONS.md). The final specification should publish golden files and expected decoded values for every core record and section type.
