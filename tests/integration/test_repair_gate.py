from hashlib import sha256
import json

import pytest

from embedpilot import repair_gate as gate
from embedpilot.errors import RagError
from embedpilot.repair_task import retry_patch


REPO = "owner/project"
BASE, HEAD, REVIEWED = "1" * 40, "2" * 40, "3" * 40
SOURCE = "int retry_limit(int configured)\n{\n    return configured < 0 ? 2 : configured;\n}\n"


class GitHubFixture:
    def __init__(self):
        self.files = [{"filename": gate.TARGET, "status": "modified"}]
        self.files.extend(
            {"filename": gate.ARTIFACT_DIR + name, "status": "added"} for name in gate.ARTIFACTS
        )
        changed = SOURCE.replace("? 2", "? 3")
        patch = retry_patch(SOURCE, changed)
        checks = {
            "baseline": {"build": 0, "default": 1, "explicit": 0},
            "candidate": {"build": 0, "default": 0, "explicit": 0},
        }
        checker = b"independent test"
        task = {"task_id": "retry-default", "base_sha": REVIEWED, "checker_sha256": sha256(checker).hexdigest()}
        digest = sha256(patch).hexdigest()
        approval = {
            "status": "approved", "trace_id": "0" * 32, "patch_sha256": digest,
            "checks": checks, "task": task,
        }
        evidence = {**checks, "patch_sha256": digest, "task": task}
        self.blobs = {
            (BASE, gate.TARGET): SOURCE.encode(), (REVIEWED, gate.TARGET): SOURCE.encode(),
            (HEAD, gate.TARGET): changed.encode(), (BASE, gate.CHECKER): checker,
            (HEAD, gate.ARTIFACT_DIR + "candidate.patch"): patch,
            (HEAD, gate.ARTIFACT_DIR + "approval.json.sig"): b"test signature",
            (HEAD, gate.ARTIFACT_DIR + "evidence.json"): json.dumps(evidence).encode(),
            (HEAD, gate.ARTIFACT_DIR + "approval.json"): json.dumps(approval).encode(),
        }

    def request(self, path):
        if path.startswith("users/"):
            return [{"key": "ssh-ed25519 AQIDBA=="}]
        return self.files

    def blob(self, repo, path, revision):
        assert repo == REPO
        return self.blobs[revision, path]


@pytest.mark.parametrize("case,reason", [
    ("valid", None),
    ("missing_signature", "repair_gate_requires_complete_artifacts"),
    ("changed_source", "repair_gate_patch_differs_from_pr"),
    ("changed_base", "repair_gate_base_changed"),
    ("changed_checker", "repair_gate_checker_changed"),
    ("untrusted_signer", "repair_signature_rejected"),
])
def test_gate_binds_approval_to_the_actual_pr_content(monkeypatch, case, reason):
    github = GitHubFixture()
    if case == "missing_signature":
        github.files.pop()
    elif case == "changed_source":
        github.blobs[HEAD, gate.TARGET] = SOURCE.replace("? 2", "? 4").encode()
    elif case == "changed_base":
        github.blobs[BASE, gate.TARGET] = SOURCE.replace("? 2", "? 5").encode()
    elif case == "changed_checker":
        github.blobs[BASE, gate.CHECKER] = b"test edited after approval"

    def verify(signature, raw):
        assert signature.principal == "owner"
        assert b"candidate" in raw
        if case == "untrusted_signer":
            raise RagError("repair_signature_rejected", 2)

    monkeypatch.setattr(gate.ApprovalSignature, "verify", verify)
    args = (github, REPO, 1, REPO, HEAD, "repair/task", BASE)
    if reason:
        with pytest.raises(RagError, match=reason):
            gate.check_submission(*args)
    else:
        assert gate.check_submission(*args)


def test_ordinary_pr_does_not_require_a_repair_signature():
    github = GitHubFixture()
    github.files = [{"filename": "README.md", "status": "modified"}]
    assert not gate.check_submission(github, REPO, 1, REPO, HEAD, "docs/update", BASE)


def test_git_blob_reader_rejects_symlinks(monkeypatch):
    github = gate.GitHub("test-token")
    responses = iter([
        {"tree": {"sha": "a" * 40}},
        {"truncated": False, "tree": [
            {"path": gate.TARGET, "type": "blob", "mode": "120000", "sha": "b" * 40},
        ]},
    ])
    monkeypatch.setattr(github, "request", lambda path: next(responses))
    with pytest.raises(ValueError, match="Invalid repair artifact type"):
        github.blob(REPO, gate.TARGET, HEAD)
