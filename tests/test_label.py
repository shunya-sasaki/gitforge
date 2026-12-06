"""Tests for the label subcommand."""

from pathlib import Path

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from gitforge.label import Label
from gitforge.models import LabelSpec

runner = CliRunner()

LABELS_YAML = """\
# comment
- name: "type/feat"
  color: "0e8a16"
  description: "A new feature"
- name: "status/wontfix"
  color: "#FFFFFF"
- name: "plain"
"""


class _RecordingLabel(Label):
    """Label wrapper that records commands instead of running them."""

    def __init__(self, backend: str | None, fail: set[str] | None = None):
        super().__init__(backend)
        self.calls: list[list[str]] = []
        self._fail_names = fail or set()

    def _run(self, cmds: list[str]) -> int:
        self.calls.append(cmds)
        return 1 if any(n in cmds for n in self._fail_names) else 0


@pytest.fixture
def labels_file(tmp_path: Path) -> Path:
    path = tmp_path / "labels.yaml"
    path.write_text(LABELS_YAML, encoding="utf-8")
    return path


def test_load_file(labels_file: Path) -> None:
    specs = LabelSpec.load_file(labels_file)
    assert [s.name for s in specs] == ["type/feat", "status/wontfix", "plain"]
    assert specs[0].description == "A new feature"
    assert specs[1].color == "ffffff"
    assert specs[2].color is None


@pytest.mark.parametrize("color", ["red", "12345", "gggggg"])
def test_invalid_color(color: str) -> None:
    with pytest.raises(ValidationError):
        LabelSpec(name="x", color=color)


def test_unknown_key_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("- name: x\n  colour: ffffff\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        LabelSpec.load_file(path)


@pytest.mark.parametrize(
    ("backend", "cli"), [("GitHub", "gh"), ("Gitea", "gt")]
)
def test_create_single(backend: str, cli: str) -> None:
    label = _RecordingLabel(backend)
    result = runner.invoke(
        label.app, ["create", "bug", "-c", "D73A4A", "-d", "Broken"]
    )
    assert result.exit_code == 0, result.output
    assert label.calls == [
        [
            cli,
            "label",
            "create",
            "bug",
            "--color",
            "d73a4a",
            "--description",
            "Broken",
        ]
    ]


def test_create_from_file(labels_file: Path) -> None:
    label = _RecordingLabel("GitHub")
    result = runner.invoke(
        label.app, ["create", "--file", str(labels_file), "--force"]
    )
    assert result.exit_code == 0, result.output
    assert label.calls == [
        [
            "gh",
            "label",
            "create",
            "type/feat",
            "--color",
            "0e8a16",
            "--description",
            "A new feature",
            "--force",
        ],
        [
            "gh",
            "label",
            "create",
            "status/wontfix",
            "--color",
            "ffffff",
            "--force",
        ],
        ["gh", "label", "create", "plain", "--force"],
    ]


def test_create_from_file_continues_on_failure(labels_file: Path) -> None:
    label = _RecordingLabel("Gitea", fail={"type/feat"})
    result = runner.invoke(label.app, ["create", "--file", str(labels_file)])
    assert result.exit_code == 1
    assert len(label.calls) == 3
    assert "type/feat" in result.output


@pytest.mark.parametrize(
    "args",
    [
        ["create"],
        ["create", "bug", "--file", "labels.yaml"],
        ["create", "--file", "labels.yaml", "--color", "ffffff"],
        ["create", "bug", "--color", "nope"],
    ],
)
def test_create_invalid_args(
    args: list[str], labels_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(labels_file.parent)
    label = _RecordingLabel("GitHub")
    result = runner.invoke(label.app, args)
    assert result.exit_code != 0
    assert label.calls == []


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["delete", "bug"], ["gt", "label", "delete", "bug"]),
        (["delete", "bug", "-y"], ["gt", "label", "delete", "bug", "--yes"]),
    ],
)
def test_delete(args: list[str], expected: list[str]) -> None:
    label = _RecordingLabel("Gitea")
    result = runner.invoke(label.app, args)
    assert result.exit_code == 0, result.output
    assert label.calls == [expected]


def test_unknown_backend() -> None:
    label = _RecordingLabel(None)
    result = runner.invoke(label.app, ["list"])
    assert result.exit_code == 1
    assert label.calls == []
