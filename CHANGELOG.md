# Changelog

## 1.1.1, 26 December 2026

### Added

- Steps to download, install and update the project on the Start testing and Documentation pages, for Windows, Mac and Linux
- Full screen button for the demo recording
- Preview image for links shared on LinkedIn, WhatsApp and X

### Fixed

- The demo recording now fits the window on laptops and phones
- The footer links to the source code
- The browser tab icon uses the red accent

## 1.1.0, 26 December 2026

### Added

- New workspace design with a collapsible sidebar, search across findings, notifications and a light theme
- Severity cards with the change over the last seven days, finding tables with View and Retest, and an assessment history page
- Recorded demonstration of a real assessment, which replaces the invented sample data
- Author credit and profile links in the footer
- Apache License 2.0
- Contribution, security and third-party notices, issue forms, a CI workflow and Netlify settings

### Fixed

- Offline dependency checks failed on a new installation, because the scanner could not write to its database folder
- MobSF was shown as unhealthy although it worked

### Security

- Archives with an extremely long file list and YAML files with nested aliases are refused before they can exhaust memory
- Sign-in details for an assessment are encrypted in the database
- Interactive API documentation is off by default
- Internal folder paths are removed from tool error messages
- Python packages are locked with hashes, and scanner images and Semgrep rules are pinned

## 1.0.0, 26 December 2026

First release.
