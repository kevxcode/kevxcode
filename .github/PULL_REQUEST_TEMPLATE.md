## Summary

<!-- What does this pull request change, and why? Link related issues, for example: Closes #123 -->

## Type of change

- [ ] Script or automation improvement
- [ ] README formatting or content (outside the generated TODAY block)
- [ ] Static asset (link badge, selected work card, archive)
- [ ] Documentation or community files
- [ ] Accessibility improvement

## Checklist

- [ ] I have read the [contributing guidelines](https://github.com/kevxcode/kevxcode/blob/main/CONTRIBUTING.md) and agree to follow the [Code of Conduct](https://github.com/kevxcode/kevxcode/blob/main/CODE_OF_CONDUCT.md).
- [ ] My change is focused and does not include unrelated edits.
- [ ] I did not hand-edit the auto-generated SVGs (`assets/report-*.svg`) or the block between `<!-- TODAY:START -->` and `<!-- TODAY:END -->` in `README.md`.
- [ ] I kept the README `TODAY` markers and the generator/automation paths in sync if I changed script outputs.
- [ ] I ran `python -m py_compile scripts/daily_refresh.py scripts/generate_contributions.py` if scripts changed.
- [ ] I validated generated SVGs as XML if I changed SVG output or scripts.
- [ ] I checked alt text and color contrast for visual changes where possible (see [ACCESSIBILITY.md](https://github.com/kevxcode/kevxcode/blob/main/ACCESSIBILITY.md)).
- [ ] I did not run `scripts/daily_refresh.py` or `scripts/daily_refresh.ps1` against `main` from this pull request branch.
