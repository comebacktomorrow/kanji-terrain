"""Kanji terrain: an offline build of how WaniKani subjects relate to each other.

The output describes kanji and words, never the learner. See BRIEF.md for the rules and
FORMAT.md for the contract the built file keeps.
"""

# The contract's version. Bump it when a table, a column, a dimension, a relation type or an
# evidence key changes meaning; consumers check it (it is also the file's PRAGMA user_version).
FORMAT_VERSION = 1

# The builder's own version, for people. The build identity also hashes the builder's source
# (build.builder_sha256), so an unbumped code change still produces a new version.
BUILDER_VERSION = "0.1.0"
