"""Tests for the label subcommand."""

import json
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

    def __init__(
        self,
        backend: str | None,
        fail: set[str] | None = None,
        existing: list[str] | None = None,
        owner: str | None = "acme",
    ):
        super().__init__(backend)
        self._owner = owner
        self.calls: list[list[str]] = []
        self.list_calls: list[list[str]] = []
        self._fail_names = fail or set()
        self._existing = existing or []

    def _run(self, cmds: list[str]) -> int:
        self.calls.append(cmds)
        return 1 if any(n in cmds for n in self._fail_names) else 0

    def _capture(self, cmds: list[str]) -> tuple[int, str]:
        self.list_calls.append(cmds)
        if cmds[1:3] == ["repo", "view"]:
            if self._owner is None:
                return 1, ""
            return 0, json.dumps({"full_name": f"{self._owner}/repo"})
        limit = int(cmds[cmds.index("--limit") + 1])
        page = int(cmds[cmds.index("--page") + 1]) if "--page" in cmds else 1
        names = self._existing[(page - 1) * limit : page * limit]
        return 0, json.dumps([{"name": n} for n in names])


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
        ["create", "bug", "--sync"],
        ["create", "--file", "labels.yaml", "--yes"],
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
    ("backend", "args", "expected"),
    [
        (
            "Gitea",
            ["delete", "7"],
            ["gt", "label", "delete", "7", "--by-name"],
        ),
        (
            "Gitea",
            ["delete", "bug", "-y"],
            ["gt", "label", "delete", "bug", "--by-name", "--yes"],
        ),
        ("GitHub", ["delete", "bug"], ["gh", "label", "delete", "bug"]),
    ],
)
def test_delete(backend: str, args: list[str], expected: list[str]) -> None:
    label = _RecordingLabel(backend)
    result = runner.invoke(label.app, args)
    assert result.exit_code == 0, result.output
    assert label.calls == [expected]


def test_unknown_backend() -> None:
    label = _RecordingLabel(None)
    result = runner.invoke(label.app, ["list"])
    assert result.exit_code == 1
    assert label.calls == []


def test_sync_updates_and_deletes_extra_labels(labels_file: Path) -> None:
    label = _RecordingLabel(
        "GitHub", existing=["bug", "Type/Feat", "plain", "wontfix"]
    )
    result = runner.invoke(
        label.app,
        ["create", "--file", str(labels_file), "--sync"],
        input="y\n",
    )
    assert result.exit_code == 0, result.output
    assert label.list_calls == [
        ["gh", "label", "list", "--json", "name", "--limit", "10000"]
    ]
    creates = [c for c in label.calls if c[2] == "create"]
    assert [c[3] for c in creates] == ["type/feat", "status/wontfix", "plain"]
    assert all("--force" in c for c in creates)
    # Labels in the file are never deleted, even with different case.
    assert [c for c in label.calls if c[2] == "delete"] == [
        ["gh", "label", "delete", "bug", "--yes"],
        ["gh", "label", "delete", "wontfix", "--yes"],
    ]
    # Creation happens before deletion.
    assert label.calls[-1][2] == "delete"


def test_sync_aborts_without_confirmation(labels_file: Path) -> None:
    label = _RecordingLabel("GitHub", existing=["bug"])
    result = runner.invoke(
        label.app,
        ["create", "--file", str(labels_file), "--sync"],
        input="n\n",
    )
    assert result.exit_code == 1
    assert label.calls == []


def test_sync_yes_skips_prompt(labels_file: Path) -> None:
    label = _RecordingLabel("Gitea", existing=["bug"])
    result = runner.invoke(
        label.app, ["create", "--file", str(labels_file), "--sync", "--yes"]
    )
    assert result.exit_code == 0, result.output
    assert label.calls[-1] == [
        "gt",
        "label",
        "delete",
        "bug",
        "--by-name",
        "--yes",
    ]


def test_sync_skips_deletion_when_create_fails(labels_file: Path) -> None:
    label = _RecordingLabel("GitHub", fail={"plain"}, existing=["bug"])
    result = runner.invoke(
        label.app, ["create", "--file", str(labels_file), "--sync", "-y"]
    )
    assert result.exit_code == 1
    assert all(c[2] == "create" for c in label.calls)
    assert "Skipped deleting" in result.output


def test_sync_nothing_to_delete_does_not_prompt(labels_file: Path) -> None:
    label = _RecordingLabel("GitHub", existing=["plain"])
    result = runner.invoke(
        label.app, ["create", "--file", str(labels_file), "--sync"]
    )
    assert result.exit_code == 0, result.output
    assert all(c[2] == "create" for c in label.calls)


def test_existing_labels_gitea_paginates() -> None:
    names = [f"l{i}" for i in range(1500)]
    label = _RecordingLabel("Gitea", existing=names)
    assert label._existing_labels("gt") == names
    assert [c[-1] for c in label.list_calls] == ["1", "2"]


def test_list_gitea_includes_org_labels_by_default() -> None:
    label = _RecordingLabel("Gitea")
    result = runner.invoke(label.app, ["list"])
    assert result.exit_code == 0
    assert label.calls == [
        ["gt", "label", "list"],
        ["gt", "label", "list", "--org", "acme"],
    ]


def test_list_gitea_no_org() -> None:
    label = _RecordingLabel("Gitea")
    result = runner.invoke(label.app, ["list", "--no-org"])
    assert result.exit_code == 0
    assert label.calls == [["gt", "label", "list"]]
    assert label.list_calls == []


def test_list_gitea_unknown_owner_lists_repo_only() -> None:
    label = _RecordingLabel("Gitea", owner=None)
    result = runner.invoke(label.app, ["list"])
    assert result.exit_code == 0
    assert label.calls == [["gt", "label", "list"]]


def test_list_gitea_org_failure_keeps_repo_exit_code() -> None:
    label = _RecordingLabel("Gitea", fail={"--org"})
    result = runner.invoke(label.app, ["list"])
    assert result.exit_code == 0
    assert "may be a user" in result.output


def test_list_github_ignores_org() -> None:
    label = _RecordingLabel("GitHub")
    result = runner.invoke(label.app, ["list"])
    assert result.exit_code == 0
    assert label.calls == [["gh", "label", "list"]]
