"""python3 -m terrain <command>. See README.md."""

import argparse
import sys

from . import build as builder


def _build(args):
    path, record = builder.build(args.cache, args.out, api=args.api)
    print(f"{path}")
    print(f"  version {record['version']}  sha256 {record['sha256'][:16]}  "
          f"{record['bytes'] / 1e6:.1f} MB")
    for kind, counts in record["counts"].items():
        print(f"  {kind}: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    print("  notes: " + ", ".join(f"{k} {v['count']}" for k, v in record["notes"].items()))
    print(f"  PRIVATE: {record['notice']}")


def _fetch(args):
    from . import sources
    sources.fetch(pin=args.pin)


def _fetch_wanikani(args):
    from . import wanikani_api
    return wanikani_api.main_fetch(args.token_file, args.dir)


def _compare_inputs(args):
    from . import compare
    return compare.main(args.cache, args.api, args.out)


def _update_wiktionary(args):
    from . import sources
    sources.update_wiktionary()


def _dump(args):
    from . import store
    sys.stdout.write(store.dump(args.file))


def _diff(args):
    from . import diff
    sys.stdout.write(diff.report(args.old, args.new, examples=args.examples))


def _check_decoder(args):
    from . import checks
    return checks.check_decoder(args.cache, args.proto)


def _check_repo(args):
    from . import checks
    return checks.check_repository(args.cache)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m terrain")
    commands = parser.add_subparsers(dest="command", required=True)

    p = commands.add_parser("build", help="build dist/terrain-<version>.sqlite from the API's "
                                          "cache (--api) or, deprecated, the app's cache")
    p.add_argument("--cache", default=builder.DEFAULT_CACHE,
                   help="DEPRECATED input (T5.1; use --api): the SCRUBBED tsurukame cache "
                        "(default: %(default)s)")
    p.add_argument("--api", nargs="?", const=str(builder.wanikani_api.DEFAULT_DIR),
                   metavar="DIR", help="build from the WaniKani API's cache instead "
                   "(fetch-wanikani fills it; default %(const)s)")
    p.add_argument("--out", default=str(builder.DEFAULT_OUT), help="default: %(default)s")
    p.set_defaults(run=_build)

    p = commands.add_parser("fetch-wanikani",
                            help="refresh the WaniKani API's cache of subjects (T5); the token "
                                 "comes from WANIKANI_API_TOKEN or a file")
    p.add_argument("--token-file", help="a file holding the token, mode 600 (or set "
                                        "WANIKANI_API_TOKEN_FILE, or WANIKANI_API_TOKEN)")
    p.add_argument("--dir", default=str(builder.wanikani_api.DEFAULT_DIR),
                   help="default: %(default)s")
    p.set_defaults(run=_fetch_wanikani)

    p = commands.add_parser("compare-inputs",
                            help="a diagnostic: the API's subjects against the fork's cache, "
                                 "and a build of each, every difference explained")
    p.add_argument("--cache", default=builder.DEFAULT_CACHE)
    p.add_argument("--api", default=str(builder.wanikani_api.DEFAULT_DIR))
    p.add_argument("--out", help="build both here and diff them (a scratch directory)")
    p.set_defaults(run=_compare_inputs)

    p = commands.add_parser("fetch", help="download the pinned public datasets into sources/")
    p.add_argument("--pin", action="store_true",
                   help="record the sha256 of any lock entry that has none yet")
    p.set_defaults(run=_fetch)

    p = commands.add_parser("update-wiktionary",
                            help="pin the Wiktionary verb pairs to the pages' current revisions")
    p.set_defaults(run=_update_wiktionary)

    p = commands.add_parser("dump", help="a terrain file as canonical text")
    p.add_argument("file")
    p.set_defaults(run=_dump)

    p = commands.add_parser("diff", help="what changed between two terrain files")
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--examples", type=int, default=5, help="examples per change (default 5)")
    p.set_defaults(run=_diff)

    p = commands.add_parser("check-decoder",
                            help="compare the decoder with protobuf's own parser, every subject")
    p.add_argument("--cache", default=builder.DEFAULT_CACHE)
    p.add_argument("--proto", default=str(builder.REPO.parent / "tsurukame" / "tsurukame" / "proto" / "wanikani_api.proto"))
    p.set_defaults(run=_check_decoder)

    p = commands.add_parser("check-repo",
                            help="no WaniKani prose, token or dataset anywhere in the repository")
    p.add_argument("--cache", default=builder.DEFAULT_CACHE)
    p.set_defaults(run=_check_repo)

    args = parser.parse_args(argv)
    return args.run(args) or 0


if __name__ == "__main__":
    sys.exit(main())
