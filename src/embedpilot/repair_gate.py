"""Verify signed repair submissions from a trusted GitHub Actions checkout."""

import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.request import HTTPRedirectHandler, Request, build_opener

from embedpilot.errors import RagError
from embedpilot.repair_review import check_premerge
from embedpilot.repair_signature import ApprovalSignature
from embedpilot.repair_task import retry_patch


CONTEXT = "EmbedPilot / signed repair approval"
TARGET = "tests/fixtures/controlled-repair/retry.c"
CHECKER = "tests/fixtures/controlled-repair/check_retry.c"
ARTIFACT_DIR = ".embedpilot/repair/"
ARTIFACTS = ["candidate.patch", "evidence.json", "approval.json", "approval.json.sig"]
_SHA = re.compile(r"[0-9a-f]{40}")
_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
_KEY = re.compile(r"(?:ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(?:256|384|521)) [A-Za-z0-9+/=]+")


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class GitHub:
    def __init__(self, token: str):
        self.opener = build_opener(NoRedirects())
        self.trees = {}
        self.headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    def request(self, path: str, data: dict | None = None):
        body = json.dumps(data).encode() if data is not None else None
        request = Request(f"https://api.github.com/{path}", data=body, headers=self.headers)
        with self.opener.open(request, timeout=15) as response:
            payload = response.read(2 * 1024 * 1024 + 1)
        if len(payload) > 2 * 1024 * 1024:
            raise ValueError("GitHub response too large")
        return json.loads(payload)

    def blob(self, repository: str, path: str, revision: str) -> bytes:
        if not _REPO.fullmatch(repository) or not _SHA.fullmatch(revision):
            raise ValueError("Invalid GitHub object identity")
        identity = (repository, revision)
        if identity not in self.trees:
            tree_sha = self.request(f"repos/{repository}/git/commits/{revision}")["tree"]["sha"]
            if not _SHA.fullmatch(tree_sha):
                raise ValueError("Invalid GitHub tree identity")
            tree = self.request(f"repos/{repository}/git/trees/{tree_sha}?recursive=1")
            if tree["truncated"]:
                raise ValueError("Incomplete GitHub tree")
            self.trees[identity] = {entry["path"]: entry for entry in tree["tree"]}
        entry = self.trees[identity][path]
        if entry["type"] != "blob" or entry["mode"] != "100644" or not _SHA.fullmatch(entry["sha"]):
            raise ValueError("Invalid repair artifact type")
        result = self.request(f"repos/{repository}/git/blobs/{entry['sha']}")
        if result["encoding"] != "base64" or result["size"] > 65536:
            raise ValueError("Invalid repair artifact")
        return base64.b64decode(result["content"].replace("\n", ""), validate=True)

    def status(self, repository: str, head: str, state: str, title: str) -> None:
        self.request(f"repos/{repository}/statuses/{head}", {
            "context": CONTEXT, "state": state, "description": title[:140],
        })


def check_submission(
    github: GitHub, repository: str, number: int, head_repo: str, head: str,
    head_branch: str, base: str,
) -> bool:
    files = []
    for page in range(1, 31):
        batch = github.request(f"repos/{repository}/pulls/{number}/files?per_page=100&page={page}")
        files.extend(batch)
        if len(batch) < 100:
            break
    else:
        raise ValueError("Pull request file limit reached")
    paths = {entry["filename"] for entry in files}
    prior = {entry.get("previous_filename", "") for entry in files}
    requires_approval = head_branch.startswith("repair/") or any(
        path == TARGET or path.startswith(ARTIFACT_DIR) for path in paths | prior
    )
    if not requires_approval:
        return False
    required = {TARGET, *(ARTIFACT_DIR + name for name in ARTIFACTS)}
    if paths != required:
        raise RagError("repair_gate_requires_complete_artifacts", 2)
    if any(entry["status"] != ("modified" if entry["filename"] == TARGET else "added") for entry in files):
        raise RagError("repair_gate_unexpected_file_change", 2)

    owner = repository.split("/")[0]
    keys = github.request(f"users/{owner}/ssh_signing_keys?per_page=100")
    public_keys = [" ".join(item.get("key", "").split()[:2]) for item in keys]
    lines = [f"{owner} {key}\n" for key in public_keys if _KEY.fullmatch(key)]
    if not lines:
        raise RagError("repair_gate_no_owner_signing_key", 2)

    with TemporaryDirectory() as directory:
        work = Path(directory)
        for name in ARTIFACTS:
            (work / name).write_bytes(github.blob(head_repo, ARTIFACT_DIR + name, head))
        trust = work / "allowed-signers"
        trust.write_text("".join(lines), encoding="ascii")
        patch = work / "candidate.patch"
        evidence = work / "evidence.json"
        check_premerge(evidence, patch, work / "approval.json", ApprovalSignature(
            work / "approval.json.sig", trust, owner,
        ))
        task = json.loads(evidence.read_bytes()).get("task")
        if not task or task["task_id"] not in {"retry-default", "retry-default-increase"}:
            raise RagError("repair_gate_unrecognized_task", 2)

        reviewed = github.blob(repository, TARGET, task["base_sha"])
        if reviewed != github.blob(repository, TARGET, base):
            raise RagError("repair_gate_base_changed", 2)
        if sha256(github.blob(repository, CHECKER, base)).hexdigest() != task["checker_sha256"]:
            raise RagError("repair_gate_checker_changed", 2)
        current = github.blob(head_repo, TARGET, head)
        actual_patch = retry_patch(reviewed.decode("ascii"), current.decode("ascii"))
        if patch.read_bytes() != actual_patch:
            raise RagError("repair_gate_patch_differs_from_pr", 2)
    return True


def main() -> int:
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    repository = os.environ["GITHUB_REPOSITORY"]
    if not _REPO.fullmatch(repository):
        raise ValueError("Invalid repository identity")
    github = GitHub(os.environ["GITHUB_TOKEN"])
    if "pull_request" in event:
        number = event["number"]
        pr = event["pull_request"]
    else:
        raw_number = str(event["inputs"]["pull_request"])
        if not re.fullmatch(r"[1-9][0-9]{0,8}", raw_number):
            raise ValueError("Invalid pull request number")
        number = int(raw_number)
        pr = github.request(f"repos/{repository}/pulls/{number}")
    head = pr["head"]["sha"]
    base = pr["base"]["sha"]
    if (
        not _SHA.fullmatch(head) or not _SHA.fullmatch(base)
        or type(number) is not int or number < 1 or pr["base"]["ref"] != "main"
    ):
        raise ValueError("Invalid protected pull request event")
    pr_path = f"repos/{repository}/pulls/{number}"
    if github.request(pr_path)["head"]["sha"] != head:
        return 0
    github.status(repository, head, "pending", "Checking repair approval")
    try:
        approved = check_submission(
            github, repository, number, pr["head"]["repo"]["full_name"], head, pr["head"]["ref"], base,
        )
    except RagError as error:
        github.status(repository, head, "failure", error.code)
        print(error.code)
        return 1
    except (OSError, ValueError, KeyError, TypeError):
        github.status(repository, head, "error", "Repair approval evidence could not be read")
        return 1
    if github.request(pr_path)["head"]["sha"] != head:
        return 0
    description = "Signed approval checked against the exact patch" if approved else "No repair submission in this PR"
    github.status(repository, head, "success", description)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
