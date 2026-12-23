# Real Dental Costs Quote Checker: distribution suspended

**Suspended on December 23, 2026. Please do not use version 0.1.0 and do not redistribute it.** The installer and the portable version are no longer offered for download from this repository.

## Why

The data shipped with this version was frozen on September 15, 2026. Two problems were found:

- **Single-implant figures were labelled `observed`.** They are a Real Dental Costs editorial estimate (edition 2026.1), not collected prices. Their state ranking was validated against the ASQ360/CareCredit study (Spearman 0.945). Their dollar levels were not verified. This was entered in our corrections log on October 25, 2026.
- **State figures for crowns, veneers, braces and dentures were redistributed without a license.** They come from the [ASQ360°/CareCredit Average Procedural Cost Study 2023-2024](https://www.carecredit.com/dentistry/costs/). We cite this study with attribution, but we have no right to redistribute its tables. They were wrongly covered by the CC BY 4.0 notice of this repository.

The affected data files are removed from the current branch. A verdict given by version 0.1.0 for these five procedures should not be relied on.

## What remains here

- The source code, under the MIT license (see `LICENSE`).
- The Medicaid data in `data/medicaid/` and `data/medicaid-dental-fee-index-2026.json`, from public government sources.

The application does not run without the removed files. Distribution will resume only after the data, the redistribution rights and the labelling of estimates have been checked.

## Current figures

- Public corrections log: https://realdentalcosts.com/en/data-corrections/
- Open API: https://realdentalcosts.com/en/api/

This is pricing and market research, not medical advice.
