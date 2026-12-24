"""`bin/build --api`: a terrain from WaniKani's API, by one command (T5.6).

1. Fetch the pinned public datasets (a hash check once they are here).
2. Make neural/'s environment if it is missing, and fetch the pinned model.
3. Refresh the WaniKani API's cache: /user for the subscription line, then only the subjects
   changed since the last refresh, asked conditionally (wanikani_api.py).
4. Embed the meanings the pinned vectors file lacks, if any (neural/run.py).
5. Build, from the API's cache. Subjects new since the pinned atlas was cut are placed into it
   (T7), and those WaniKani hid are left out; the atlas itself is never re-cut here.
6. Run the tests. The hermetic ones must pass. The ones about the real data (test_real_cache)
   run against the API's subjects: WaniKani edits its content, so a test naming a subject it
   has since changed is reported, and the run goes on.
7. Print the diff against the previous build in the output directory.
A failed step 1-5, or a failed hermetic test (the repository check among them), stops it.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

from . import build as builder
from . import diff, drift, sources, wanikani_api

REPO = builder.REPO
VENV = REPO / "neural" / ".venv"
PYTHON = VENV / "bin" / "python"
REAL_DATA_TESTS = "tests.test_real_cache"


class Stop(RuntimeError):
    pass


def _run(command, log, env=None, check=True):
    log("$ " + " ".join(str(c) for c in command))
    done = subprocess.run([str(c) for c in command], cwd=REPO, env=env)
    if check and done.returncode:
        raise Stop(f"{Path(str(command[0])).name} {' '.join(map(str, command[1:3]))} failed "
                   f"({done.returncode})")
    return done.returncode


def neural_environment(log):
    """neural/.venv, made from neural/requirements.txt the first time."""
    if PYTHON.exists():
        return
    log(f"making neural/'s environment in {VENV.relative_to(REPO)} (once): onnxruntime, "
        "tokenizers and numpy, at the versions neural/requirements.txt pins")
    _run([sys.executable, "-m", "venv", VENV], log)
    _run([PYTHON, "-m", "pip", "install", "--quiet", "-r", REPO / "neural" / "requirements.txt"],
         log)


def chosen_model():
    """(configuration, model) the benchmark chose, from neural/'s JSON files alone."""
    config = json.loads((REPO / "neural" / "benchmark.json").read_text("utf-8"))["chosen"]
    spec = json.loads((REPO / "neural" / "models.json").read_text("utf-8"))
    return config, spec["configurations"][config]["model"]


def test_modules():
    return sorted(f"tests.{p.stem}" for p in (REPO / "tests").glob("test_*.py"))


def previous_build(out_dir, version):
    """The manifest of the newest other build in out_dir, or None."""
    found = []
    for path in Path(out_dir).glob("terrain-*.manifest.json"):
        record = json.loads(path.read_text("utf-8"))
        if record["version"] != version and (Path(out_dir) / record["file"]).exists():
            found.append((record["built_at"], path.name, record))
    return max(found)[2] if found else None


def run(out_dir=builder.DEFAULT_OUT, api_dir=wanikani_api.DEFAULT_DIR, token_file=None,
        log=print):
    out_dir, api_dir = Path(out_dir), Path(api_dir)
    log("== 1. the public datasets")
    sources.fetch(log=log)

    log("== 2. the model")
    neural_environment(log)
    config, model = chosen_model()
    _run([PYTHON, "-m", "neural", "fetch", model], log)

    log("== 3. WaniKani's subjects")
    try:
        result = wanikani_api.fetch(wanikani_api.load_token(token_file), api_dir, log=log)
    except (wanikani_api.APIError, OSError) as e:
        raise Stop(f"fetching from WaniKani: {e}") from None
    wanikani_api.report(result, wanikani_api.load(api_dir), log=log)

    log("== 4. the meanings' vectors")
    _run([PYTHON, "-m", "neural", "embed", config, "--api", api_dir], log)

    log("== 5. the build")
    path, record = builder.build(out_dir=out_dir, api=api_dir)
    log(f"{path}\n  version {record['version']}, {record['bytes'] / 1e6:.1f} MB, "
        f"{sum(record['counts']['relations'].values())} relations, WaniKani as of "
        f"{result['updated_after']}")
    atlas = record["counts"].get("atlas") or {}
    if atlas.get("version"):
        for name, c in sorted(atlas["maps"].items()):
            log(f"  atlas {atlas['version']}, {name}: {c['from_the_cut']} as cut, {c['placed']} "
                f"placed, {c['left_out']} left out"
                + (f", {c['not_placed']} NOT PLACED (the manifest's notes)" if c["not_placed"]
                   else ""))
    else:
        log("  no atlas is pinned, so the atlas tables are empty (atlas/README.md)")
    for line in drift.drift(path):  # T7.2: never invisible
        log(f"  {line}")

    log("== 6. the tests")
    hermetic = [m for m in test_modules() if m != REAL_DATA_TESTS]
    _run([sys.executable, "-m", "unittest", "-q", *hermetic], log)
    env = dict(os.environ, TERRAIN_REAL_INPUT=f"api:{api_dir}")
    real = _run([sys.executable, "-m", "unittest", "-q", REAL_DATA_TESTS], log, env=env,
                check=False)
    if real:
        log("  some facts about the real data no longer hold in WaniKani's current subjects "
            "(above). Reported, not stopped: WaniKani edits its content; update the test or "
            "the fixture when the change is understood.")

    log("== 7. what changed")
    previous = previous_build(out_dir, record["version"])
    if previous is None:
        log("no earlier build here to compare with")
    else:
        log(f"against {previous['file']} (built {previous['built_at']}):")
        log(diff.report(out_dir / previous["file"], path))
    return path


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(prog="bin/build --api")
    parser.add_argument("--out", default=str(builder.DEFAULT_OUT))
    parser.add_argument("--dir", default=str(wanikani_api.DEFAULT_DIR),
                        help="the WaniKani API's cache (default %(default)s)")
    parser.add_argument("--token-file", help="a file holding the token, mode 600 (or set "
                                             "WANIKANI_API_TOKEN_FILE, or WANIKANI_API_TOKEN)")
    args = parser.parse_args(argv)
    try:
        run(args.out, args.dir, args.token_file)
    except (Stop, sources.SourceError) as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
