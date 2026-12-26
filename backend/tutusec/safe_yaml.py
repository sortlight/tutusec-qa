"""Loads YAML from uploads. A few hundred bytes of nested aliases can stand for billions of values, so the size is checked."""
import yaml

MAX_NODES = 1_000_000


def _expanded(node, seen: dict[int, int]) -> int:
    """Number of values once every alias is written out. Each shared value is counted once and reused."""
    if not isinstance(node, (dict, list)):
        return 1
    if id(node) in seen:
        return seen[id(node)]
    seen[id(node)] = MAX_NODES + 1  # a value that contains itself never ends
    total = 1 + sum(_expanded(v, seen) for v in (node.values() if isinstance(node, dict) else node))
    seen[id(node)] = total
    return total


def load(text: str):
    data = yaml.safe_load(text)
    if _expanded(data, {}) > MAX_NODES:
        raise yaml.YAMLError("The file expands to too much data")
    return data
