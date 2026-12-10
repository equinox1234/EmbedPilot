"""Child entry point for the built-in read-only log tool."""

import json
from pathlib import Path
import sys

from embedpilot.agent_tools import inspect_log
from embedpilot.config import Budget, Settings
from embedpilot.errors import RagError


def main() -> None:
    request = json.load(sys.stdin)
    try:
        result = inspect_log(Path(request["path"]), Budget(Settings()))
    except RagError:
        print(json.dumps({"error": "invalid_agent_log"}))
    else:
        print(json.dumps({"results": result}))


if __name__ == "__main__":
    main()
