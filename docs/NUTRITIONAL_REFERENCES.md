# FeedForm Malawi — Nutritional References

**No nutritional values have been entered in Phase 0.** This file tracks sources; every value in the database must cite one of these (or a user-supplied source) via `data_sources`.

## Candidate sources (NOT YET VERIFIED — to be confirmed and citation details completed by the project owner)
| Purpose | Candidate | Status |
|---|---|---|
| Broiler requirements (breed-specific) | Aviagen Ross 308 nutrition specifications and handbook (Cobb later) | Breed confirmed; documents to be obtained |
| General poultry requirements | NRC *Nutrient Requirements of Poultry* | To confirm edition |
| Ingredient composition tables | INRA-CIRAD-AFZ feed tables; NRC; other published tables | To confirm |
| Local ingredient composition | Laboratory analyses of Malawian ingredients | To be supplied by user |
| Local feed standards | Malawi Bureau of Standards poultry feed standard | To confirm existence/edition |

## Rules
1. Record: title, publisher, year/edition, breed, stage, nutrient basis.
2. Distinguish total vs digestible amino acids and which digestibility system (e.g. standardised ileal).
3. Do not copy values from memory; enter only from a document the user has verified.
4. Specifications may be edited by authorised users; edits mark `is_user_edited`.
5. Missing requirement → no row; never assume.

## Initial breed and documents (decision recorded at Phase 0 approval)
Initial supported breed: **Ross 308** broilers. Phase 6 will use the official Aviagen documents:
- Ross 308 Broiler Nutrition Specifications
- the relevant Ross Broiler Management Handbook

Phase 6 built the specification module (Specifications screen). It holds no requirement values: the owner enters them from the reviewed document and links the data source that records it, so the register below stays the record of what was reviewed.

No requirement is hard-coded until the exact documents are identified and reviewed. For each document the register below must record: title, edition/year, source URL, applicable nutrient basis (e.g. which amino-acid digestibility system, how available phosphorus is defined, energy system), and the date it was reviewed. Cobb and other breeds are added later as additional specifications with their own sources.

## Source register
| Document | Edition / year | URL | Nutrient basis | Reviewed | Status |
|---|---|---|---|---|---|
| Ross 308 Broiler Nutrition Specifications (Aviagen) | — | — | — | — | To be identified |
| Ross Broiler Management Handbook (Aviagen) | — | — | — | — | To be identified |
