"""Host-only GitHub attestation verification and official image resolution."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

REPO = "silvercolt/Slice-Studio"
WORKFLOW = REPO + "/.github/workflows/release.yml"
ROLES = {
    "dashboard": "silvercolt/slice-studio",
    "connector": "silvercolt/slice-studio-connector",
    "vision": "silvercolt/slice-studio-vision",
}
ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / "VERSION").read_text().strip()
MODEL = "0a6ebd8e30dbf6a450c50f9c0a5406f04ba7eb1c99fd5996e888c78bb383b9aa"


def run(*args):
    return subprocess.check_output(args, text=True, timeout=600).strip()


def digest(value):
    if not isinstance(value, str) or not re.fullmatch("sha256:[0-9a-f]{64}", value):
        raise ValueError("Invalid image digest")
    return value


def revision(value):
    if not re.fullmatch("[a-f0-9]{40}(?:[a-f0-9]{24})?", value):
        raise ValueError("Use the exact trusted commit")
    return value


def inspect(ref):
    platform, config = run(
        "docker", "image", "inspect", "--format", "{{.Os}}/{{.Architecture}} {{.Id}}", ref
    ).split()
    if platform != "linux/amd64":
        raise ValueError("Unsupported platform")
    return digest(config)


def metadata(commit):
    return dict(
        schema=1,
        version=VERSION,
        channel="main",
        commit=revision(commit),
        platform="linux/amd64",
        model=MODEL,
    )


def generate(commit, lines):
    records = dict(line.split() for line in lines)
    images = {}
    for role, repo in ROLES.items():
        tag = repo + ":" + VERSION
        ref = records[tag]
        name, manifest = ref.split("@")
        if name != repo:
            raise ValueError("Image substitution")
        images[role] = dict(manifest=digest(manifest), config=inspect(tag))
    return dict(metadata(commit), images=images)


def validate(doc, commit):
    images = doc["images"]
    if doc != dict(metadata(commit), images=images) or set(images) != set(ROLES):
        raise ValueError("Wrong release or roles")
    for image in images.values():
        if set(image) != {"manifest", "config"}:
            raise ValueError("Wrong image schema")
        digest(image["manifest"])
        digest(image["config"])
    return images


def signed(folder, commit, roots=None):
    with tempfile.TemporaryDirectory() as temp:
        manifest = Path(temp) / "release.json"
        manifest.write_bytes((folder / "release.json").read_bytes())
        cmd = [
            "gh",
            "attestation",
            "verify",
            str(manifest),
            "--repo",
            REPO,
            "--bundle",
            str(folder / "release.sigstore.json"),
            "--signer-workflow",
            WORKFLOW,
            "--source-ref",
            "refs/heads/main",
            "--source-digest",
            revision(commit),
            "--cert-oidc-issuer",
            "https://token.actions.githubusercontent.com",
            "--cert-identity",
            "https://github.com/" + WORKFLOW + "@refs/heads/main",
            "--deny-self-hosted-runners",
        ]
        if roots:
            cmd.extend(["--custom-trusted-root", roots])
        run(*cmd)
        raw = manifest.read_bytes()
        return validate(json.loads(raw), commit), hashlib.sha256(raw).hexdigest()


def resolve(folder, commit, roots=None):
    images, proof = signed(folder, commit, roots)
    refs = []
    for role, repo in ROLES.items():
        record = images[role]
        ref = repo + "@" + digest(record["manifest"])
        if not roots:
            run("docker", "pull", ref)
        if inspect(ref) != record["config"]:
            raise ValueError("Configuration mismatch")
        refs.append(ref)
    return [proof, *refs]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("generate", "verify"))
    parser.add_argument("commit")
    args = parser.parse_args()
    if args.mode == "generate":
        lines = Path("image-digests.txt").read_text().splitlines()[2:]
        doc = generate(args.commit, lines)
        Path("release.json").write_text(json.dumps(doc, sort_keys=True))
    else:
        folder = Path(os.environ["STUDIO_EVIDENCE"])
        print(*resolve(folder, args.commit, os.getenv("STUDIO_TRUSTED_ROOT")))


if __name__ == "__main__":
    main()
