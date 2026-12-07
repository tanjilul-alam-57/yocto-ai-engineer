from pathlib import Path
import pytest

from yocto_ai.analyzer import analyze_project


def make_project(root: Path) -> Path:
    conf = root / "build" / "conf"
    conf.mkdir(parents=True)
    (conf / "bblayers.conf").write_text(
        'BBLAYERS ?= " \\\n'
        '  ${TOPDIR}/../poky/meta \\\n'
        '  ${TOPDIR}/../meta-openembedded/meta-oe \\\n'
        '"\n',
        encoding="utf-8",
    )
    (conf / "local.conf").write_text(
        'MACHINE = "qemux86-64"\n'
        'DISTRO ?= "poky"\n'
        'IMAGE_INSTALL:append = " htop nano"\n',
        encoding="utf-8",
    )
    return root


def test_discovers_build_configuration(tmp_path):
    result = analyze_project(str(make_project(tmp_path)))
    assert len(result.build_configs) == 1
    config = result.build_configs[0]
    assert config.machine == "qemux86-64"
    assert config.distro == "poky"
    assert "meta" in config.layers
    assert "meta-oe" in config.layers
    assert config.image_install == ["htop", "nano"]


def test_missing_path_raises():
    with pytest.raises(ValueError):
        analyze_project("/path/that/does/not/exist")


def test_non_yocto_directory(tmp_path):
    result = analyze_project(str(tmp_path))
    assert result.build_configs == []
    assert result.warnings
