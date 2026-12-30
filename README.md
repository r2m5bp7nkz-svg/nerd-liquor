# The Nerd Liquor Library
Static page (index.html + data.json). data.json is generated from the master list by build_data.py.
Republish: `./publish.sh` (on the box: /workspace/nerd-liquor-site/publish.sh)

## Bourbon Award Winners section (added Dec 30, 2026)
Source: /workspace/bourbon-award-winners.md (separate from the nerd-liquor master list). build_data.py reads it automatically and writes data.json `awards`; index.html renders it as a collapsible section above the GoT checklist, grouped by competition with Contest and Year filter chips.
Conventions: one line per bottle under `## Winners`; fields separated by ` | `:
`- Bottle name with spirit type | Awards: SFWSC 2025: Best Overall Bourbon; WWA 2026: World's Best Bourbon | Size: 750ml · 50% ABV | Retail: $xx | Current: $xx | https://seller-url | Availability: Available | Seller: Store | Markup: ... | Batch note: ... | Notes: ... | Source: ...`
Multiple awards are separated by `; `. Availability is `Available` or `No seller found right now` (award records stay listed even when not buyable). USD only. Scope: SFWSC Best Overall Bourbon + Best (of Class) bourbon categories; WWA the four global bourbon titles; 2024-2026.
