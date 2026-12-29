"""Pinned benchmark fixture, Compute environment, and agent configuration specifications (EXE-19)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import Path
import subprocess
from typing import Any, Dict, List, Optional, Tuple


SKIP_NAMES = frozenset({"__pycache__", ".DS_Store", ".git"})


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_directory_tree_sha256(root: Path) -> Tuple[str, Dict[str, str]]:
    """Compute a deterministic SHA-256 digest over all regular files under root."""
    files: Dict[str, str] = {}
    for item in sorted(root.rglob("*")):
        if any(part in SKIP_NAMES for part in item.parts):
            continue
        if item.suffix in (".pyc", ".pyo"):
            continue
        if item.is_file():
            rel = item.relative_to(root).as_posix()
            files[rel] = sha256_file(item)

    h = hashlib.sha256()
    for rel in sorted(files):
        h.update(f"{files[rel]}  {rel}\n".encode("utf-8"))
    return h.hexdigest(), files


def _git_head_sha(repo_root: Path) -> str:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or "unknown"
    except Exception:
        return "unknown"


@dataclass(frozen=True)
class DeterministicCheck:
    name: str
    argv: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "argv": list(self.argv)}

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "DeterministicCheck":
        return cls(name=str(d["name"]), argv=[str(x) for x in d["argv"]])


@dataclass(frozen=True)
class BenchmarkFixture:
    fixture_id: str
    fixture_version: str
    title: str
    root_dir: str
    input_revision: str
    fixture_tree_sha256: str
    file_hashes: Dict[str, str]
    timeout_seconds: int
    baseline_profile: str
    agents_md_path: str
    agents_md_sha256: Optional[str]
    public_check_argv: List[str]
    deterministic_checks: List[DeterministicCheck]
    clearance: Dict[str, Any]

    def to_manifest_dict(self) -> Dict[str, Any]:
        return {
            "fixture_id": self.fixture_id,
            "fixture_version": self.fixture_version,
            "title": self.title,
            "input_revision": self.input_revision,
            "fixture_tree_sha256": self.fixture_tree_sha256,
            "file_hashes": dict(sorted(self.file_hashes.items())),
            "timeout_seconds": self.timeout_seconds,
            "baseline_profile": self.baseline_profile,
            "agents_md_path": self.agents_md_path,
            "agents_md_sha256": self.agents_md_sha256,
            "public_check_argv": list(self.public_check_argv),
            "deterministic_checks": [c.to_dict() for c in self.deterministic_checks],
            "clearance": dict(self.clearance),
        }


def load_fixture(fixture_dir: Path, *, repo_root: Optional[Path] = None) -> BenchmarkFixture:
    """Load and pin a versioned benchmark fixture directory."""
    root = fixture_dir.resolve()
    spec_path = root / "fixture.json"
    clearance_path = root / "CLEARANCE.json"
    if not spec_path.is_file():
        raise FileNotFoundError(f"missing fixture.json in {root}")
    if not clearance_path.is_file():
        raise FileNotFoundError(f"missing CLEARANCE.json in {root}")

    raw = json.loads(spec_path.read_text(encoding="utf-8"))
    clearance = json.loads(clearance_path.read_text(encoding="utf-8"))
    tree_sha, file_hashes = compute_directory_tree_sha256(root)

    agents_md_path = str(raw.get("agents_md_path", "AGENTS.md"))
    agents_md_file = root / agents_md_path
    agents_md_sha = sha256_file(agents_md_file) if agents_md_file.is_file() else None

    checks = [DeterministicCheck.from_dict(c) for c in raw["deterministic_checks"]]
    if not checks:
        raise ValueError("fixture must define at least one deterministic check")

    timeout_seconds = int(raw["timeout_seconds"])
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")

    rev = _git_head_sha(repo_root) if repo_root else _git_head_sha(root)

    return BenchmarkFixture(
        fixture_id=str(raw["fixture_id"]),
        fixture_version=str(raw["fixture_version"]),
        title=str(raw["title"]),
        root_dir=str(root),
        input_revision=rev,
        fixture_tree_sha256=tree_sha,
        file_hashes=file_hashes,
        timeout_seconds=timeout_seconds,
        baseline_profile=str(raw.get("baseline_profile", "pilot")),
        agents_md_path=agents_md_path,
        agents_md_sha256=agents_md_sha,
        public_check_argv=[str(x) for x in raw.get("public_check_argv", [])],
        deterministic_checks=checks,
        clearance=clearance,
    )


@dataclass(frozen=True)
class ComputePin:
    platform_commit: str
    compute_release: str
    profile: str
    vcpu: int
    mem_mib: int
    disk_gib: int
    firecracker_version: str
    firecracker_sha256: str
    vmlinux_version: str
    vmlinux_build_id: str
    vmlinux_sha256: str
    base_image_distro: str
    base_image_build_id: str
    base_image_sha256: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def load_compute_pin(
    manifest_path: Path,
    *,
    profile: str = "pilot",
    compute_release: str = "v0.6.0",
    base_image_sha256: Optional[str] = None,
    repo_root: Optional[Path] = None,
) -> ComputePin:
    """Load pinned Compute runtime/image/kernel metadata from deploy/release-manifest.json."""
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    comps = raw["components"]
    profiles = raw["profiles"]
    matched_prof = None
    for prof_entry in profiles.values():
        if prof_entry.get("name") == profile:
            matched_prof = prof_entry
            break
    if matched_prof is None:
        raise ValueError(f"unknown compute profile {profile!r} in {manifest_path}")

    commit = _git_head_sha(repo_root or manifest_path.parent)
    return ComputePin(
        platform_commit=commit,
        compute_release=compute_release,
        profile=str(matched_prof["name"]),
        vcpu=int(matched_prof["vcpu"]),
        mem_mib=int(matched_prof["mem_mib"]),
        disk_gib=int(matched_prof["disk_gib"]),
        firecracker_version=str(comps["firecracker"]["version"]),
        firecracker_sha256=str(comps["firecracker"]["sha256"]),
        vmlinux_version=str(comps["vmlinux"]["version"]),
        vmlinux_build_id=str(comps["vmlinux"]["build_id"]),
        vmlinux_sha256=str(comps["vmlinux"]["sha256"]),
        base_image_distro=str(comps["base_image"]["distro"]),
        base_image_build_id=str(comps["base_image"]["build_id"]),
        base_image_sha256=base_image_sha256,
    )


@dataclass(frozen=True)
class SamplingConfig:
    temperature: Optional[float] = 0.0
    top_p: Optional[float] = None
    seed: Optional[int] = 42
    max_tokens: Optional[int] = 2048

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AgentsMDConfig:
    enabled: bool
    path: Optional[str] = None
    sha256: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SkillConfig:
    name: str
    version: str
    sha256: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class MCPServerConfig:
    name: str
    allowed_tools: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "allowed_tools": list(self.allowed_tools)}


@dataclass(frozen=True)
class ConfigurationSpec:
    """Full pinned agent/model/prompt/skill/MCP configuration for an Execnox Lab arm."""

    config_id: str
    label: str
    agent_name: str
    agent_version: str
    model_id: str
    sampling: SamplingConfig
    agents_md: AgentsMDConfig
    skills: List[SkillConfig] = field(default_factory=list)
    mcp_servers: List[MCPServerConfig] = field(default_factory=list)
    harness_mode: str = "deterministic"
    custom_argv: Optional[List[str]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "config_id": self.config_id,
            "label": self.label,
            "agent_name": self.agent_name,
            "agent_version": self.agent_version,
            "model_id": self.model_id,
            "sampling": self.sampling.to_dict(),
            "agents_md": self.agents_md.to_dict(),
            "skills": [s.to_dict() for s in self.skills],
            "mcp_servers": [m.to_dict() for m in self.mcp_servers],
            "harness_mode": self.harness_mode,
            "custom_argv": list(self.custom_argv) if self.custom_argv is not None else None,
        }

    def config_sha256(self) -> str:
        canonical = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":")).encode("utf-8")
        return sha256_bytes(canonical)


def diff_configurations(baseline: ConfigurationSpec, candidate: ConfigurationSpec) -> List[str]:
    """Return the list of experimental dimensions that differ between two configs."""
    diffs: List[str] = []
    if (baseline.agent_name, baseline.agent_version) != (candidate.agent_name, candidate.agent_version):
        diffs.append("agent")
    if baseline.model_id != candidate.model_id:
        diffs.append("model_id")
    if baseline.sampling.to_dict() != candidate.sampling.to_dict():
        diffs.append("sampling")
    if baseline.agents_md.to_dict() != candidate.agents_md.to_dict():
        diffs.append("agents_md")
    if [s.to_dict() for s in baseline.skills] != [s.to_dict() for s in candidate.skills]:
        diffs.append("skills")
    if [m.to_dict() for m in baseline.mcp_servers] != [m.to_dict() for m in candidate.mcp_servers]:
        diffs.append("mcp_servers")
    if baseline.harness_mode != candidate.harness_mode or baseline.custom_argv != candidate.custom_argv:
        diffs.append("harness")
    return diffs


def validate_paired_configs(
    baseline: ConfigurationSpec,
    candidate: ConfigurationSpec,
    *,
    allow_multi_dimension: bool = False,
) -> List[str]:
    """Enforce that paired comparison varies exactly one experimental dimension by default."""
    if baseline.config_id == candidate.config_id:
        raise ValueError("baseline and candidate must have distinct config_id values")
    diffs = diff_configurations(baseline, candidate)
    if not diffs:
        raise ValueError("baseline and candidate configurations are identical; vary one dimension")
    if len(diffs) > 1 and not allow_multi_dimension:
        raise ValueError(
            f"paired comparison must vary exactly one dimension at a time; found {len(diffs)} differing dimensions: {diffs}"
        )
    return diffs
