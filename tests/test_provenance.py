import json
import subprocess
import pytest
from deploy import provenance as p

SHA = "a" * 64
CONFIG = "sha256:" + "a" * 64
DIGEST = "sha256:" + "b" * 64


@pytest.fixture
def manifest(monkeypatch, tmp_path):
    calls = []

    def run(*args):
        calls.append(args)
        if args[1] == "image":
            return "linux/amd64 " + CONFIG
        return ""

    monkeypatch.setattr(p, "run", run)
    doc = p.generate(SHA, [f"{r}:{p.VERSION} {r}@{DIGEST}" for r in p.ROLES.values()])
    (tmp_path / "release.json").write_text(json.dumps(doc))
    (tmp_path / "release.sigstore.json").write_text("{}")
    (tmp_path / "roots.json").write_text("{}")
    return doc, calls


def test_official(tmp_path, manifest):
    doc, calls = manifest
    proof, *refs = p.resolve(tmp_path, SHA)
    assert len(proof) == 64
    assert refs == [r + "@" + DIGEST for r in p.ROLES.values()]
    verify = next(c for c in calls if c[0] == "gh")
    assert "refs/heads/main" in verify and SHA in verify and p.WORKFLOW in verify
    assert "--deny-self-hosted-runners" in verify
    assert len([c for c in calls if c[1] == "pull"]) == 3
    calls.clear()
    assert p.resolve(tmp_path, SHA, tmp_path / "roots.json")[0] == proof
    assert "--custom-trusted-root" in calls[0]
    assert not any(c[1] == "pull" for c in calls)
    for field in [*p.metadata(SHA), "images"]:
        with pytest.raises(ValueError):
            p.validate(dict(doc, **{field: "dev"}), SHA)
    with pytest.raises(ValueError):
        p.validate(doc, "f" * 64)
    with pytest.raises(ValueError):
        p.revision("main")
    doc["images"]["vision"]["manifest"] = "latest"
    with pytest.raises(ValueError):
        p.validate(doc, SHA)


def test_reject_untrusted_paths(tmp_path, manifest):
    with pytest.raises(ValueError):
        p.trusted_path("--untrusted")
    with pytest.raises(ValueError):
        p.trusted_path(tmp_path / ".." / "outside")
    link = tmp_path / "linked"
    link.symlink_to(tmp_path / "roots.json")
    with pytest.raises(ValueError):
        p.resolve(tmp_path, SHA, link)
    (tmp_path / "release.sigstore.json").write_bytes(b"")
    with pytest.raises(ValueError):
        p.resolve(tmp_path, SHA)
    assert not any(call[0] == "gh" for call in manifest[1])


def test_verify_first(tmp_path, manifest, monkeypatch):
    def reject(*args):
        assert args[0] == "gh"
        raise subprocess.CalledProcessError(1, args)

    monkeypatch.setattr(p, "run", reject)
    with pytest.raises(subprocess.CalledProcessError):
        p.resolve(tmp_path, SHA)
    monkeypatch.setattr(p, "run", lambda *args: "linux/arm64 " + CONFIG)
    with pytest.raises(ValueError, match="platform"):
        p.resolve(tmp_path, SHA)
    monkeypatch.setattr(p, "run", lambda *args: "linux/amd64 " + DIGEST)
    with pytest.raises(ValueError, match="mismatch"):
        p.resolve(tmp_path, SHA)
    with pytest.raises(ValueError, match="substitution"):
        p.generate(SHA, [f"{r}:{p.VERSION} other@{DIGEST}" for r in p.ROLES.values()])


def test_release_inputs(tmp_path, manifest, monkeypatch, capsys):
    from tools import release_inputs
    import sys

    preview = tmp_path / "compose.prebuilt.yaml"
    preview.write_bytes((p.ROOT / preview.name).read_bytes())
    checks = tmp_path / "checks.md"
    checks.write_text("evidence")
    lines = [f"Slice Studio {p.VERSION}", f"Commit {SHA}"]
    lines.extend(f"{r}:{p.VERSION} {r}@{DIGEST}" for r in p.ROLES.values())
    inventory = tmp_path / "image-digests.txt"
    inventory.write_text(chr(10).join(lines))
    monkeypatch.setattr(sys, "argv", ["check", str(tmp_path), SHA])
    release_inputs.main()
    assert "Inputs match" in capsys.readouterr().out
    for change in (
        lines[:-1],
        lines + lines[-1:],
        [*lines[:-1], lines[-1].replace(DIGEST, CONFIG)],
        lines[1:],
    ):
        inventory.write_text(chr(10).join(change))
        with pytest.raises(ValueError):
            release_inputs.check(tmp_path, SHA)
    inventory.write_text(chr(10).join(lines))
    checks.write_text("")
    with pytest.raises(ValueError, match="validation"):
        release_inputs.check(tmp_path, SHA)
    preview.write_text("wrong")
    with pytest.raises(SystemExit):
        release_inputs.main()
    assert "Stop and verify" in capsys.readouterr().err
