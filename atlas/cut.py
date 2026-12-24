"""The cut: T7's maps and regions, from one built terrain file (BRIEF.md T7; atlas/README.md).

Three maps, each a different claim about what "near" means:

- `meaning`: each subject's primary meaning, as the terrain's meaning vector (T4a).
- `shape`: the visual and component relations (T1's components, T3's shape_neighbour, T6's
  parts in the same slot, WaniKani's visually similar kanji). A word is placed by its kanji.
- `graph`: every relation type the terrain file has.

For each map:

1. **Positions**: t-SNE, on the meaning vectors, or on each subject's row of the map's relation
   graph reduced by a truncated SVD (the prototype's method, practice-sink viz/layout.py), then
   spread so that no two subjects share a point. Subjects no relation of the map's types reaches
   (on `shape`, the kana-only words) are not laid out by t-SNE, which would scatter them at
   random, but set in rows below the map.
2. **Regions, cut in the source space**, never in the picture, whose distances between clusters
   mean nothing: on `meaning`, Ward's agglomerative clustering of the vectors; on the relation
   maps, Louvain's communities (its first pass), merged pair by pair where the links between two
   communities most exceed what their links overall would give by chance. One tree per map, cut
   at each level's count, so every coarse region is made of whole finer ones. The unlinked
   subjects are a region of their own at every level, marked `linked = 0`.
3. **The check**: at each level, how alike a region's members are in the source space (cosine
   on `meaning`; on a relation map, the share of the others in its region a member is linked
   to), against random groups of the same sizes. A level is published only if it is more alike
   than every one of 200 random partitions with its regions' sizes, and each of its regions more
   alike than 95 of 100 random groups of its own size: one region no more alike than a random
   group would link unrelated items (on the first cut, `shape`'s broad level had one of 4,383
   subjects, and was not published). The figures go into the recipe.
4. **Names**: each region's three commonest English words among its members' primary meanings,
   without the words that only make a phrase ("to", "something").
"""

import hashlib
import platform
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

import joblib
import networkx as nx
import numpy as np
import scipy
import sklearn
import threadpoolctl
from scipy.cluster.hierarchy import linkage
from scipy.sparse import coo_matrix, diags, identity
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from sklearn.cluster import ward_tree
from sklearn.decomposition import TruncatedSVD
from sklearn.manifold import TSNE
from threadpoolctl import threadpool_limits

from terrain import atlas as atlas_file
from terrain import embeddings, sources, store

KEY = atlas_file.SOURCE
SEED = 20260928
LEVEL_NAMES = ("broad", "middle", "fine")
# The broad counts BRIEF.md T7.1's rule chooses among (atlas/sweep.py).
BROAD_CANDIDATES = (12, 16, 20, 24, 32)


def levels_for(broad):
    """A candidate's counts: the middle four times the broad, the fine four times the middle,
    each rounded to the nearest 10 above 100."""
    return tuple(n if n <= 100 else (n + 5) // 10 * 10 for n in (broad, 4 * broad, 16 * broad))


# Regions per level, coarsest first. `meaning` and `graph`: 24, 96 and 320 (BRIEF.md T7.2,
# 2026-10-04): David chose 24 broad; its fine count by T7.1's pattern, 380, failed on the
# 2026-09-17 subjects (graph: a region of 4 tied at its random groups' edge), and he chose to keep
# 24 and 96 and cut the finest at 320, which passes on both inputs. `shape` keeps T7.1's cut, 16,
# 64 and 260 (T7.2 decision 1: no way of drawing it gave regions both whole and coherent).
LEVELS = (24, 96, 320)
SHAPE_LEVELS = levels_for(16)
CHOSEN_BROAD = 24


def levels_of(name):
    return SHAPE_LEVELS if name == "shape" else LEVELS


# T7.2: on these maps a region may only join groups that touch on the map: two subjects touch when
# either is among the other's MAP_NEIGHBOURS nearest on it; the map's islands are joined by the
# single shortest bridge between them, so a region may cross a bridge but never jump the map.
TOUCHING_MAPS = ("meaning", "graph")
MAP_NEIGHBOURS = 8
SHAPE_TYPES = ("has_component", "same_slot_part", "shape_neighbour", "shared_component",
               "similar_slot_part", "visually_similar")
# The gap each map's subjects are kept apart by, in map units (a map spans about -1..1).
# `meaning` keeps T7's; the relation maps take the largest of GAP_CANDIDATES at which spreading
# moves the median subject no more than 0.5% of the map's width (T7.1; atlas/sweep.py).
GAP_CANDIDATES = tuple(round(0.009 - 0.0005 * k, 4) for k in range(13))  # 0.009 down to 0.003
GAPS = {"meaning": 0.009, "shape": 0.007, "graph": 0.0075}
UNLINKED_NAME = "no relation of this map's types"
# Words that only make a phrase of an English meaning ("to be mixed", "to do something",
# "one's self"), after the meaning rule has lowercased it and dropped its apostrophes.
STOP_WORDS = frozenset("""
a an the to of be been being is are was were am in on at by for with from as and or nor not no
it its it's into onto over off up out about so than that this these those very do does did
something someone somebody somewhere somehow one ones oneself thing things
""".split())

PARAMETERS = {
    "seed": SEED,
    "threads": 1,
    "tsne": {"n_components": 2, "perplexity": 40, "init": "pca", "metric": "cosine",
             "other": "scikit-learn's defaults"},
    "graph_features": {
        "what": "each linked subject's row of the map's adjacency matrix (1 for each linked "
                "pair, whatever its types, and 1 for itself), divided by the square root of the "
                "row's sum, reduced by a truncated SVD",
        "components": 64},
    "normalise": "centred on the median, then scaled so that 99.5% of the absolute coordinates "
                 "are within 1",
    "separation": {"gaps": GAPS, "rounds": 40, "push": 0.6,
                   "what": "pairs closer than the map's gap are pushed apart, 40 times; then, in "
                           "id order, a subject still within a gap of an earlier one moves to the "
                           "nearest free point on a grid of half gaps (terrain/atlas.py)",
                   "gaps_chosen_by": "meaning: T7's; shape and graph: the largest of "
                                     f"{list(GAP_CANDIDATES)} at which the median subject moves "
                                     "no more than 0.5% of the map's width (BRIEF.md T7.1)",
                   "width": "the span in x of the map's linked subjects, after spreading"},
    "unlinked": {"what": "the subjects no relation of the map's types reaches: in rows of 15 "
                         "below the map, by id, two gaps apart", "per_row": 15},
    "levels": {"counts": {"meaning": list(LEVELS), "graph": list(LEVELS),
                          "shape": list(SHAPE_LEVELS)},
               "names": list(LEVEL_NAMES),
               "chosen_by": "BRIEF.md T7.2: on meaning and graph, the counts David chose, every "
                            "level of which passes on the terrain file of the cut and on the "
                            "2026-09-17 subjects built with the cut's code: 24 broad and 96 middle, "
                            "and 320 fine (T7.1's pattern gives 380, which failed on the 2026-09-17 "
                            "subjects: graph, a region of 4 tied at its random groups' edge); "
                            "shape keeps T7.1's 16, 64 and 260"},
    "touching": {"maps": list(TOUCHING_MAPS), "neighbours": MAP_NEIGHBOURS,
                 "what": "Ward's agglomerative clustering in the map's source space (scikit-learn's "
                         "ward_tree), joining two groups only where they touch on the map: two "
                         "subjects touch when either is among the other's nearest on the map; the "
                         "map's islands are joined, smallest first, each to the nearest subject "
                         "outside it, by one bridge",
                 "features": {"meaning": "the unit meaning vectors",
                              "graph": "the graph features t-SNE is given, each row scaled to "
                                       "unit length"}},
    "sources": {"near": 10, "what": "for each subject, a digest of what its place was made from "
                                    "(its primary meaning on meaning; its links of the map's "
                                    "types on a relation map) and its nearest subjects in the "
                                    "source space as the build's placement finds them, so a later "
                                    "build can tell a subject whose source has changed (stale)"},
    "ward": "scipy's linkage(method='ward') on the unit vectors (float64)",
    "louvain": {"resolution": 4.0, "pass": "first",
                "what": "networkx's louvain_partitions on the linked subjects, its first pass"},
    "merge": "repeatedly the two communities whose links between them, divided by the product "
             "of their degree sums, are highest (ties: the lowest ids)",
    "check": {"draws": 200, "region_draws": 100, "region_percentile": 95,
              "published_if": "more alike than every random partition with the level's region "
                              "sizes, and every region more alike than the region_percentile "
                              "of random groups of its size",
              "similarity": {"meaning_vectors": "cosine",
                             "relations": "1 for a linked pair of the map's types, else 0"},
              "alike": "each member's mean similarity to the rest of its region, averaged over "
                       "the members of regions of two or more",
              "random_groups": "the same regions' sizes, members drawn at random (a "
                               "permutation of the labels)",
              "worst_region": "the region beating the fewest of its random groups, then the "
                              "least above their region_percentile (the edge)"},
    "names": {"words": 3, "from": "members' primary meanings, by the meaning rule",
              "stop_words": sorted(STOP_WORDS)},
    "drawing": {"centre": "the member nearest the members' mean position",
                "radius": "the 80th percentile of the members' distances from the centre",
                "agreement": "the share of each subject's 10 nearest on the map that are in its "
                             "region, averaged"},
}

PRIVATE = ("PRIVATE. Derived from WaniKani's subjects by way of a terrain file: keep it on "
           "David's machines, like the terrain file (kanji-terrain BRIEF.md section 4).")


def libraries():
    return {"python": platform.python_version(), "numpy": np.__version__,
            "scipy": scipy.__version__, "scikit-learn": sklearn.__version__,
            "networkx": nx.__version__, "threadpoolctl": threadpoolctl.__version__,
            "joblib": joblib.__version__}


def log_time(log, what, started):
    log(f"  {what}: {time.time() - started:.1f} s")


# The input.

class Terrain:
    """What the cut reads of a terrain file: subjects, their primary meanings and meaning
    vectors, and the relations. Reference data only: no learner's data is in the file."""

    def __init__(self, path):
        self.path = Path(path)
        self.sha256 = sources.sha256_file(self.path)
        db = store.open_readonly(self.path)
        try:
            meta = dict(db.execute("SELECT key, value FROM meta"))
            self.version = meta["version"]
            rows = db.execute("SELECT id, type FROM subject ORDER BY id").fetchall()
            self.ids = [sid for sid, _ in rows]
            self.types = {sid: t for sid, t in rows}
            self.primary, self.primary_raw = {}, {}
            for sid, raw, text in db.execute("SELECT subject, meaning, normalized FROM "
                                             "subject_meaning WHERE meaning_type = 'primary' "
                                             "ORDER BY subject, position"):
                self.primary.setdefault(sid, text)
                self.primary_raw.setdefault(sid, raw)
            (self.model,), = db.execute("SELECT key FROM embedding_model").fetchall()
            vectors = dict(db.execute("SELECT text, vector FROM meaning_vector WHERE model = ?",
                                      (self.model,)))
            self.relations = db.execute("SELECT a, b, type FROM relation ORDER BY type, a, b"
                                        ).fetchall()
        finally:
            db.close()
        missing = [sid for sid in self.ids if self.primary.get(sid) not in vectors]
        if missing:
            raise ValueError(f"{len(missing)} subjects have no vector for their primary "
                             f"meaning (first: {missing[:5]}); embed them first")
        self.vectors = np.stack([np.frombuffer(vectors[self.primary[sid]], dtype="<f4")
                                 for sid in self.ids]).astype(np.float64)
        self.index = {sid: k for k, sid in enumerate(self.ids)}

    @property
    def relation_types(self):
        return sorted({t for _, _, t in self.relations})

    def pairs(self, types):
        """Linked pairs (as indices, i < j) of any of `types`, each once."""
        wanted = set(types)
        return sorted({(min(self.index[a], self.index[b]), max(self.index[a], self.index[b]))
                       for a, b, t in self.relations if t in wanted})

    def input(self):
        return {"terrain": self.version, "file": self.path.name, "sha256": self.sha256,
                "subjects": len(self.ids),
                "subjects_sha256": hashlib.sha256(
                    ",".join(map(str, self.ids)).encode()).hexdigest()}


def definitions(terrain):
    """The maps, and the source space each is drawn and cut in."""
    return {
        "meaning": {"kind": "meaning_vectors", "model": terrain.model,
                    "of": "each subject's primary meaning, normalized by the meaning rule"},
        "shape": {"kind": "relations", "types": list(SHAPE_TYPES)},
        "graph": {"kind": "relations", "types": terrain.relation_types},
    }


# Positions.

def tsne(features):
    with threadpool_limits(1):
        return TSNE(n_components=2, perplexity=PARAMETERS["tsne"]["perplexity"],
                    init=PARAMETERS["tsne"]["init"], metric=PARAMETERS["tsne"]["metric"],
                    random_state=SEED, n_jobs=1).fit_transform(features)


def graph_features(n, pairs):
    rows = [i for i, _ in pairs] + [j for _, j in pairs]
    cols = [j for _, j in pairs] + [i for i, _ in pairs]
    adj = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(n, n)).tocsr()
    adj = adj + identity(n, format="csr")
    degree = np.asarray(adj.sum(1)).ravel()
    adj = diags(1 / np.sqrt(degree)) @ adj
    with threadpool_limits(1):
        return TruncatedSVD(n_components=PARAMETERS["graph_features"]["components"],
                            random_state=SEED).fit_transform(adj)


def normalise(xy):
    xy = xy - np.median(xy, axis=0)
    return xy / np.percentile(np.abs(xy), 99.5)


def separate(xy, gap):
    """Push apart pairs closer than the gap (the prototype's pass)."""
    s = PARAMETERS["separation"]
    # float64: t-SNE hands back float32 for float32 input, which would round a free point back
    # to within a gap of its neighbour.
    xy = np.asarray(xy, dtype=np.float64)
    xy, start = xy.copy(), xy.copy()
    for _ in range(s["rounds"]):
        pairs = cKDTree(xy).query_pairs(gap, output_type="ndarray")
        if len(pairs) == 0:
            break
        d = xy[pairs[:, 1]] - xy[pairs[:, 0]]
        dist = np.linalg.norm(d, axis=1)
        same = dist < 1e-9
        d[same] = np.random.default_rng(SEED).normal(size=(same.sum(), 2))
        dist[same] = np.linalg.norm(d[same], axis=1)
        push = (gap - np.minimum(dist, gap)) / 2 * s["push"]
        step = d / dist[:, None] * push[:, None]
        move = np.zeros_like(xy)
        np.add.at(move, pairs[:, 1], step)
        np.add.at(move, pairs[:, 0], -step)
        xy += move
    # The pushes leave dense clusters (subjects whose primary meaning is the same) still
    # crowded. So then, in id order, a subject within a gap of an earlier one moves to the nearest
    # free point on a grid of half gaps: terrain/atlas.py's search, the one the build places new
    # subjects with. After it, no two subjects are closer than the gap.
    occupied, snapped = atlas_file.Occupied(gap), 0
    for k in range(len(xy)):
        x, y = float(xy[k, 0]), float(xy[k, 1])
        if not occupied.free(x, y):
            x, y = atlas_file.free_point(occupied, x, y)
            snapped += 1
        occupied.add((x, y))
        xy[k] = (x, y)
    if len(cKDTree(xy).query_pairs(gap * (1 - 1e-9))):
        raise AssertionError("two subjects are still closer than the gap")
    moved = np.linalg.norm(xy - start, axis=1)
    width = float(xy[:, 0].max() - xy[:, 0].min())
    return xy, {"moved_median": round(float(np.median(moved)), 5),
                "moved_90th_percentile": round(float(np.percentile(moved, 90)), 5),
                "moved_95th_percentile": round(float(np.percentile(moved, 95)), 5),
                "width": round(width, 5),
                "moved_median_share_of_width": round(float(np.median(moved)) / width, 5),
                "moved_to_a_free_point": snapped}


def unlinked_rows(xy, count, gap):
    """Points for the unlinked subjects: rows below the map, two gaps apart."""
    per_row = PARAMETERS["unlinked"]["per_row"]
    step = 2 * gap
    top = float(xy[:, 1].min()) - 4 * gap
    width = (min(count, per_row) - 1) * step
    return np.array([(-width / 2 + (k % per_row) * step, top - (k // per_row) * step)
                     for k in range(count)])


# Regions.

def replay(merges, n, k):
    """Each of n items' cluster after the first n - k merges; merge i joins two clusters
    (items 0..n-1, merge results n, n+1, ...) into n + i."""
    up = list(range(n + len(merges)))
    for i, (a, b) in enumerate(merges[:n - k]):
        up[a] = up[b] = n + i

    def root(x):
        path = []
        while up[x] != x:
            path.append(x)
            x = up[x]
        for p in path:
            up[p] = x
        return x

    return np.array([root(i) for i in range(n)])


def ward_merges(vectors):
    with threadpool_limits(1):
        tree = linkage(vectors, method="ward")
    return [(int(a), int(b)) for a, b in tree[:, :2]]


def first_pass(n, pairs):
    """Louvain's first pass over the linked items, communities as sorted index lists, in the
    order of their smallest member."""
    graph = nx.Graph()
    graph.add_nodes_from(range(n))
    graph.add_edges_from(pairs)
    partitions = nx.community.louvain_partitions(
        graph, resolution=PARAMETERS["louvain"]["resolution"], seed=SEED)
    return sorted((sorted(c) for c in next(partitions)), key=lambda c: c[0])


def community_merges(communities, pairs, stop):
    """Merge communities pair by pair (PARAMETERS["merge"]) down to `stop`."""
    count = len(communities)
    of = {v: k for k, members in enumerate(communities) for v in members}
    degree = [0] * (2 * count)
    between = {}
    for i, j in pairs:
        a, b = of[i], of[j]
        degree[a] += 1
        degree[b] += 1
        if a != b:
            key = (min(a, b), max(a, b))
            between[key] = between.get(key, 0) + 1
    merges, alive = [], count
    while alive > stop:
        if not between:
            raise ValueError(f"the communities stop linking at {alive}, above {stop}")
        a, b = max(between, key=lambda p: (between[p] / (degree[p[0]] * degree[p[1]]),
                                           -p[0], -p[1]))
        new = count + len(merges)
        merges.append((a, b))
        degree[new] = degree[a] + degree[b]
        merged = {}
        for (x, y), w in between.items():
            x, y = (new if x in (a, b) else x), (new if y in (a, b) else y)
            if x != y:
                key = (min(x, y), max(x, y))
                merged[key] = merged.get(key, 0) + w
        between = merged
        alive -= 1
    return merges


# The check.

class Similarity:
    """Each map's similarity in its source space, over the subjects the regions cover."""

    def __init__(self, vectors=None, pairs=None, n=None):
        self.vectors = vectors
        if pairs is not None:
            self.i = np.array([p[0] for p in pairs])
            self.j = np.array([p[1] for p in pairs])
            self.n = n

    def per_member(self, labels, counted):
        """Each counted member's mean similarity to the rest of its region, and its region's
        size."""
        sizes = np.bincount(labels[counted])
        size = sizes[labels[counted]]
        if self.vectors is not None:
            v = self.vectors[counted]
            sums = np.zeros((sizes.size, v.shape[1]))
            np.add.at(sums, labels[counted], v)
            within = np.einsum("ij,ij->i", v, sums[labels[counted]]) - np.einsum("ij,ij->i", v, v)
        else:
            lab = np.full(self.n, -1)
            lab[counted] = labels[counted]
            same = (lab[self.i] == lab[self.j]) & (lab[self.i] >= 0)
            links = (np.bincount(self.i[same], minlength=self.n)
                     + np.bincount(self.j[same], minlength=self.n))
            within = links[counted].astype(float)
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(size > 1, within / (size - 1), np.nan), size

    def alike(self, labels, counted):
        values, size = self.per_member(labels, counted)
        return float(np.nanmean(values[size > 1]))

    def group(self, members):
        """The mean similarity between the members of one group."""
        n = len(members)
        if self.vectors is not None:
            s = self.vectors[members].sum(0)
            return float((s @ s - n) / (n * (n - 1)))
        inside = np.zeros(self.n, dtype=bool)
        inside[members] = True
        return float(2 * (inside[self.i] & inside[self.j]).sum() / (n * (n - 1)))


def check(similarity, labels, counted, rng):
    """The level's figures: alike, against random groups of its sizes, and region by region."""
    c = PARAMETERS["check"]
    real = similarity.alike(labels, counted)
    draws = []
    shuffled = labels.copy()
    for _ in range(c["draws"]):
        shuffled[counted] = labels[counted][rng.permutation(len(counted))]
        draws.append(similarity.alike(shuffled, counted))
    regions = sorted(set(labels[counted].tolist()))
    beaten, loose, worst = 0, [], None
    for region in regions:
        members = counted[labels[counted] == region]
        if len(members) < 2:
            continue
        own = similarity.group(members)
        chance = np.array([similarity.group(rng.choice(counted, len(members), replace=False))
                           for _ in range(c["region_draws"])])
        edge = float(np.percentile(chance, c["region_percentile"]))
        if own > edge:
            beaten += 1
        else:
            loose.append(int(region))
        # The worst region: the fewest random groups beaten, then the least above the edge.
        rank = (int((chance < own).sum()), own - edge)
        if worst is None or rank < worst[0]:
            worst = (rank, {"members": len(members), "alike": round(own, 5),
                            "random_groups_edge": round(edge, 5),
                            "random_groups_beaten": rank[0]})
    return {"alike": round(real, 5),
            "random_groups": {"draws": c["draws"], "mean": round(float(np.mean(draws)), 5),
                              "highest": round(float(np.max(draws)), 5)},
            "more_alike_than_every_random_draw": bool(real > max(draws)),
            "earns_its_place": bool(real > max(draws)) and not loose,
            "regions_checked": beaten + len(loose),
            "regions_more_alike_than_random_groups_of_their_size": beaten,
            "loose": loose,
            "worst_region": worst and worst[1]}


def agreement(xy, labels, counted, k=10):
    """The share of each subject's k nearest on the map that are in its region, averaged."""
    points = xy[counted]
    _, near = cKDTree(points).query(points, k=k + 1)
    lab = labels[counted]
    return round(float((lab[near[:, 1:]] == lab[:, None]).mean()), 4)


# Names.

def words(text):
    return {w for w in re.findall(r"[^\W_]+", text or "") if w not in STOP_WORDS and len(w) > 1}


def region_name(texts):
    counts = Counter(w for t in texts for w in words(t))
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    shared = [w for w, n in ranked if n > 1]
    chosen = (shared or [w for w, _ in ranked])[:PARAMETERS["names"]["words"]]
    return ", ".join(chosen) or "(no English)"


# One map.

def source(terrain, space):
    """The subjects a map lays out and cuts (on a relation map, those its types link) and its
    linked pairs, as indices into them (None on `meaning`)."""
    n = len(terrain.ids)
    if space["kind"] == "meaning_vectors":
        return np.arange(n), None
    pairs = terrain.pairs(space["types"])
    degree = np.bincount([i for p in pairs for i in p], minlength=n)
    linked = np.flatnonzero(degree > 0)
    local = {int(v): k for k, v in enumerate(linked)}
    return linked, [(local[i], local[j]) for i, j in pairs]


def layout(terrain, space):
    """The map's picture before spreading: t-SNE of its source space, normalised."""
    linked, local_pairs = source(terrain, space)
    features = (terrain.vectors.astype(np.float32) if local_pairs is None
                else graph_features(len(linked), local_pairs))
    return linked, normalise(tsne(features))


# The map as a graph (T7.2): who touches whom on the picture.

def map_graph(xy, k=MAP_NEIGHBOURS):
    """Two subjects (rows of `xy`) touch when either is among the other's k nearest on the map."""
    _, near = cKDTree(xy).query(xy, k=k + 1)
    rows = np.repeat(np.arange(len(xy)), k)
    cols = near[:, 1:].ravel()
    a = coo_matrix((np.ones(len(rows), dtype=np.int8), (rows, cols)), shape=(len(xy),) * 2).tocsr()
    return ((a + a.T) > 0).astype(np.int8).tocsr()


def bridged(xy, adj):
    """(the graph with the map's islands joined, the number of islands): repeatedly the smallest
    island, by one edge from its subject nearest any subject outside it to that subject (ties: the
    lowest index), as scikit-learn joins a disconnected connectivity graph, but on the map."""
    k, comp = connected_components(adj, directed=False)
    islands = int(k)
    adj = adj.tolil()
    while k > 1:
        sizes = np.bincount(comp)
        small = int(np.argmin(sizes))
        inside = np.flatnonzero(comp == small)
        outside = np.flatnonzero(comp != small)
        d, j = cKDTree(xy[outside]).query(xy[inside])
        best = int(np.argmin(d))
        a, b = int(inside[best]), int(outside[j[best]])
        adj[a, b] = adj[b, a] = 1
        k, comp = connected_components(adj.tocsr(), directed=False)
    return adj.tocsr(), islands


def pieces(adj, labels):
    """{label: [its pieces' sizes, largest first]}: each region's members split by the graph."""
    out = {}
    for label in np.unique(labels):
        idx = np.flatnonzero(labels == label)
        _, comp = connected_components(adj[idx][:, idx], directed=False)
        out[int(label)] = sorted(np.bincount(comp).tolist(), reverse=True)
    return out


def borders(adj, labels):
    """{(label a, label b): the touching pairs between them}, a < b, each pair of subjects once."""
    coo = adj.tocoo()
    out = Counter()
    for i, j in zip(coo.row, coo.col):
        if i < j and labels[i] != labels[j]:
            a, b = sorted((int(labels[i]), int(labels[j])))
            out[(a, b)] += 1
    return dict(out)


def placed_layout(terrain, name, space):
    """(linked, xy of every subject): the map's picture spread, and the unlinked set in rows
    below it: the cut's positions."""
    n = len(terrain.ids)
    linked, picture = layout(terrain, space)
    unlinked = np.setdiff1d(np.arange(n), linked)
    xy = np.zeros((n, 2))
    placed, moved = separate(picture, GAPS[name])
    xy[linked] = placed
    if len(unlinked):
        xy[unlinked] = unlinked_rows(placed, len(unlinked), GAPS[name])
    return linked, xy, moved


class Tree:
    """One map's tree of regions, in its source space. On `meaning` and `graph` (T7.2), Ward's,
    joining only groups that touch on the map (`xy`, the map's positions): on the unit meaning
    vectors, or on the unit graph features. On `shape`, Louvain's first pass, merged pair by pair
    down to `lowest` (T7.1's). Cut at any count from the tree's start down, every coarser cut
    made of whole finer regions."""

    def __init__(self, terrain, space, lowest, xy=None, touching=False):
        self.n = len(terrain.ids)
        self.linked, local_pairs = source(terrain, space)
        self.unlinked = np.setdiff1d(np.arange(self.n), self.linked)
        self.touch = None
        if touching:
            if local_pairs is None:
                features = terrain.vectors
                self.similarity = Similarity(vectors=terrain.vectors)
            else:
                f = graph_features(len(self.linked), local_pairs)
                features = f / np.linalg.norm(f, axis=1, keepdims=True)
                self.similarity = Similarity(pairs=terrain.pairs(space["types"]), n=self.n)
            on_map = xy[self.linked]
            self.map_adj = map_graph(on_map)
            self.touch, self.islands = bridged(on_map, self.map_adj)
            with threadpool_limits(1):
                children = ward_tree(features if local_pairs is not None else features[self.linked],
                                     connectivity=self.touch.tocoo())[0]
            self.merges = [(int(a), int(b)) for a, b in children]
            self.start, self.member_of = len(self.linked), None
            self.method = PARAMETERS["touching"]
        elif local_pairs is None:
            self.merges = ward_merges(terrain.vectors)
            self.start, self.member_of = self.n, None
            self.similarity = Similarity(vectors=terrain.vectors)
            self.method = PARAMETERS["ward"]
        else:
            communities = first_pass(len(self.linked), local_pairs)
            self.merges = community_merges(communities, local_pairs, lowest)
            self.start = len(communities)
            self.member_of = np.empty(len(self.linked), dtype=int)
            for k, members in enumerate(communities):
                self.member_of[members] = k
            self.similarity = Similarity(pairs=terrain.pairs(space["types"]), n=self.n)
            self.method = {"louvain": PARAMETERS["louvain"], "merge": PARAMETERS["merge"]}

    def labels(self, count):
        """Each subject's region at `count` regions, numbered 0.. in the order of their smallest
        member; the unlinked subjects, a region of their own, last."""
        if count > self.start:
            raise ValueError(f"the tree starts from {self.start} regions, fewer than {count}")
        if self.touch is not None:
            labels = np.full(self.n, -1)
            labels[self.linked] = replay(self.merges, len(self.linked), count)
        elif self.member_of is None:
            labels = replay(self.merges, self.n, count)
        else:
            labels = np.full(self.n, -1)
            labels[self.linked] = replay(self.merges, self.start, count)[self.member_of]
        first = {}
        for index in self.linked:
            first.setdefault(int(labels[index]), len(first))
        compact = np.full(self.n, len(first))
        compact[self.linked] = [first[int(labels[index])] for index in self.linked]
        return compact

    def check(self, counts):
        """Each level's figures, coarsest first, from one generator (so the sweep's figures for
        a candidate are the cut's)."""
        rng = np.random.default_rng(SEED)
        return [check(self.similarity, self.labels(k), self.linked, rng) for k in counts]


def wholeness(tree_or_none, xy, linked, labels, touching):
    """A level's figures of how whole its regions are on the map (T7.2), and its regions' pieces
    and borders by label (the linked regions only)."""
    on_map = xy[linked]
    adj = map_graph(on_map)
    lab = labels[linked]
    raw = pieces(adj, lab)
    out = {"off_main_piece": round(sum(sum(p[1:]) for p in raw.values()) / len(lab), 5),
           "regions_in_more_than_one_piece": sum(1 for p in raw.values() if len(p) > 1)}
    if touching:
        joined, islands = bridged(on_map, adj)
        whole = pieces(joined, lab)
        out["islands"] = islands
        out["regions_in_more_than_one_piece_with_the_bridges"] = sum(1 for p in whole.values()
                                                                     if len(p) > 1)
    return out, {label: len(p) for label, p in raw.items()}, borders(adj, lab)


def cut_map(terrain, name, space, log=print):
    started = time.time()
    n = len(terrain.ids)
    t = time.time()
    linked, xy, moved = placed_layout(terrain, name, space)
    unlinked = np.setdiff1d(np.arange(n), linked)
    log(f"{name}: {n} subjects, {len(linked)} linked, {len(unlinked)} not")
    log_time(log, "t-SNE and spreading", t)

    t = time.time()
    counts = levels_of(name)
    touching = name in TOUCHING_MAPS
    tree = Tree(terrain, space, min(counts), xy=xy, touching=touching)
    if tree.start < max(counts):
        raise ValueError(f"{name}: the tree starts from {tree.start} regions, fewer than the "
                         f"finest level's {max(counts)}")
    per_level = [tree.labels(k) for k in counts]
    log_time(log, "regions", t)

    t = time.time()
    figures = tree.check(counts)
    whole = []
    for labels, f in zip(per_level, figures):
        figs, region_pieces, region_borders = wholeness(tree, xy, linked, labels, touching)
        f.update(figs)
        whole.append((region_pieces, region_borders))
        if touching and figs["regions_in_more_than_one_piece_with_the_bridges"]:
            raise ValueError(f"{name}: {figs['regions_in_more_than_one_piece_with_the_bridges']} "
                             "regions are not in one piece even with the bridges")
    for count, labels, f in zip(counts, per_level, figures):
        f.update(regions=count, picture_agreement=agreement(xy, labels, linked))
        log(f"  {count} regions: alike {f['alike']:.4f} against random groups "
            f"{f['random_groups']['mean']:.4f} (highest {f['random_groups']['highest']:.4f}); "
            f"{f['regions_more_alike_than_random_groups_of_their_size']} of "
            f"{f['regions_checked']} regions beyond random groups of their size; on the "
            f"picture {f['picture_agreement']:.2f} of the 10 nearest share the region")
    log_time(log, "the check", t)
    kept = [k for k, f in enumerate(figures) if f["earns_its_place"]]
    for k, f in enumerate(figures):
        if not f["earns_its_place"]:
            log(f"  {counts[k]} regions: no more alike than random groups; not published")
    if not kept:
        raise ValueError(f"{name}: no level of regions earns its place")
    return build_map(terrain, name, space, xy, linked, unlinked, per_level, figures, kept,
                     tree.method, tree.start, moved, time.time() - started, whole=whole)


def build_map(terrain, name, space, xy, linked, unlinked, per_level, figures, kept, method,
              start_count, moved, seconds, whole=None):
    """The MapCut: regions numbered coarsest level first, each level's in the order of its
    parent's number and then of its smallest member. A level keeps its number and name (1 broad,
    2 middle, 3 fine) whether or not a coarser one is published; a region's parent is at the next
    coarser published level."""
    levels, regions, number, region_borders = [], {}, {}, []
    unlinked_set = set(unlinked.tolist())
    previous = None  # the index in LEVELS of the last published level
    for rank, k in enumerate(kept):
        labels, level = per_level[k], k + 1
        groups = {}
        for index in range(len(terrain.ids)):
            groups.setdefault(int(labels[index]), []).append(index)

        def parent_of(members):
            if previous is None:
                return None
            parents = {int(per_level[previous][i]) for i in members}
            if len(parents) != 1:
                raise AssertionError(f"{name}: a region at level {level} spans "
                                     f"{len(parents)} parents")
            return number[(previous + 1, parents.pop())]

        order = sorted(groups, key=lambda g: (parent_of(groups[g]) or 0, groups[g][0]))
        for g in order:
            members = groups[g]
            region = len(number) + 1
            number[(level, g)] = region
            is_linked = members[0] not in unlinked_set
            points = xy[members]
            mean = points.mean(0)
            centre = points[int(np.argmin(np.linalg.norm(points - mean, axis=1)))]
            radius = float(np.percentile(np.linalg.norm(points - centre, axis=1), 80))
            regions[region] = {
                "level": level, "parent": parent_of(members),
                "name": (region_name(terrain.primary[terrain.ids[i]] for i in members)
                         if is_linked else UNLINKED_NAME),
                "linked": is_linked, "x": float(centre[0]), "y": float(centre[1]),
                "radius": radius, "members": len(members)}
            # T7.2: the region's pieces on the map, without the bridges; the unlinked region has
            # none (absent, as the file reads it back).
            if whole and is_linked:
                regions[region]["pieces"] = whole[k][0].get(g)
        if whole:
            for (la, lb), touching in sorted(whole[k][1].items()):
                a, b = sorted((number[(level, la)], number[(level, lb)]))
                region_borders.append((level, a, b, touching))
        finer = kept[rank + 1] if rank + 1 < len(kept) else None
        levels.append({"level": level, "name": LEVEL_NAMES[k],
                       "regions": sum(1 for r in regions.values()
                                      if r["level"] == level and r["linked"]),
                       "description": describe(figures[k], space, len(unlinked),
                                               finer and LEVEL_NAMES[finer])})
        previous = k
    finest = kept[-1]
    members = {terrain.ids[i]: number[(finest + 1, int(per_level[finest][i]))]
               for i in range(len(terrain.ids))}
    positions = {sid: (float(xy[i][0]), float(xy[i][1])) for i, sid in enumerate(terrain.ids)}
    for k, f in enumerate(figures):
        f["level"], f["name"] = k + 1, LEVEL_NAMES[k]
        if k in kept:
            f["loose"] = sorted(number[(k + 1, g)] for g in f["loose"])
    recipe = {
        "map": name,
        "input": terrain.input(),
        "source_space": space,
        "layout": {"method": "t-SNE", "tsne": PARAMETERS["tsne"], "seed": SEED, "threads": 1,
                   "features": (PARAMETERS["graph_features"] if space["kind"] == "relations"
                                else "the unit vectors"),
                   "normalise": PARAMETERS["normalise"],
                   "separation": {"gap": GAPS[name],
                                  **{k: PARAMETERS["separation"][k]
                                     for k in ("rounds", "push", "what")},
                                  **moved},
                   "unlinked": {"subjects": int(len(unlinked)),
                                **PARAMETERS["unlinked"]}},
        "regions": {"method": method, "tree_starts_from": start_count,
                    "touching": name in TOUCHING_MAPS,
                    "levels": [figures[k] for k in kept],
                    "not_published": [figures[k] for k in range(len(figures)) if k not in kept],
                    "check": PARAMETERS["check"]},
        "names": PARAMETERS["names"],
        "drawing": PARAMETERS["drawing"],
    }
    return atlas_file.MapCut(name, recipe, levels, regions, positions, members,
                             borders=sorted(region_borders))


def describe(f, space, unlinked, finer):
    """A level's description: its figures, and that it is looser than the next if it is."""
    what = ("cosine of the primary meanings" if space["kind"] == "meaning_vectors"
            else "share of the region a member is linked to")
    text = (f"{f['regions']} regions" + (f", and one of the {unlinked} subjects no relation of "
                                         "this map's types reaches" if unlinked else "")
            + f". Mean {what}, within a region: {f['alike']:.3f}; random groups of the same "
              f"sizes: {f['random_groups']['mean']:.3f}.")
    if finer:
        text += (f" Looser than the {finer} level, by design: a grouping for drawing and zooming "
                 "out, never a relation.")
    else:
        text += " The finest level: for drawing and grouping, never a relation."
    return text


# The atlas.

def pinned_vectors():
    v = sources.load_lock()["sources"][embeddings.SOURCE]
    return {"file": v["file"], "sha256": v["sha256"]}


def identity_of(terrain, vectors=None):
    # The vectors file decides the sources' nearest meanings (T7.2), so it is part of the cut: the
    # one pinned when cutting, or, for `verify`, the one the atlas recorded.
    vectors = vectors or pinned_vectors()
    return {"input": {"terrain": terrain.version, "sha256": terrain.sha256},
            "vectors": {"file": vectors["file"], "sha256": vectors["sha256"]},
            "parameters": PARAMETERS, "maps": definitions(terrain), "libraries": libraries()}


def build_inputs(terrain):
    """(subjects, relations) as terrain/atlas.py's placement reads them from a build: each subject
    with its primary meaning's raw text (the placement normalizes it, as the build does), and each
    relation's type and ends."""
    from types import SimpleNamespace
    subjects = [SimpleNamespace(id=sid, meanings=[SimpleNamespace(type="primary",
                                                                  text=terrain.primary_raw[sid])]
                                if sid in terrain.primary_raw else [])
                for sid in terrain.ids]
    relations = [SimpleNamespace(a=a, b=b, type=t) for a, b, t in terrain.relations]
    return subjects, relations


def source_records(terrain, space, emb):
    """{subject: (digest, [its nearest subjects, nearest first])} on one map (T7.2): what the
    subject's place was made from, by terrain/atlas.py's own rules, so a later build compares like
    with like. The nearest are the build's placement neighbours (`_Sources`): on `meaning`, the
    subjects whose primary meaning is among its primary meaning's nearest in the vectors file; on a
    relation map, the rows of the map's adjacency that overlap its own most."""
    subjects, relations = build_inputs(terrain)
    src = atlas_file._Sources(subjects, relations, emb, set(terrain.ids))
    out = {}
    if space["kind"] == "meaning_vectors":
        for sid in terrain.ids:
            out[sid] = (atlas_file.source_digest(space, terrain.primary.get(sid), ()),
                        [o for o, _ in src.by_meaning(sid, k=PARAMETERS["sources"]["near"])])
    else:
        links = src._links(space["types"])
        for sid in terrain.ids:
            out[sid] = (atlas_file.source_digest(space, None, links.get(sid, ())),
                        [o for o, _ in src.by_relations(sid, space["types"],
                                                        k=PARAMETERS["sources"]["near"])])
    return out


def cut(terrain_path, log=print, maps=None, vectors=None):
    """The Atlas of one terrain file (not written). `vectors`: {file, sha256} of the vectors file
    to read the sources' nearest from (default: the pinned one); it must be in sources/."""
    started = time.time()
    terrain = Terrain(terrain_path)
    vectors = vectors or pinned_vectors()
    vectors_path = sources.DIR / vectors["file"]
    if not vectors_path.exists() or sources.sha256_file(vectors_path) != vectors["sha256"]:
        raise SystemExit(f"{vectors_path} is gone or not the file the cut names")
    digest = hashlib.sha256(atlas_file.canonical(identity_of(terrain, vectors)).encode()).hexdigest()
    version = f"atlas-{digest[:12]}"
    log(f"{version}: cutting from {terrain.path.name} ({terrain.version})")
    emb = embeddings.load(vectors_path)
    cuts = {}
    for name, space in definitions(terrain).items():
        if maps and name not in maps:
            continue
        cuts[name] = cut_map(terrain, name, space, log=log)
        cuts[name].recipe["atlas"] = version
        t = time.time()
        cuts[name].sources.update(source_records(terrain, space, emb))
        log_time(log, f"{name}: sources", t)
    meta = {"version": version, "made_by": "atlas/.venv/bin/python -m atlas cut",
            "input": terrain.input(), "vectors": vectors,
            "parameters": PARAMETERS, "libraries": libraries(),
            "made_on": {"platform": platform.platform(), "machine": platform.machine()},
            "notice": PRIVATE}
    log_time(log, "the cut", started)
    return atlas_file.Atlas(version, meta, cuts)


def write_and_pin(atlas, log=print):
    path = sources.DIR / f"{atlas.version}.sqlite"
    atlas_file.write(path, atlas)
    sha = sources.sha256_file(path)
    lock = sources.load_lock()
    terrain = atlas.meta["input"]
    lock["sources"][KEY] = {
        "kind": "made",
        "made_by": f"atlas/.venv/bin/python -m atlas cut dist/{terrain['file']}",
        "file": path.name,
        "name": "The atlas: fixed maps of every subject (meaning, shape, graph) and their "
                "regions, cut once from a terrain file",
        "version": f"{atlas.version}, cut from terrain {terrain['terrain']}, "
                   f"{terrain['subjects']} subjects, maps {', '.join(sorted(atlas.maps))}",
        "sha256": sha,
        "licence": "Derived from WaniKani's subjects, by way of a terrain file (its meaning "
                   "vectors and relations), so private, like the terrain file. Cut by "
                   "kanji-terrain's atlas/ with NumPy, SciPy, scikit-learn and NetworkX "
                   "(BSD-3-Clause; NumPy's and SciPy's wheels also bundle code under other "
                   "permissive licences), which are not redistributed.",
        "licence_checked": "2026-09-28",
        "redistributable": False,
    }
    sources.save_lock(lock)
    log(f"wrote {path.name} (sha256 {sha[:16]}) and pinned it as {KEY}")
    return path
