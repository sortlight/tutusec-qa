"""Download the community Semgrep rules and keep the security rules that are not low confidence.

    python scripts/fetch_semgrep_rules.py OUTPUT_DIR [ARCHIVE.tar.gz]

The rules use the Semgrep Rules License, which allows internal use. They are therefore downloaded when the worker
image is built and are not part of this repository.
"""
import io
import sys
import tarfile
import urllib.request
from pathlib import Path

import yaml

# A fixed commit, so a change upstream cannot alter a build. Update it deliberately.
COMMIT = "8e3789bcfc99d0a602e2a3537819476adeeca843"
URL = f"https://codeload.github.com/semgrep/semgrep-rules/tar.gz/{COMMIT}"
FOLDERS = {"ai", "bash", "c", "csharp", "dockerfile", "go", "html", "java", "javascript", "json", "kotlin", "php", "python", "ruby", "rust", "swift", "terraform", "typescript", "yaml"}


def main(out: Path, archive: Path | None) -> None:
    raw = archive.read_bytes() if archive else urllib.request.urlopen(URL, timeout=60).read()
    kept: dict[str, list] = {}
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        for member in tar:
            parts = Path(member.name).parts[1:]
            if not member.isfile() or len(parts) < 2 or parts[0] not in FOLDERS or not member.name.endswith(".yaml") or ".test." in member.name:
                continue
            for rule in (yaml.safe_load(tar.extractfile(member)) or {}).get("rules", []):
                meta = rule.get("metadata") or {}
                if rule["id"].startswith("missing-user"):
                    continue  # the configuration review already covers this
                if meta.get("category") == "security" and str(meta.get("confidence", "LOW")).upper() != "LOW":
                    kept.setdefault(parts[0], []).append(rule)
    if not kept:
        raise SystemExit("No rules were found in the archive")
    out.mkdir(parents=True, exist_ok=True)
    for folder, rules in kept.items():
        (out / f"{folder}.yaml").write_text(yaml.safe_dump({"rules": rules}, sort_keys=False, allow_unicode=True))
    print(f"Kept {sum(map(len, kept.values()))} rules")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
