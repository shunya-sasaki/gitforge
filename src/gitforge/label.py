"""Label commands wrapper class."""

import builtins
import json
import subprocess
from pathlib import Path
from typing import Annotated
from typing import NoReturn

import typer
import yaml
from pydantic import ValidationError
from rich.console import Console

from gitforge.models import LabelSpec


class Label:
    """Label command wrapper."""

    def __init__(self, backend):
        """Initlizer of Label."""
        self.backend = backend
        self.console = Console(stderr=True)
        self.app = typer.Typer(help="Manage labels", no_args_is_help=True)
        self.app.command()(self.list)
        self.app.command()(self.create)
        self.app.command()(self.delete)

    def _run(self, cmds: list[str]) -> int:
        """Run a forge command, streaming its output to the terminal.

        Returns:
            int: The exit code of the command.

        """
        return subprocess.run(cmds).returncode

    def _cli(self) -> str:
        """Return the forge CLI executable for the current backend."""
        match self.backend:
            case "GitHub":
                return "gh"
            case "Gitea":
                return "gt"
            case _:
                self.console.print(
                    "Could not detect the forge of this repository.",
                    style="red",
                )
                raise typer.Exit(code=1)

    def list(
        self,
        org: Annotated[
            bool,
            typer.Option(
                "--org/--no-org",
                help=(
                    "Also list the labels of the organization that owns"
                    " the repository (Gitea only)."
                ),
            ),
        ] = True,
    ) -> None:
        """List labels in a repository and its organization."""
        cli = self._cli()
        if cli != "gt" or not org:
            code = self._run([cli, "label", "list"])
            raise typer.Exit(code=code)
        self.console.print("Repository labels", style="bold")
        code = self._run([cli, "label", "list"])
        owner = self._repo_owner(cli)
        if owner is None:
            self.console.print(
                "Could not detect the owner of this repository; "
                + "skipping organization labels.",
                style="yellow",
            )
            raise typer.Exit(code=code)
        self.console.print(f"\nOrganization labels ({owner})", style="bold")
        if self._run([cli, "label", "list", "--org", owner]) != 0:
            self.console.print(
                f"Could not list the labels of {owner}; "
                + "it may be a user rather than an organization.",
                style="yellow",
            )
        raise typer.Exit(code=code)

    def _repo_owner(self, cli: str) -> str | None:
        """Return the owner of the current repository, if it is known."""
        code, output = self._capture(
            [cli, "repo", "view", "--json", "full_name"]
        )
        if code != 0:
            return None
        try:
            full_name = json.loads(output)["full_name"]
        except (json.JSONDecodeError, TypeError, KeyError):
            return None
        owner, sep, _ = str(full_name).partition("/")
        return owner if sep and owner else None

    def create(
        self,
        name: Annotated[
            str | None,
            typer.Argument(help="Name of the label", show_default=False),
        ] = None,
        color: Annotated[
            str | None,
            typer.Option(
                "--color",
                "-c",
                help="Color as six hexadecimal digits, such as d73a4a",
            ),
        ] = None,
        description: Annotated[
            str | None,
            typer.Option(
                "--description", "-d", help="Description of the label"
            ),
        ] = None,
        file: Annotated[
            Path | None,
            typer.Option(
                "--file",
                "-F",
                help=(
                    "Create labels from a YAML file holding a list of"
                    " name/color/description entries"
                ),
                exists=True,
                dir_okay=False,
                readable=True,
            ),
        ] = None,
        force: Annotated[
            bool,
            typer.Option(
                "--force",
                "-f",
                help="Update the label if one with the same name exists",
            ),
        ] = False,
        sync: Annotated[
            bool,
            typer.Option(
                "--sync",
                help=(
                    "With --file, make the repository's labels match the"
                    " file: create or update the labels in the file and"
                    " delete every other label"
                ),
            ),
        ] = False,
        yes: Annotated[
            bool,
            typer.Option(
                "--yes",
                "-y",
                help="With --sync, delete labels without prompting",
            ),
        ] = False,
    ):
        """Create a label, or labels from a YAML file."""
        specs = self._resolve_specs(name, color, description, file, sync, yes)
        cli = self._cli()
        to_delete: builtins.list[str] = []
        if sync:
            # Labels in the file are updated in place rather than deleted
            # and recreated, so issues and pull requests keep them.
            force = True
            to_delete = self._labels_not_in(specs, cli)
            if to_delete:
                self._confirm_deletion(to_delete, yes)

        failed = self._create_all(cli, specs, force)
        if file is not None:
            self._report(
                f"Processed {len(specs)} labels:"
                f" {len(specs) - len(failed)} succeeded,"
                f" {len(failed)} failed.",
                failed,
            )
        if to_delete:
            if failed:
                self.console.print(
                    "Skipped deleting labels because some labels could not"
                    " be created or updated.",
                    style="bold red",
                )
            else:
                failed = self._delete_all(cli, to_delete)
        if failed:
            raise typer.Exit(code=1)

    def delete(
        self,
        name: Annotated[str, typer.Argument(help="Name of the label")],
        yes: Annotated[
            bool,
            typer.Option(
                "--yes", "-y", help="Confirm deletion without prompting"
            ),
        ] = False,
    ):
        """Delete a label."""
        code = self._run(self._delete_cmds(self._cli(), name, yes))
        if code != 0:
            raise typer.Exit(code=code)

    def _resolve_specs(
        self,
        name: str | None,
        color: str | None,
        description: str | None,
        file: Path | None,
        sync: bool,
        yes: bool,
    ) -> builtins.list[LabelSpec]:
        """Validate the create options and return the labels to create."""
        if (name is None) == (file is None):
            self._fail("Specify exactly one of NAME or --file")
        if sync and file is None:
            self._fail("--sync can only be used with --file")
        if yes and not sync:
            self._fail("--yes can only be used with --sync")
        if file is not None:
            if color is not None or description is not None:
                self._fail(
                    "--color and --description cannot be used with --file"
                )
            return self._load_specs(file)
        assert name is not None
        try:
            return [LabelSpec(name=name, color=color, description=description)]
        except ValidationError as e:
            self._fail(self._format_errors(e))

    def _labels_not_in(
        self, specs: builtins.list[LabelSpec], cli: str
    ) -> builtins.list[str]:
        """Return existing labels whose names are not in ``specs``.

        Names are compared without regard to case, as forges do.
        """
        wanted = {spec.name.casefold() for spec in specs}
        return [
            label_name
            for label_name in self._existing_labels(cli)
            if label_name.casefold() not in wanted
        ]

    def _create_all(
        self, cli: str, specs: builtins.list[LabelSpec], force: bool
    ) -> builtins.list[str]:
        """Create each label and return the names that failed."""
        return [
            spec.name
            for spec in specs
            if self._run(self._create_cmds(cli, spec, force)) != 0
        ]

    def _delete_all(
        self, cli: str, names: builtins.list[str]
    ) -> builtins.list[str]:
        """Delete each label without prompting and return the failures."""
        failed = [
            label_name
            for label_name in names
            if self._run(self._delete_cmds(cli, label_name, yes=True)) != 0
        ]
        self._report(
            f"Deleted {len(names) - len(failed)} of {len(names)} labels"
            " not in the file.",
            failed,
            prefix="failed to delete",
        )
        return failed

    def _report(
        self,
        summary: str,
        failed: builtins.list[str],
        prefix: str = "failed",
    ) -> None:
        """Print a summary line followed by each failed label."""
        self.console.print(
            summary, style="bold red" if failed else "bold blue"
        )
        for label_name in failed:
            self.console.print(f"  {prefix}: {label_name}", style="red")

    @staticmethod
    def _delete_cmds(cli: str, name: str, yes: bool) -> builtins.list[str]:
        """Build the forge command that deletes a single label by name."""
        cmds = [cli, "label", "delete", name]
        if cli == "gt":
            # gt treats a numeric argument as a label ID first.
            cmds.append("--by-name")
        if yes:
            cmds.append("--yes")
        return cmds

    def _capture(self, cmds: builtins.list[str]) -> tuple[int, str]:
        """Run a forge command and capture its standard output.

        Returns:
            tuple[int, str]: The exit code and the decoded output.

        """
        proc = subprocess.run(cmds, capture_output=True)
        return proc.returncode, proc.stdout.decode("utf-8", errors="replace")

    def _existing_labels(self, cli: str) -> builtins.list[str]:
        """Return the names of all labels in the repository."""
        base = [cli, "label", "list", "--json", "name"]
        if cli == "gh":
            # gh paginates internally up to --limit.
            return self._label_names([*base, "--limit", "10000"])
        # gt returns at most 1000 labels per page.
        page_size = 1000
        names: builtins.list[str] = []
        page = 1
        while True:
            items = self._label_names(
                [*base, "--limit", f"{page_size}", "--page", f"{page}"]
            )
            names.extend(items)
            if len(items) < page_size:
                return names
            page += 1

    def _label_names(self, cmds: builtins.list[str]) -> builtins.list[str]:
        """Run a label list command and return the label names."""
        code, output = self._capture(cmds)
        if code != 0:
            self._fail("Failed to list the existing labels.")
        try:
            items = json.loads(output or "[]")
            return [item["name"] for item in items]
        except (json.JSONDecodeError, TypeError, KeyError):
            self._fail("Could not parse the list of existing labels.")

    def _confirm_deletion(self, names: builtins.list[str], yes: bool) -> None:
        """Show the labels that will be deleted and ask to continue."""
        self.console.print(
            f"--sync will delete {len(names)} labels not in the file:",
            style="bold yellow",
        )
        for label_name in names:
            self.console.print(f"  {label_name}")
        if yes:
            return
        if not typer.confirm("Continue?", default=False, err=True):
            raise typer.Exit(code=1)

    @staticmethod
    def _create_cmds(
        cli: str, spec: LabelSpec, force: bool
    ) -> builtins.list[str]:
        """Build the forge command that creates a single label."""
        cmds = [cli, "label", "create", spec.name]
        if spec.color is not None:
            cmds.extend(["--color", spec.color])
        if spec.description is not None:
            cmds.extend(["--description", spec.description])
        if force:
            cmds.append("--force")
        return cmds

    def _load_specs(self, file: Path) -> builtins.list[LabelSpec]:
        """Load label definitions from a file, exiting on invalid input."""
        try:
            specs = LabelSpec.load_file(file)
        except yaml.YAMLError as e:
            self._fail(f"Invalid YAML in {file}: {e}")
        except ValidationError as e:
            self._fail(f"Invalid label file {file}:\n{self._format_errors(e)}")
        if not specs:
            self._fail(f"No labels defined in {file}")
        return specs

    @staticmethod
    def _format_errors(error: ValidationError) -> str:
        """Format validation errors as one line per problem."""
        lines = []
        for err in error.errors():
            loc = ".".join(str(part) for part in err["loc"])
            prefix = f"{loc}: " if loc else ""
            lines.append(f"  {prefix}{err['msg']}")
        return "\n".join(lines)

    def _fail(self, message: str) -> NoReturn:
        """Print an error message and exit with a non-zero code."""
        self.console.print(message, style="red")
        raise typer.Exit(code=1)
