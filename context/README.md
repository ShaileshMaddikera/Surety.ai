# Context

Context sources for the insurance agents. Reference material the agents can
draw on — Medicare drug-plan data and the CMS coverage rulebook.

All data is public, sourced from CMS.gov. Retrieved 2026-08-07.

## Data sources

### 1. Prescription drug coverage — plan landscape
From <https://www.cms.gov/medicare/coverage/prescription-drug-coverage>

- `cms-prescription-drug-coverage.txt` — plain-text overview of the CMS
  landing page.
- `cy2026-landscape/` — the CY2026 Medicare Part D plan landscape: every
  standalone Prescription Drug Plan (PDP) offered, by state/county, with
  contract/plan IDs, organization, plan name and type (~138k rows).
  `CY2026_Landscape_202607.csv` + its `ReadMe.txt`.
- `cy2025-landscape-format-memo-20240919.pdf` — explains the landscape file
  columns/format.
- `broker-help-desks.pdf` — CMS agent/broker help-desk contacts.

### 2. Medicare Coverage Database (MCD) — the coverage rulebook
From <https://www.cms.gov/medicare-coverage-database/> — determines whether
Medicare pays for something. Two document types:

- **NCDs (National Coverage Determinations)** — nationwide rules. If an NCD
  doesn't specifically exclude an indication, or doesn't mention the item at
  all, coverage falls to the local contractor's discretion.
- **LCDs (Local Coverage Determinations)** — decisions by a regional Medicare
  Administrative Contractor (MAC) about what's reasonable and necessary in
  that jurisdiction.
- **Precedence:** if an NCD and an LCD contradict each other, the **NCD wins**.

Files (`medicare-coverage-database/`):
- `ncd/csv/` — all National Coverage Determinations as CSVs, plus
  `ncd data dictionary.pdf` and `readme_first.txt`.
- `current_lcd/csv/` — all currently-active Local Coverage Determinations as
  CSVs, plus `lcd data dictionary.pdf` and `readme_first.txt`.

Consult the data dictionary PDFs for table/column definitions before joining
the CSVs.

### 3. Plan Benefit Package (PBP) benefits — cost-sharing detail
From <https://www.cms.gov/data-research/statistics-trends-and-reports/medicare-advantagepart-d-contract-and-enrollment-data/benefits-data>

The cost-sharing layer the Landscape file omits: copays, deductibles, MOOP,
and per-benefit limits (dental, vision, hearing, Part B/D drugs, etc.).
Needed when a dispute is about *how much* rather than *whether covered*.

Files (`pbp-benefits-2026/`): pipe/`|`-delimited `.txt` data files by benefit
section (`pbp_b*` = medical benefits, `pbp_mrx*` = Part D drug tiers,
`pbp_Section_*` = plan structure), each with a matching `.sas` file that
defines its column layout, plus `PBP_Benefits_2026_dictionary.xlsx` and
`Readme_PBP_Benefits_2026.txt`.
(The 158 MB `PlanArea.txt` service-area crosswalk was dropped — it's over
GitHub's file limit and duplicates geography already in the Landscape data.)

### 4. Medicare appeals process
Small, high-signal docs on the 5-level appeals process, deadlines, and what
each level allows (`medicare-appeals/`):
- `parts-a-b-appeals-process-mln006562.pdf` — the Parts A & B (Original
  Medicare) appeals booklet: all 5 levels with timelines.
- `parts-c-d-grievances-coverage-determinations-appeals-guidance.pdf` —
  the Part C/D (Medicare Advantage & drug plan) appeals guidance.
- `ffs-appeals-process-flowchart.pdf`, `part-c-managed-care-appeals-flowchart.pdf`
  — one-page process flowcharts.

## Not included (order-only / out of scope)

- **Part D formulary SPUF** (which drugs a plan covers, at what tier, with
  step-therapy / prior-auth flags) — high value for drug-denial disputes, but
  CMS distributes it *by request only* (not a direct download):
  <https://www.cms.gov/research-statistics-data-and-systems/files-for-order/nonidentifiabledatafiles/prescriptiondrugplanformularypharmacynetworkandpricinginformationfiles>
- **State Departments of Insurance** and **ERISA** — relevant only for
  non-Medicare (commercial / employer-sponsored) plans; a product-scope
  decision, not added yet.

## Note on size

This folder is ~227 MB (the CY2026 landscape CSV alone is ~76 MB). That's large
for a normal git repo — the data lives in Git LFS (see `.gitattributes`), or is
otherwise excluded from normal git history. Teammates need `git lfs install`
before cloning to get the actual files rather than pointers.
