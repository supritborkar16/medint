# Data and licences

The MIT licence covers the **code** only. The data has its own terms:

- **DDInter** (https://ddinter.scbdd.com/) is licensed under CC BY-NC-SA 4.0: non-commercial use, with credit, and
  shared under the same licence. Its CSVs are **not** included here; download them yourself.
  - Credit: Xiong G, et al. DDInter: an online drug–drug interaction database towards improving clinical
    decision-making and patient safety. *Nucleic Acids Res.* 2022;50(D1):D1200–D1207.
  - Rules imported from DDInter carry this licence and citation on every row.
- **`data/ddinter_mapping.csv`** maps DDInter drug IDs to this project's ingredients. It was written by hand, and a
  row is used only when `verified=yes`. It is derived from DDInter, so it is shared under CC BY-NC-SA 4.0 as well.
- **Must-alert pairs** (`must_alert.py`) come from Phansalkar S, et al. *J Am Med Inform Assoc.* 2012;19(5):735–743
  (PMID 22539083), Table 2.
- **Seed rules and brand compositions** (`seed.py`) were hand-written for development. Every rule is `UNREVIEWED`,
  and none has been checked by a pharmacist or clinician. The 44 seed rules have no published citation recorded.
- **1mg catalogue** (`import_1mg.py`, rows with `product.source = 'TATA_1MG_SCRAPE'`): product names, pack sizes,
  manufacturers and composition text scraped from 1mg.com in December 2026. **No licence covers this data.** 1mg's
  terms of use forbid scraping, and the project owner chose to publish it on the hosted site anyway. It is not
  included in this repository and must not be redistributed. Remove it with
  `DELETE FROM product WHERE source = 'TATA_1MG_SCRAPE';`.
