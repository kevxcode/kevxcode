# Contributing to kevxcode/kevxcode

Thanks for helping improve the **@kevxcode** GitHub profile repository! This
repository powers the profile README and its live graphics — the contribution
log, language mix, hero stats, selected work cards, and footer.

By participating, you agree to follow our [Code of Conduct](CODE_OF_CONDUCT.md).
For security issues, please read [SECURITY.md](SECURITY.md) instead of opening a
public issue.

## Ways to contribute

- **Report a bug** — broken links, missing graphics, or script problems. Use
  the "Report a bug" issue form.
- **Suggest an improvement** — layout, wording, graphics, or accessibility
  ideas. Use the "Suggest an improvement" issue form.
- **Report an accessibility barrier** — see [ACCESSIBILITY.md](ACCESSIBILITY.md)
  or use the accessibility issue form.
- **Improve scripts or docs** — focused pull requests are welcome.

## Generated content

The live profile data and graphics are refreshed automatically every day via
OpenCode automation (`scripts/daily_refresh.ps1` → `scripts/daily_refresh.py` →
`scripts/generate_contributions.py`).

These files are generated and should **not** be edited by hand:

- `assets/report-contributions.svg`
- `assets/report-languages.svg`
- `assets/report-hero.svg`
- `assets/report-footer.svg`
- The block between `<!-- TODAY:START -->` and `<!-- TODAY:END -->` in
  `README.md`

They are overwritten the next time the automation runs. Edit the generator or
the static parts of `README.md` instead, and keep the `TODAY` markers intact.

## Repository layout

```text
README.md                         profile README with live stats and selected work
assets/report-*.svg               live generated graphics (contribution log, language mix, hero, footer)
assets/link-*.svg                 social link badges
assets/work-*.svg                 selected work cards
assets/xmas-*.svg                 earlier seasonal graphics (unused archive)
scripts/generate_contributions.py builds SVGs from live GitHub data and updates the README today block
scripts/daily_refresh.py          runs the generator, validates SVG XML, and pushes tracked files via the GitHub API
scripts/daily_refresh.ps1         launcher that locates Python 3 and runs daily_refresh.py
```

## Local preview and checks

Python 3.10+ is required; the scripts use only the Python standard library. A
GitHub token with access to the GitHub GraphQL API and this repository is
needed to generate live data.

```bash
# Optional: preview a live refresh locally (writes SVGs and the README TODAY block).
export GITHUB_TOKEN="$(gh auth token)"          # PowerShell: $env:GITHUB_TOKEN = gh auth token
python scripts/generate_contributions.py

# Review and discard preview changes you do not want to keep.
git diff --stat

# Syntax-check the scripts.
python -m py_compile scripts/daily_refresh.py scripts/generate_contributions.py

# Validate generated SVGs as XML.
python -c "import pathlib, xml.etree.ElementTree as ET; [ET.parse(p) for p in pathlib.Path('assets').glob('report-*.svg')]; print('SVGs OK')"
```

**Do not run `scripts/daily_refresh.py` or `scripts/daily_refresh.ps1` to test a
change.** They refresh the tracked files and push directly to `main` through the
GitHub Git Data API. Run the generator alone for a local preview, and restore
any files you did not intend to change.

## Changing the automation

- Keep `TRACKED_FILES` in `scripts/daily_refresh.py` in sync if you add or
  rename generated outputs.
- Keep `README_START` and `README_END` markers in `README.md` and the generator
  consistent.
- The automation runs daily; do not change offsets, author identity, or branch
  handling without discussing it in an issue first.
- Static assets such as link badges, selected work cards, and the toolkit
  graphic can be edited normally, but avoid editing generated `report-*.svg`
  files directly.

## Pull requests

- Keep each pull request focused on one change.
- Describe what changed and why, and link related issues (for example,
  `Closes #123`).
- For visual changes, include a screenshot or preview and mention alt-text or
  contrast considerations.
- Be responsive to review comments. Maintainers may edit or rebase contributions
  to keep the profile consistent.
- For larger design or automation changes, open an issue first to discuss the
  approach.

## License

By contributing, you agree that your contributions are licensed under the
[MIT License](LICENSE), the same license as this project.
