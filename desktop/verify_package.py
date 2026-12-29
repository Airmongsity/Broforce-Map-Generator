"""Verify and execute a trusted Windows x64 build in a temporary folder.

    py -3.13 desktop/verify_package.py path/to/your-release.zip

This runs the archive's own Python executable. The internal manifest detects
packaging errors. Verify the release checksum separately before running.
"""
import argparse
import hashlib
import inspect
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import zipfile


def unpack(archive, folder):
    root = folder / "BroGen-Structure"
    files = {}
    seen = set()
    with zipfile.ZipFile(archive) as package:
        for entry in package.infolist():
            name = entry.filename
            parts = name.removesuffix("/").split("/")
            if (name != entry.orig_filename or parts[0] != root.name or
                    any(p in ("", ".", "..") or os.path.isreserved(p) or
                        "\\" in p or ":" in p for p in parts) or
                    name.casefold() in seen or stat.S_ISLNK(entry.external_attr >> 16)):
                raise ValueError(f"Unexpected archive entry {name!r}")
            seen.add(name.casefold())
            if entry.is_dir():
                continue
            path = folder.joinpath(*parts)
            if not path.resolve().is_relative_to(root) or path.suffix.lower() in (".bfc", ".path"):
                raise ValueError(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            with package.open(entry) as src, path.open("xb") as dst:
                while block := src.read(1024 * 1024):
                    dst.write(block)
                    digest.update(block)
            files[path.relative_to(root).as_posix()] = digest.hexdigest()
    files.pop("SHA256SUMS.txt")
    for line in (root / "SHA256SUMS.txt").read_text("utf-8").splitlines():
        expected, name = line.split("  ", 1)
        if not re.fullmatch("[0-9a-f]{64}", expected) or files.pop(name, None) != expected:
            raise ValueError(f"Incorrect, missing or duplicate manifest entry {name!r}")
    if files:
        raise ValueError(f"Files missing from manifest: {sorted(files)}")
    if not (root / "BroGen.exe").is_file():
        raise ValueError("Missing desktop host")
    return root


def exercise():
    # Sent to the extracted interpreter as source. No checkout on sys.path.
    from hashlib import sha256
    import json
    from pathlib import Path
    import sys
    from xml.etree import ElementTree as ET
    root = Path(sys.executable).resolve().parents[1]
    sys.path.insert(0, str(root / "app"))
    import desktop
    import portable_bfc as bfc
    import numpy as np
    from brogen import lighting
    from brogen.structural import cpu

    assert __debug__ and sys.flags.isolated and sys.flags.dont_write_bytecode
    desktop.backend.use_workspace(root / "scratch")
    generator = desktop.Library(desktop.backend, root / "Levels")
    nodes = [[8, 30], [33, 30], [36, 27], [36, 16], [52, 15], [59, 17], [60, 31], [85, 31]]
    seed = 729049470
    options = dict(weather="Night", sketch=nodes)
    for edition in (0, 1):
        args = ("auto", "City", edition, "standard")
        preview = generator.preview(seed, *args, **options)
        view = generator.create(seed, 1, *args, **options)["entries"][0]["new"]
        saved, path = generator.resolve(view["file"])
        assert saved["terrain"] == view["terrain"] and path.parent == root / "Levels"
        assert view["routes"] == preview["routes"] and view["mission"] == preview["mission"]
        assert (generator.root / view["png"]).stat().st_size > 0
        grid = generator.hills.extract(path)
        assert grid.shape == (2, 60, 100) and generator.hills.sha(grid.tobytes()) == view["terrain"]
        level, = bfc.levels(bfc.load(path))
        assert level.findtext("theme") == "City" and level.findtext("weatherType") == "Night"
        items = [(o.findtext("type"), int(o.findtext("variation")),
                  int(o.findtext("position/c")), int(o.findtext("position/r")))
                 for o in level.find("DoodadList")]
        mission = generator.mission.check(grid, view["mission"], items, "City")
        assert mission == view["mission"] and mission["flag"] == nodes[-1]
        if edition == 0:
            report = view["structure"]
            assert report["state"] == "neural" and report["backend"] == "cpu", report
            assert cpu.get_net().get_providers() == ["CPUExecutionProvider"]
            assert lighting.forest.cache_info().currsize and any(o[:2] == ("IndoorDoodad", 15) for o in items)
            seq = iter(view["design"][0]["points"])
            assert all(any(pt == node for pt in seq) for node in nodes)
            initial, roster = grid, sorted(items)
            options["source"] = dict(file=view["file"], terrain=view["terrain"])
        else:
            assert np.array_equal(initial, grid) and roster != sorted(items)
    assert len(generator.catalog(live=True)) == 2

    # A visible optional ladder alone should never be the test oracle.
    # On this leftward finish the camera should first show the actual flag.
    def read_export(view):
        saved, path = generator.resolve(view["file"])
        assert path.parent == generator.levels and saved["event"] == view["event"]
        digest = sha256(path.read_bytes()).hexdigest()
        preview = generator.root / view["png"]
        meta = json.loads(preview.with_suffix(".json").read_bytes())
        level, = bfc.levels(bfc.load(path))
        assert preview.stat().st_size and meta["source_sha256"] == digest
        assert not meta["run_triggers"] and meta["triggers"] == len(level.find("TriggerList"))
        assert level.findtext("onlyTriggersCanWinLevel") == "false"
        return path, digest, level

    def plane_data(level):
        return tuple(ET.tostring(level.find(k)) for k in ("Foreground", "Background"))

    maps = (31007, 1, "auto", "City")
    plain = generator.create(*maps, 0, "standard")["entries"][0]["new"]
    original, digest, base = read_export(plain)
    assert plain["event"]["status"] == "off" and len(base.find("TriggerList")) == 0
    guided = generator.create(*maps, 0, "standard", event_mode="guide")["entries"][0]["new"]
    guided_path, guided_hash, level = read_export(guided)
    assert guided["event"]["mode"] == "guide" and guided["event"]["status"] == "added"
    assert plane_data(base) == plane_data(level)
    assert ET.tostring(base.find("DoodadList")) == ET.tostring(level.find("DoodadList"))
    event, = level.find("TriggerList")
    action, = event.find("actions")
    assert event.findtext("type") == "Area" and action.findtext("type") == "CameraMove"
    target = [int(action.findtext("targetPoint/" + axis)) for axis in ("c", "r")]
    assert target == guided["mission"]["flag"] == [6, 45]

    # Simulate an older desktop index row with no event metadata. Only the
    # extracted scratch workspace is modified, never the campaign itself.
    record = generator.index / (digest + ".json")
    legacy = json.loads(record.read_bytes())
    del legacy["entry"]["new"]["event"]
    record.write_text(json.dumps(legacy), "utf8")
    generator = desktop.Library(desktop.backend, root / "Levels")
    for path, view in ((original, plain), (guided_path, guided)):
        identification = next(k for k, p in generator.files().items() if p == path)
        reopened = generator.open_level({"id": identification})["group"]["entries"][0]["new"]
        assert reopened["file"] == view["file"] and reopened["terrain"] == view["terrain"]
        assert reopened.get("event", {}).get("status", "off") == view["event"]["status"]

    # Remixes must use the newly requested mode, never inherit stale events.
    source = dict(file=guided["file"], terrain=guided["terrain"])
    remix = generator.create(*maps, 1, "standard", source=source)["entries"][0]["new"]
    new_path, _, changed = read_export(remix)
    assert len({original, guided_path, new_path}) == 3
    assert remix["event"]["status"] == "off" and len(changed.find("TriggerList")) == 0
    assert plane_data(changed) == plane_data(level)
    assert ET.tostring(changed.find("DoodadList")) != ET.tostring(level.find("DoodadList"))
    assert sha256(original.read_bytes()).hexdigest() == digest
    assert sha256(guided_path.read_bytes()).hexdigest() == guided_hash
    assert len(generator.catalog(live=True)) == 5
    assert "torch" not in sys.modules
    assert all(Path(p).resolve().is_relative_to(root) for p in sys.path)
    print("OK: City Night, CPU inference, hand-drawn path, BFC readback, fixed-terrain remix")
    print("OK: off/guide/hold terrain, flag target, preview identity and legacy shelf")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="trusted Windows package")
    args = parser.parse_args()
    if os.name != "nt" or not hasattr(os.path, "isreserved"):
        raise SystemExit("Run with Python 3.13 or newer on Windows.")
    with tempfile.TemporaryDirectory(prefix="brogen-verify-") as tmp:
        scratch = Path(tmp).resolve()
        root = unpack(args.archive, scratch)
        env = {key: os.environ[key] for key in ("SystemRoot", "WINDIR")}
        env.update(PATH=str(Path(env["WINDIR"]) / "System32"), TEMP=tmp, TMP=tmp,
                   BROGEN_STRUCTURE="cpu", OPENBLAS_NUM_THREADS="1")
        subprocess.run([str(root / "runtime/python.exe"), "-I", "-B", "-X", "utf8",
                        "-c", inspect.getsource(exercise) + "\nexercise()"],
                       check=True, cwd=scratch, env=env, timeout=180)


if __name__ == "__main__":
    main()
