#!/usr/bin/env python3
"""Assemble the preview Docker-save/OCI archive from a verified runtime and new local build.

No network, Docker daemon, archive extraction, or production credentials are used.
The stable image's Linux amd64 runtime layers are reused byte for byte, with a
new highest layer containing the fresh coturn binaries and the release inputs.
"""
import gzip
import hashlib
import io
import json
from datetime import datetime, timezone
from pathlib import Path
import re
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
BASE_ARCHIVE = "026af3cfc8c8c849799e87e0e8be13c477fc2a47280df3f969861717a8d2eb31"
BASE_CONFIG = "6f11897ed6026beca0d37562b88457c3fe4a48ef5ecec9817d354f2b237c3d2b"
SOURCE_TARBALL = "28d55294ac596fbd129b293a85e7bb1c5dc4bd15b7fb55c500f355149e5f4e28"
COTURN_PATCH = "c3582728b2b221e7c8713eef0e6b638edc4919507c587f882c8e01e795ad36c3"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def read_member(bundle, name):
    member = bundle.getmember(name)
    if not member.isfile():
        raise ValueError("Unexpected archive member type: " + name)
    with bundle.extractfile(member) as stream:
        return stream.read()


def add_member(bundle, name, data, mode=0o644):
    record = tarfile.TarInfo(name)
    record.size = len(data)
    record.mode = mode
    bundle.addfile(record, io.BytesIO(data))


def descriptor(raw, media_type):
    return {"digest": "sha256:" + sha(raw), "size": len(raw), "mediaType": media_type}


def build(base, build_dir, output):
    if output.exists():
        raise ValueError("Use a fresh output file")
    git = lambda *args: subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()
    version = (ROOT / "VERSION").read_text().strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+-preview\.[1-9]\d*", version):
        raise ValueError("A numbered preview VERSION is required")
    if git("status", "--porcelain"):
        raise ValueError("A clean source commit is required")
    if sha((ROOT / "server/coturn-own-ula.patch").read_bytes()) != COTURN_PATCH:
        raise ValueError("Unexpected coturn patch")
    with base.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != BASE_ARCHIVE:
            raise ValueError("Unverified stable runtime image archive")
    revision, tree = git("rev-parse", "HEAD"), git("rev-parse", "HEAD^{tree}")
    made = datetime.fromisoformat(git("show", "-s", "--format=%cI", "HEAD")).astimezone(timezone.utc)
    created = made.isoformat().replace("+00:00", "Z")
    tag = "localaudio-ningq:" + version
    method = "LocalAudio offline preview: fresh coturn 4.18.0 build and committed runtime scripts"

    files = {}
    for name in ("turnserver", "turnutils_stunclient"):
        data = (build_dir / "bin" / name).read_bytes()
        # ELF64, little-endian, x86-64.
        if data[:6] != b"\x7fELF\x02\x01" or data[18:20] != b"\x3e\x00":
            raise ValueError("Expected a built Linux amd64 binary: " + name)
        files["usr/bin/" + name] = (data, 0o755)
    for name in ("entrypoint.sh", "healthcheck.sh", "denied-peers.conf", "ipv6.awk", "THIRD_PARTY_NOTICES.txt"):
        files["opt/ts3-relay/" + name] = (
            (ROOT / "server" / name).read_bytes(),
            0o555 if name.endswith(".sh") else 0o444)
    files["usr/share/doc/coturn/LICENSE"] = ((build_dir / "LICENSE").read_bytes(), 0o644)

    blob_dir = "blobs/sha256/"
    raw_layers, layer_descriptors, base_binaries = {}, [], {}
    with tarfile.open(base, "r:gz") as stable:
        only, = json.loads(read_member(stable, "manifest.json"))
        if only["RepoTags"] != ["localaudio-ningq:local"] or only["Config"] != blob_dir + BASE_CONFIG:
            raise ValueError("Unexpected stable image identity")
        config_bytes = read_member(stable, only["Config"])
        if sha(config_bytes) != BASE_CONFIG:
            raise ValueError("Stable config checksum mismatch")
        config = json.loads(config_bytes)
        if (config["os"], config["architecture"], config["config"]["User"]) != ("linux", "amd64", "65534:65534"):
            raise ValueError("Unexpected stable image platform or user")
        for name, expected in zip(only["Layers"], config["rootfs"]["diff_ids"], strict=True):
            raw = read_member(stable, name)
            if name != blob_dir + sha(raw):
                raise ValueError("Stable layer checksum mismatch")
            plain = gzip.decompress(raw)
            if expected != "sha256:" + sha(plain):
                raise ValueError("Stable layer content mismatch")
            with tarfile.open(fileobj=io.BytesIO(plain), mode="r:") as layer:
                for path in ("usr/bin/turnserver", "usr/bin/turnutils_stunclient"):
                    if path in layer.getnames():
                        base_binaries[path] = sha(read_member(layer, path))
            raw_layers[name] = raw
            layer_descriptors.append(descriptor(raw, "application/vnd.oci.image.layer.v1.tar+gzip"))

    if set(base_binaries) != {"usr/bin/turnserver", "usr/bin/turnutils_stunclient"}:
        raise ValueError("Could not identify stable coturn binaries")
    if any(sha(files[name][0]) == digest for name, digest in base_binaries.items()):
        raise ValueError("This preview assembly requires distinct fresh binaries, not a stable binary copy")

    layer_buffer = io.BytesIO()
    with tarfile.open(fileobj=layer_buffer, mode="w", format=tarfile.USTAR_FORMAT) as layer:
        for name, (data, mode) in sorted(files.items()):
            add_member(layer, name, data, mode)
    top = layer_buffer.getvalue()
    raw_top = gzip.compress(top, compresslevel=9, mtime=0)
    raw_layers[blob_dir + sha(raw_top)] = raw_top
    layer_descriptors.append(descriptor(raw_top, "application/vnd.oci.image.layer.v1.tar+gzip"))

    config["created"] = created
    config["config"].setdefault("Labels", {}).update({
        "org.opencontainers.image.title": "LocalAudio Server (Preview)",
        "org.opencontainers.image.version": version,
        "org.opencontainers.image.revision": revision,
        "org.opencontainers.image.source": "https://github.com/NingQ197/LocalAudio-NingQ",
        "io.localaudio.source.tree": tree,
        "io.localaudio.runtime.base.archive.sha256": BASE_ARCHIVE,
        "io.localaudio.coturn.source.sha256": SOURCE_TARBALL,
        "io.localaudio.coturn.build": "fresh-offline-compile",
    })
    config["rootfs"]["diff_ids"].append("sha256:" + sha(top))
    config.setdefault("history", []).append({"created": created, "created_by": method})
    cfg = encode(config)
    cfg_path = blob_dir + sha(cfg)
    oci_manifest = {
        "schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
        "config": descriptor(cfg, "application/vnd.oci.image.config.v1+json"),
        "layers": layer_descriptors,
    }
    manifest = encode(oci_manifest)
    oci_entry = descriptor(manifest, "application/vnd.oci.image.manifest.v1+json")
    oci_entry["annotations"] = {"org.opencontainers.image.ref.name": tag, "io.containerd.image.name": tag}
    oci_entry["platform"] = {"os": "linux", "architecture": "amd64"}
    index = encode({"schemaVersion": 2, "manifests": [oci_entry]})
    docker_manifest = encode([{"Config": cfg_path, "RepoTags": [tag], "Layers": list(raw_layers)}])

    with output.open("xb") as dest, gzip.GzipFile(filename="", fileobj=dest, mode="wb", compresslevel=1, mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode="w|", format=tarfile.USTAR_FORMAT) as out:
            for name, data in raw_layers.items():
                add_member(out, name, data)
            add_member(out, cfg_path, cfg)
            add_member(out, blob_dir + sha(manifest), manifest)
            add_member(out, "manifest.json", docker_manifest)
            add_member(out, "index.json", index)
            add_member(out, "oci-layout", b'{"imageLayoutVersion":"1.0.0"}\n')
    print(encode({
        "image_tag": tag, "image_id": "sha256:" + sha(cfg), "source_commit": revision,
        "source_tree": tree, "old_binaries": base_binaries,
        "new_release_file_sha256": {name: sha(pair[0]) for name, pair in files.items()},
        "runtime_base_archive_sha256": BASE_ARCHIVE, "coturn_source_sha256": SOURCE_TARBALL,
        "coturn_patch_sha256": COTURN_PATCH, "app_layer_diff_id": "sha256:" + sha(top),
        "recipe": method,
    }).decode().strip())


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("Usage: assemble_preview_image.py VERIFIED_V2.1.0_IMAGE.tar.gz COTURN_BUILD_DIR OUTPUT.tar.gz")
    build(*map(Path, sys.argv[1:]))
