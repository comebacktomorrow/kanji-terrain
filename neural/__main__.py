"""neural/.venv/bin/python -m neural <command>. See neural/README.md."""

import argparse
import json
import random
import sys

from terrain import build as terrain_build

from . import models


def _fetch(args):
    models.fetch(args.models or None, pin=args.pin)


def _check(args):
    from .check import check
    from .run import meanings
    sample = random.Random(20260925).sample(meanings(args.cache), 40)
    spec = models.load()
    results = [check(key, sample) for key in args.configurations or spec["configurations"]]
    return 0 if all(results) else 1


def _benchmark(args):
    from . import benchmark
    return benchmark.run(args.configurations or None, cache=args.cache, terrain=args.terrain)


def _embed(args):
    from . import run
    run.embed(args.configuration or run.chosen(), cache=args.cache, api=args.api)


def _embed_strings(args):
    """Strings as a JSON list on stdin; {string: vector} as JSON on stdout. The sink's analysis
    embeds typed answers this way, with the configuration the terrain file names, after
    normalizing them by the file's meaning rule."""
    from .embedder import Embedder
    embedder = Embedder(args.configuration)
    texts = json.load(sys.stdin)
    json.dump({t: [float(x) for x in embedder.embed(t)] for t in texts}, sys.stdout)
    sys.stdout.write("\n")


def _verify(args):
    from . import run
    return run.verify(args.file, count=args.count)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m neural")
    commands = parser.add_subparsers(dest="command", required=True)

    p = commands.add_parser("fetch", help="download the pinned models into sources/models/")
    p.add_argument("models", nargs="*")
    p.add_argument("--pin", action="store_true", help="record any sha256 still empty")
    p.set_defaults(run=_fetch)

    p = commands.add_parser("check", help="each configuration against its model's reference")
    p.add_argument("configurations", nargs="*")
    p.add_argument("--cache", default=terrain_build.DEFAULT_CACHE)
    p.set_defaults(run=_check)

    p = commands.add_parser("benchmark", help="compare configurations on reference data")
    p.add_argument("configurations", nargs="*")
    p.add_argument("--cache", default=terrain_build.DEFAULT_CACHE)
    p.add_argument("--terrain", required=True, help="a built terrain file (T3 or later)")
    p.set_defaults(run=_benchmark)

    p = commands.add_parser("embed", help="the vectors file for one configuration, pinned; "
                                          "only the meanings the pinned file lacks are embedded")
    p.add_argument("configuration", nargs="?",
                   help="default: the one neural/benchmark.json chose")
    p.add_argument("--cache", default=terrain_build.DEFAULT_CACHE)
    p.add_argument("--api", nargs="?", const=str(terrain_build.wanikani_api.DEFAULT_DIR),
                   metavar="DIR", help="the meanings of the WaniKani API's cache instead")
    p.set_defaults(run=_embed)

    p = commands.add_parser("embed-strings", help="embed a JSON list of strings from stdin")
    p.add_argument("configuration")
    p.set_defaults(run=_embed_strings)

    p = commands.add_parser("verify", help="re-embed a sample of a vectors file and compare")
    p.add_argument("file")
    p.add_argument("--count", type=int, default=500)
    p.set_defaults(run=_verify)

    args = parser.parse_args(argv)
    return args.run(args) or 0


if __name__ == "__main__":
    sys.exit(main())
