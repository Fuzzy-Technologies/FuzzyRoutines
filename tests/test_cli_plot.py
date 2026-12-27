# Project: FuzzyRoutines by Fuzzy Technologies
# Maintainer: Fuzzy Technologies contributors
# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Calculator plot evidence for formats, target selection and publication."""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

import pytest

from fuzzyroutines._cli import Main
from fuzzyroutines.project_configuration import DumpProject, LoadProjectJson

_PROJECT = Path(__file__).resolve().parents[1] / "docs" / "adr" / "evidence" / "0025" / "plot-project.json"


@pytest.mark.parametrize(
    ("configFormat", "suffix", "formatName", "selectors", "background"),
    [
        ("json", "PNG", "png", ("--scale", "temperature"), ()),
        ("yaml", "jpg", "jpeg", ("--plot", "temperature"), ("--background", "#101820")),
        ("json", "svg", "svg", (), ()),
    ],
)
def test_ExportRealImagesFromProjectFiles(tmpPath, monkeypatch, capsys, configFormat, suffix, formatName, selectors, background):
    """Render each documented format, keeping the supplied path and project styles."""

    pytest.importorskip("jsonschema")
    pytest.importorskip("matplotlib")
    imageModule = pytest.importorskip("PIL.Image")
    monkeypatch.chdir(tmpPath)
    project = Path(f"проект α.{configFormat}")
    source = _PROJECT.read_bytes()

    if configFormat == "yaml":
        pytest.importorskip("yaml")
        source = DumpProject(LoadProjectJson(source), formatName="yaml")

    project.write_bytes(source)
    Path("output folder").mkdir()
    supplied = f"./output folder/график β.{suffix}"
    arguments = ("plot", "--project", str(project), *selectors, "--output", supplied, *background)

    assert Main(arguments) == 0
    stdout, stderr = capsys.readouterr()
    assert stderr == ""
    expected = {"command": "plot", "result": {"format": formatName, "output": supplied}, "resultVersion": 1}
    assert stdout == json.dumps(expected, sort_keys=True, separators=(",", ":")) + "\n"

    if formatName == "svg":
        root = ElementTree.parse(supplied).getroot()
        labels = [element.text for element in root.findall(".//{http://www.w3.org/2000/svg}text")]
        assert "Temperature / Температура" in labels
        assert "Temperature (°C)" in labels
        assert labels.index("Cool") < labels.index("Warm")
        styles = {
            element.get("id"): element[0].get("style", "")
            for element in root.iter() if element.get("id", "").endswith("-path-0")
        }
        assert "stroke: #a99aff" in styles["series-0-path-0"]
        assert "stroke: #ff8c9d" in styles["series-1-path-0"]

    else:
        with imageModule.open(supplied) as image:
            assert image.format == formatName.upper()
            assert image.size == (1728, 848)

            if formatName == "jpeg":
                assert image.mode == "RGB"
                assert image.getpixel((0, 0)) == pytest.approx((16, 24, 32), abs=3)

    expectedBytes = Path(supplied).read_bytes()
    assert Main(arguments) == 5
    stdout, stderr = capsys.readouterr()
    assert stdout == ""
    assert json.loads(stderr)["error"]["category"] == "io"
    assert Path(supplied).read_bytes() == expectedBytes

    assert Main((*arguments, "--overwrite")) == 0
    assert capsys.readouterr().err == ""
    assert Path(supplied).read_bytes() == expectedBytes
    assert tuple(Path("output folder").iterdir()) == (Path(supplied),)


@pytest.mark.skipif(not Path("/dev/full").exists(), reason="requires an always-failing output device")
@pytest.mark.parametrize("command", ["plot", "membership"])
def test_StdoutFailureReturnsIoDiagnosticAndKeepsPublishedPlot(tmpPath, command):
    """Report buffered stdout failures through the v1 diagnostic before shutdown."""

    pytest.importorskip("jsonschema")
    output = tmpPath / "result.svg"

    if command == "plot":
        pytest.importorskip("matplotlib")
        options = ("--output", str(output))

    else:
        options = ("--scale", "temperature", "--term", "cool", "--x", "20")

    with Path("/dev/full").open("wb") as stream:
        completed = subprocess.run(
            [sys.executable, "-m", "fuzzyroutines", command, "--project", str(_PROJECT), *options],
            cwd=Path(__file__).resolve().parents[1], stdout=stream, stderr=subprocess.PIPE,
            encoding="utf-8", timeout=30, check=False,
        )

    assert completed.returncode == 5, completed.stderr
    diagnostic = json.loads(completed.stderr)
    assert diagnostic["resultVersion"] == 1
    assert diagnostic["error"]["category"] == "io"
    assert diagnostic["error"]["message"]

    if command == "plot":
        assert ElementTree.parse(output).getroot().tag == "{http://www.w3.org/2000/svg}svg"


@pytest.mark.parametrize(
    ("suffix", "options"),
    [
        ("png", ("--plot", "temperature", "--scale", "temperature")),
        ("pdf", ()),
        ("jpg", ()),
        ("jpeg", ("--background", "#12ab34\n")),
        ("png", ("--background", "#12AB34")),
        ("svg", ("--background", "#12AB34")),
    ],
)
def test_RejectInvalidPlotOptionsBeforeFileAccess(tmpPath, capsys, suffix, options):
    """Classify invalid publication options as usage even with a missing project."""

    output = tmpPath / f"bad.{suffix}"
    arguments = ("plot", "--project", str(tmpPath / "missing.json"), "--output", str(output), *options)

    assert Main(arguments) == 2
    stdout, stderr = capsys.readouterr()
    assert stdout == ""
    assert json.loads(stderr)["error"]["category"] == "usage"
    assert not output.exists()


@pytest.mark.parametrize(
    ("selectors", "standalone", "removeDefault", "expected"),
    [
        (("--plot", "temperature"), False, True, None),
        (("--model", "weather", "--plot", "temperature"), False, False, None),
        (("--scale", "temperature"), False, False, None),
        (("--scale", "temperature"), True, False, None),
        (("--plot", "temperature"), True, False, "Standalone"),
        (("--model", "weather", "--scale", "temperature"), True, False, "Standalone"),
        (("--model", "Weather", "--scale", "temperature"), False, False, "Unknown model"),
        (("--model", "other", "--plot", "temperature"), False, False, "belongs to model"),
        (("--model", "other"), False, False, "applicable plot preset"),
        (("--plot", "Temperature"), False, False, "Unknown plot"),
        (("--scale", "Temperature"), False, False, "Unknown scale"),
        (("--scale", "temperature"), False, True, "explicit project model"),
    ],
)
def test_BindPlotSelectorsByCaseSensitiveProjectIds(tmpPath, capsys, selectors, standalone, removeDefault, expected):
    """Bind only the effective model and resolve defaults without evaluating inference."""

    pytest.importorskip("jsonschema")
    project = json.loads(_PROJECT.read_bytes())
    project["models"]["other"] = project["models"]["weather"]

    if standalone:
        project = project["models"]["weather"]

    elif removeDefault:
        del project["defaults"]

    source = tmpPath / "selection.json"
    source.write_text(json.dumps(project), encoding="utf-8")
    arguments = ("plot", "--project", str(source), "--output", str(tmpPath / "selection.svg"), *selectors)

    with patch("fuzzyroutines._cli_plot.ExportMembershipPlot") as render:
        assert Main(arguments) == (0 if expected is None else 2)

    stdout, stderr = capsys.readouterr()

    if expected is not None:
        assert stdout == ""
        assert expected in json.loads(stderr)["error"]["message"]
        render.assert_not_called()

    else:
        assert stderr == ""
        render.assert_called_once()
        settings = render.call_args.kwargs
        assert tuple(term.name for term in render.call_args.args[0].terms) == ("Cool", "Warm")

        if "--plot" in selectors:
            assert settings["termColors"] == {"Warm": "#FF8C9D"}
            assert settings["coordinateLabel"] == "Temperature (°C)"

        else:
            assert settings["termColors"] == {}
            assert settings["coordinateLabel"] == ("Coordinate" if standalone else "Coordinate (°C)")


def test_ReportMissingPlotBackendWithoutPublishing(tmpPath, monkeypatch, capsys):
    """Use a capability diagnostic without importing a GUI or touching the target."""

    pytest.importorskip("jsonschema")
    monkeypatch.setitem(sys.modules, "matplotlib", None)
    output = tmpPath / "missing backend.png"

    assert Main(("plot", "--project", str(_PROJECT), "--output", str(output))) == 6
    stdout, stderr = capsys.readouterr()
    assert stdout == ""
    error = json.loads(stderr)["error"]
    assert error["category"] == "capability"
    assert "fuzzyroutines[plot]" in error["message"]
    assert not output.exists()


def test_RejectMissingOutputDirectoryWithoutRendering(tmpPath, capsys):
    """Require the parent directory and surface the requested path on failure."""

    pytest.importorskip("jsonschema")
    # A backslash is escaped in the diagnostic on both POSIX and Windows.
    output = tmpPath / r"missing directory\nested" / "plot.svg"

    with patch("fuzzyroutines.plotting.RenderPlot") as render:
        assert Main(("plot", "--project", str(_PROJECT), "--output", str(output))) == 5

    stdout, stderr = capsys.readouterr()
    assert stdout == ""
    error = json.loads(stderr)["error"]
    assert error["category"] == "io"
    assert repr(str(output)) in error["message"], "The OS diagnostic must quote the full requested path."
    render.assert_not_called()
    assert not output.parent.exists()


def test_ReportRendererFailureAndKeepExistingBytes(tmpPath, capsys):
    """Report an evaluation error and preserve old bytes despite overwrite permission."""

    pytest.importorskip("jsonschema")
    output = tmpPath / "unmodified.svg"
    output.write_bytes(b"old bytes")

    with patch("fuzzyroutines.plotting.RenderPlot", side_effect=RuntimeError("renderer failure")):
        assert Main(("plot", "--project", str(_PROJECT), "--output", str(output), "--overwrite")) == 4

    stdout, stderr = capsys.readouterr()
    assert stdout == ""
    assert json.loads(stderr)["error"]["category"] == "evaluation"
    assert output.read_bytes() == b"old bytes"


def test_RejectTaggedYamlWithoutCallingModelConstructors(tmpPath, capsys):
    """Reject YAML model tags before any construction or rendering takes place."""

    pytest.importorskip("jsonschema")
    yaml = pytest.importorskip("yaml")
    source = tmpPath / "tagged model.yaml"
    source.write_text("!plot-model-code\n" + _PROJECT.read_text(encoding="utf-8"), encoding="utf-8")
    output = tmpPath / "unused.svg"

    with (
        patch.dict(yaml.SafeLoader.yaml_constructors, {"!plot-model-code": lambda *_: pytest.fail("Unexpected tag execution")}),
        patch("fuzzyroutines._cli_plot.ExportMembershipPlot") as render,
    ):
        assert Main(("plot", "--project", str(source), "--output", str(output))) == 3

    stdout, stderr = capsys.readouterr()
    assert stdout == ""
    assert json.loads(stderr)["error"]["category"] == "configuration"
    render.assert_not_called()
    assert not output.exists()


def test_ColdFontCacheKeepsTheDiagnosticStreamClean(tmpPath, capsys, caplog):
    """Keep font-cache progress out of calculator JSON without hiding other messages."""

    import logging

    pytest.importorskip("jsonschema")
    logger = logging.getLogger("matplotlib.font_manager")
    filters = tuple(logger.filters)
    progress = "Matplotlib is building the font cache; this may take a moment."

    def _Render(*args, **kwargs):
        """Simulate the delayed notification seen on a cold macOS installation."""

        logger.warning(progress)
        logger.warning("unrelated diagnostic")

    with patch("fuzzyroutines._cli_plot.ExportMembershipPlot", side_effect=_Render):
        assert Main(("plot", "--project", str(_PROJECT), "--output", str(tmpPath / "result.svg"))) == 0

    assert tuple(logger.filters) == filters
    assert "unrelated diagnostic" in caplog.messages
    assert progress not in caplog.messages
    assert capsys.readouterr().err == ""
