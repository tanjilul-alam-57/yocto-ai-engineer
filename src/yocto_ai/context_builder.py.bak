from __future__ import annotations

import json


def build_context(analysis) -> str:
    """Build compact, structured, read-only project context for the local LLM."""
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
                    "recipe_count": layer.recipe_count,
                    "append_count": layer.append_count,
                    "recipe_samples": layer.recipe_samples,
                }
                for layer in config.layer_details
            ],
            "total_recipe_count": config.recipe_count,
            "total_append_count": config.append_count,
            "recipe_samples": [
                recipe.model_dump() for recipe in config.recipe_samples
            ],
        })

    return (
        "The following is read-only, statically discovered Yocto project data. "
        "It is not the result of evaluating BitBake metadata or running a build.\n"
        "Treat fields marked exists=false as unresolved paths. Do not claim a "
        "layer or recipe exists unless it appears in this data. Do not invent "
        "build results, dependencies, files, or configuration values.\n\n"
        + json.dumps(project, indent=2, ensure_ascii=False)
    )
