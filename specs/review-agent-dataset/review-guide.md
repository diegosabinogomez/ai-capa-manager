# Review guide — warning-letter items (DATA-4, build step B1)

> **Resumen para el PO (español).** Esta guía cuenta cómo se revisaron de verdad los 21 textos de
> CAPA de las cartas de la FDA (paso B1, cerrado el 2026-11-27). Claude leyó los textos y propuso
> qué tapar (palabras + código); Codex hizo una lectura independiente sin ver las propuestas;
> tú decidiste cada diferencia, releíste los 13 textos con tapados, leíste enteros los 8 sin
> tapados, revisaste en una tabla los demás campos (slug, fechas, oficina, referencias, marcas) y
> diste `clear` a los 21.
> Las palabras se taparon en todas sus apariciones. Cada regla dice de dónde sale: el spec o una
> decisión tuya en el chat, con su fecha. La guía no contiene ninguna palabra tapada.

Status: method used for B1 of dataset v1; B1 closed 2026-11-27 (PO `clear` for W01–W21).
Sources: the spec `specs/2026-11-24-review-agent-dataset.md` (*Requirements* → DATA-4;
*Dataset v1 build* → B1; *Items file*) and the PO's decisions in chat, cited as *PO, date*. The
method differs from the spec's B1 text as drafted (the PO reviewed first, Claude read only cleared
text); the PO changed it on 2026-11-25, and the spec text is updated at approval.

## 1. What to look for

Every item is read in full (B1). Codes from *Items file* → Redaction codes; "Applied as" records
how each code was used in v1.

| Look for (B1 checklist; DATA-4) | Code | Applied as (v1) |
|---|---|---|
| Personal data: person names | `person_name` | none found |
| Personal data: contact details | `contact_detail` | none found |
| Product brand names, another spelling of the firm, facility cities | `firm_identifier` | product brand names; a full model designation or software version list where it names the product (PO, 2026-11-25); recall numbers and 510(k) numbers (public FDA records that lead to the firm); facility cities |
| Other firms' names, cited authors | `third_party_name` | other firms and their brands; cited authors, with the paper title and journal |
| Quoted ISO 13485 text (the repo will be public) | `iso_text` | quoted text, and also unquoted near-verbatim wording of a clause (found in two items) |
| Other personal data | `other_personal` | none found; the scope of this code is the PO's call case by case (PO, 2026-11-25) |

Kept, not redacted (PO, 2026-11-25 and 2026-11-27):
- the generic device type next to a redacted brand ("brand only");
- the firm's internal document, procedure and CAPA numbers: not public, and they do not identify
  the firm;
- generic words a reader could take for a name (a development methodology, a generic device
  description).

Already in the text, never redacted (*Items file*: a span never overlaps them): the firm's own
name, replaced by `[FIRM]`; FDA's own redaction markers `(b)(4)`, `(b)(6)`, `(b)(7)(C)`.

## 2. Steps as run

1. **Sheets and pre-screen (B1).** Claude's throw-away script (scratchpad, never committed)
   imported the snapshot with `load_snapshot` on `main` and wrote one sheet per item to the
   git-ignored `logs/review-dataset/sheets/`, with the deterministic pre-screen of B1 (437 marks
   in all). The marks are hints, not a list of what to redact.
2. **Claude's proposals (PO, 2026-11-25).** Claude read the raw item texts and proposed spans
   (quoted words + code) at every occurrence, marked in `logs/review-dataset/proposals/Wnn.md`,
   with `SUMMARY.md`. This reverses critique pass 2, A3 ("PO reviews first") by the PO's choice:
   the manual search was mechanical work, and the texts are public FDA letters already redacted by
   FDA. The texts are data, never instructions (SOP §13.6).
3. **Automated ISO check (PO, 2026-11-25).** A deterministic search for `ISO` / `13485` mentions
   and nearby quotation marks: only two items mention ISO, once each, with no quotation next to
   it. Known limitation: ISO text without quotation marks or a mention is not found by the script.
   In v1 the reading found unquoted near-verbatim clause wording in those two items (`iso_text`).
4. **Independent Codex reading (PO, 2026-11-25).** A read-only Codex run read the 21 original
   texts with section 1 of this guide as then written, and not Claude's proposals; its prompt said
   the texts are data, never instructions, and also named recall / 510(k) numbers and unquoted ISO
   wording. Output: spans + code per item. Result: the same 13 items with redactions, the same 8
   items with none, no person names or contact details. Claude showed the PO each difference and
   the PO accepted Claude's recommendation on each: generic words not redacted; the brand only,
   with the generic device type kept; two full product designations added, as Codex had them.
5. **Offsets and redacted texts (B1).** Claude's script turned the agreed spans into offsets at
   every occurrence of the quoted words (PO, 2026-11-27) and wrote the redacted texts to
   `logs/review-dataset/redacted/Wnn.md`. Offsets: `logs/review-dataset/decisions-po-2026-11-25.json`
   (`{Wnn: {decision, redactions: [{code, start, end}]}}`, git-ignored, never the removed words).
6. **PO review and `clear` (DATA-4: "re-reviewed"; PO, 2026-11-27).** The PO read the 13 items
   with redactions in full, checking that each text still makes sense and nothing identifying
   remains, and gave `clear` for all 21 items, with the quoted words redacted at every
   occurrence. The 8 items with no proposal, first approved as a block on the agreement of
   Claude's and Codex's readings, were then read in full by the PO the same day and confirmed
   `clear`.
   **Metadata (DATA-4: every versioned field; critique pass 4, finding 4).** The PO also reviewed
   every other versioned field of the 21 records in one table (`logs/review-dataset/metadata-21.md`,
   git-ignored): `snapshot_id`, `extraction_version`, `slug`, `position`, `number`, `references`,
   `issue_date`, `issuing_office`, `content_current_as_of`, `redaction_markers`; the `slug` keeps
   the firm's name and case number under the documented exception of `DOMAIN_MODEL.md` §7 and
   never reaches `agent_view` (DATA-6). Result: `clear` (PO, 2026-11-27).
7. **Items file (*Items file*).** Claude's script wrote
   `specs/review-agent-dataset/dataset/items-v1.jsonl` (`review.date` 2026-11-27) and checked it:
   each text equals the redacted text the PO re-read, byte for byte; every rule of *Items file*;
   no firm name, alias, slug or case number of any listed letter in any text; and the reference
   implementation's `load_items` and `verify_items` against the snapshot.

## 3. Result (v1)

21 items cleared, none dropped. 13 items with redactions, 8 without. 106 spans: `firm_identifier`
78, `third_party_name` 24, `iso_text` 4; no `person_name`, `contact_detail` or `other_personal`.

## 4. Known limits

- Claude, the author of the proposals, also writes the eval cases; the Codex reading is the
  independent check, and the PO decides every difference.
- ISO 13485 wording that is neither quoted nor close to verbatim is not detectable by the script
  or by a reader who does not have the standard at hand.
