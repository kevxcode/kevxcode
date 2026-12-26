# Accessibility Statement

The **@kevxcode** GitHub profile (`github.com/kevxcode`) and this repository
communicate through a README with SVG graphics. We want the profile, its
graphics, and the contribution process to be usable by as many people as
possible — including people who use screen readers, keyboard-only navigation,
magnification, or reduced motion.

## Our commitment

- We aim to follow the [Web Content Accessibility Guidelines (WCAG) 2.1][wcag]
  at Level AA as a practical target for the profile README and generated SVGs.
- Accessibility barriers are treated as bugs. Reports are welcome and reviewed
  like any other bug report.
- Contributions that improve accessibility are welcome — see
  [CONTRIBUTING.md](CONTRIBUTING.md).

## What the repository currently does

- Every profile image has descriptive alt text that summarizes the graphic and
  its key figures.
- Active generated SVGs (`report-*.svg`) and static SVG assets include
  `role="img"` and an `aria-label` summary.
- Key contribution numbers are also available as selectable text and tables in
  the README, outside the graphics.
- The README uses plain Markdown rendered by GitHub, so it inherits GitHub's
  keyboard navigation, zoom, and theme support.
- Active profile graphics are static (no animation, audio, or autoplaying video).
- Social links and selected work cards have visible text and descriptive labels.

## Known limitations

- The contribution and language graphics are SVG images generated daily. Screen
  readers receive alt-text summaries and README text for contribution details,
  but cannot inspect chart shapes or every data point; the full contribution
  data is available through GitHub's profile contributions view.
- SVG-heavy content can render differently across GitHub clients, mobile apps,
  and third-party Markdown renderers; alt text or layout may be truncated in
  some contexts.
- Older seasonal `xmas-*.svg` assets are kept as an archive and may contain
  animations; they are not linked from the current profile.
- The profile has not been independently audited, so some WCAG 2.1 AA criteria
  may not be fully met yet.
- Linked third-party sites (GitHub, X, YouTube, and project pages) follow their
  own accessibility practices, which we cannot control.

## Reporting an accessibility barrier

If something on the profile, in the README, or in the contribution process
creates a barrier for you, please tell us:

- Open an issue using the **Report an accessibility barrier** template, or
- Email **kevxcode@gmail.com** with the location (profile, README section, or
  repository page), what you tried to do, what happened, and what would have
  helped. Please do not include sensitive personal information in public issues.

We review accessibility reports as soon as we can and welcome suggestions for
how to remove the barrier.

[wcag]: https://www.w3.org/TR/WCAG21/
