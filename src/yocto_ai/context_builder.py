from __future__ import annotations

import json


def build_context(analysis) -> str:
    """Build compact read-only context; recipe indexing is explicitly separate."""
    project = {
        "project_name": analysis.project_name,
        "project_path": analysis.project_path,
        "detected_kind": analysis.detected_kind,
        "git": analysis.git.model_dump(),
        "build_configurations": [],
        "warnings": analysis.warnings,
    }

    for config in analysis.build_configs:
        project["build_configurations"].append({
            "build_directory": config.build_dir,
            "bblayers_conf": config.bblayers_conf,
            "local_conf": config.local_conf,
            "machine": config.machine,
            "distro": config.distro,
            "image_install": config.image_install,
            "configured_layer_count": len(config.layer_details),
            "recipe_index_status": "not_scanned",
            "layers": [
                {
                    "name": layer.name,
                    "configured_path": layer.configured_path,
                    "resolved_path": layer.resolved_path,
                    "exists": layer.exists,
                    "collection": layer.collection,
                    "priority": layer.priority,
                    "layer_dependencies": layer.layer_dependencies,
                    "series_compat": layer.series_compat,
                    "recipe_index_status": "not_scanned",
                }
                for layer in config.layer_details
            ],
        })

    return (
        "The following is read-only, statically discovered Yocto project data. "
        "It is not the result of evaluating BitBake metadata or running a build.\n"
        "Recipe indexing has NOT been performed. A missing recipe count or sample "
        "does not mean that a layer contains zero recipes. Do not claim a recipe "
        "exists unless it has been found by an explicit recipe search or appears "
        "in separately supplied recipe data. Do not invent build results, "
        "dependencies, files, or configuration values.\n\n"
        + json.dumps(project, indent=2, ensure_ascii=False)
    )
