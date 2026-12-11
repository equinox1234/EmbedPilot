"""Verify an approval with an operator-supplied OpenSSH trust file."""

from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from embedpilot.corpus import read_snapshot
from embedpilot.errors import RagError


@dataclass(frozen=True)
class ApprovalSignature:
    signature: Path
    allowed_signers: Path
    principal: str

    def verify(self, approval: bytes) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_.@-]{1,128}", self.principal):
            raise RagError("repair_signature_invalid_principal", 2)
        ssh_keygen = shutil.which("ssh-keygen")
        if ssh_keygen is None:
            raise RagError("repair_signature_verifier_missing", 4)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            signature = root / "approval.sig"
            trust = root / "allowed-signers"
            try:
                signature.write_bytes(read_snapshot(self.signature, 16 * 1024))
                trust.write_bytes(read_snapshot(self.allowed_signers, 32 * 1024))
                subprocess.run(
                    [ssh_keygen, "-Y", "verify", "-n", "embedpilot-repair",
                     "-I", self.principal, "-f", str(trust), "-s", str(signature)],
                    input=approval, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    check=True, timeout=5,
                )
            except subprocess.CalledProcessError:
                raise RagError("repair_signature_rejected", 2) from None
            except (OSError, subprocess.TimeoutExpired):
                raise RagError("repair_signature_unavailable", 4) from None
