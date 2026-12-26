"""nx-flint: a NetworkX backend whose algorithms run as native code compiled by Flint."""

FUNCTIONS = ["betweenness_centrality", "closeness_centrality", "triangles", "clustering",
             "average_clustering", "transitivity", "core_number", "connected_components",
             "number_connected_components", "single_source_shortest_path_length", "all_pairs_shortest_path_length",
             "square_clustering"]


def get_info():
    return {
        "backend_name": "flint",
        "project": "nx-flint",
        "package": "nx_flint",
        "short_summary": "Native-speed NetworkX algorithms, compiled from Python by Flint.",
        "functions": {name: {} for name in FUNCTIONS},
        "default_config": {},
    }
