# Security Policy

## Supported Versions

The `kevxcode/kevxcode` profile repository is updated from the `main` branch.
Only the latest commit on `main` receives security fixes.

| Version | Supported |
| --- | --- |
| `main` (latest) | ✅ |
| Older commits and forks | ❌ |

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

If you find a security issue in this repository — for example in the refresh
scripts, their GitHub API usage, or the generated graphics and README automation
— report it privately:

1. Open the repository's **Security** tab and select **Report a vulnerability**
   (GitHub private vulnerability reporting), or
2. Email **kevxcode@gmail.com** with a description, steps to reproduce, and the
   potential impact.

You can expect an acknowledgement as soon as possible and updates while the
report is reviewed. Please give us a reasonable opportunity to fix the issue
before disclosing it publicly.

## Scope

**In scope:**

- Refresh and generator scripts (`scripts/daily_refresh.py`,
  `scripts/daily_refresh.ps1`, `scripts/generate_contributions.py`)
- Automation logic, GitHub API/Git Data API usage, and credential handling
- Generated SVG assets and the README update mechanism

**Out of scope:**

- Content, availability, or security of third-party sites linked from the
  profile (GitHub, X, YouTube, and linked project repositories); report those to
  the respective platform.
- Vulnerabilities in GitHub, the GitHub CLI, or the GitHub GraphQL/REST APIs;
  report those to GitHub.
- Incorrect or stale contribution statistics caused by GitHub data. Open a bug
  report for display or automation issues instead.
