from .api_spec import ApiSpecReview
from .base import Engine
from .config_review import ConfigReview
from .osv import OSVScanner
from .runner_client import AxeAccessibility, MobSF, PlaywrightQA, Schemathesis, Zap
from .semgrep import Semgrep

ENGINES: dict[str, Engine] = {e.id: e for e in (
    Semgrep(), OSVScanner(), ConfigReview(), ApiSpecReview(), Schemathesis(), Zap(), MobSF(), PlaywrightQA(), AxeAccessibility())}

CATEGORIES = {
    "security": "Security assessment", "source": "Source code analysis", "dependencies": "Dependency analysis",
    "configuration": "Configuration review", "api": "API security testing", "functional": "Functional QA", "accessibility": "Accessibility testing",
}


def plan(categories: list[str], kind: str) -> list[tuple[str, list[str]]]:
    """Engines to run, in order, with the selected categories each one serves."""
    return [(e.id, sorted(e.categories & set(categories))) for e in ENGINES.values() if kind in e.kinds and e.categories & set(categories)]
