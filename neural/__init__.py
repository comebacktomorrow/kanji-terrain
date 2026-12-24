"""T4a's model runs: embeddings of WaniKani's meanings, made outside the build.

The build never runs a model (BRIEF.md §3): this package makes a vectors file, the lock pins it
by hash, and the build copies it into the terrain file. It has its own dependencies
(neural/requirements.txt), in its own virtual environment; nothing in terrain/ imports it.
"""
