
def build_context(analysis):
    configs = []

    for config in analysis.build_configs:
        configs.append({
            "machine": config.machine,
            "distro": config.distro,
            "layers": config.layers,
            "image_packages": config.image_install,
            "build_directory": config.build_dir
        })

    return f"""
Yocto Project Information

Project: {analysis.project_name}
Project type: {analysis.detected_kind}

Git information:
{analysis.git.model_dump()}

Build configurations:
{configs}

Warnings:
{analysis.warnings}

Important:
This is static project discovery information.
Do not assume that you have inspected recipe contents
or executed BitBake.
"""
