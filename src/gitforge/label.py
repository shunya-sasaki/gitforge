"""Label commands wrapper class."""

import builtins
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

    def list(self):
        """List labels in a repository."""
        self._run([self._cli(), "label", "list"])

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
    ):
        """Create a label, or labels from a YAML file."""
        if (name is None) == (file is None):
            self._fail("Specify exactly one of NAME or --file")
        if file is not None:
            if color is not None or description is not None:
                self._fail(
                    "--color and --description cannot be used with --file"
                )
            specs = self._load_specs(file)
        else:
            assert name is not None
            try:
                specs = [
                    LabelSpec(name=name, color=color, description=description)
                ]
            except ValidationError as e:
                self._fail(self._format_errors(e))

        cli = self._cli()
        failed: builtins.list[str] = []
        for spec in specs:
            if self._run(self._create_cmds(cli, spec, force)) != 0:
                failed.append(spec.name)

        if file is not None:
            created = len(specs) - len(failed)
            self.console.print(
                f"Processed {len(specs)} labels: {created} succeeded,"
                f" {len(failed)} failed.",
                style="bold red" if failed else "bold blue",
            )
            for label_name in failed:
                self.console.print(f"  failed: {label_name}", style="red")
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
        cmds = [self._cli(), "label", "delete", name]
        if yes:
            cmds.append("--yes")
        code = self._run(cmds)
        if code != 0:
            raise typer.Exit(code=code)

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
