"""Issue commands wrapper class."""

import builtins
import subprocess
import sys
from importlib import resources
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markdown import Markdown

from gitforge.utils import Clipboard
from gitforge.utils import TextSanitizer


class Issue:
    """Issue commands wrapper."""

    def __init__(self, backend):
        """Initlizer of PullRequest."""
        self.backend = backend
        self.app = typer.Typer(help="Manage issues", no_args_is_help=True)
        self.app.command()(self.list)
        self.app.command()(self.create)
        self.app.command()(self.view)
        self.app.command()(self.comment)
        self.app.command()(self.template)

    def _run(self, cmds: list[str]):
        """Run a forge command, streaming its output to the terminal."""
        subprocess.run(cmds)

    def list(self):
        """List issue in a repository."""
        match self.backend:
            case "GitHub":
                cmds = ["gh", "issue", "list"]
            case "Gitea":
                cmds = ["gt", "issue", "list"]
        self._run(cmds)

    def create(
        self,
        title: Annotated[
            str, typer.Option("--title", "-t", help="Title for the issue")
        ],
        body: Annotated[
            str, typer.Option("--body", "-b", help="Body for the issue")
        ],
        label: Annotated[
            builtins.list[str] | None,
            typer.Option(
                "--label",
                "-l",
                help="Add labels by name (repeatable or comma-separated)",
            ),
        ] = None,
    ):
        """Create a new issue."""
        title = TextSanitizer.strip_ansi(title)
        body = TextSanitizer.unescape_whitespace(body)
        body = TextSanitizer.strip_ansi(body)
        match self.backend:
            case "GitHub":
                cmds = [
                    "gh",
                    "issue",
                    "create",
                    "--title",
                    title,
                    "--body",
                    body,
                ]
                if label:
                    cmds.extend(["--label", ",".join(label)])

            case "Gitea":
                cmds = [
                    "gt",
                    "issue",
                    "create",
                    "--title",
                    title,
                    "--body",
                    body,
                ]
                for name in TextSanitizer.split_labels(label):
                    cmds.extend(["--label", name])
        self._run(cmds)

    def view(
        self,
        number: Annotated[int, typer.Argument(help="Issue number")],
        comments: Annotated[
            bool, typer.Option(help="View issue comments")
        ] = True,
    ):
        """View an issue."""
        match self.backend:
            case "GitHub":
                cmds = ["gh", "issue", "view", f"{number}"]
                proc = subprocess.run(cmds, capture_output=True)
                text = TextSanitizer.decode_safe(proc.stdout)
                if comments:
                    cmds = ["gh", "issue", "view", f"{number}", "--comments"]
                proc = subprocess.run(cmds, capture_output=True)
                text += "\n" + TextSanitizer.decode_safe(proc.stdout)
            case "Gitea":
                cmds = ["gt", "issue", "view", f"{number}"]
                if comments:
                    cmds.append("--comments")
                proc = subprocess.run(cmds, capture_output=True)
                text = TextSanitizer.decode_safe(proc.stdout)
        console = Console()
        markdown = Markdown(markup=text)
        try:
            console.print(markdown)
        except UnicodeError:
            print(TextSanitizer.encode_safe(text))
        Clipboard.copy(text)
        console.print("\nCopied contents to the clipboard.", style="bold blue")

    def comment(
        self,
        number: Annotated[int, typer.Argument(help="Issue number")],
        body: Annotated[
            str | None,
            typer.Option("--body", "-b", help="Body for the comment"),
        ] = None,
        body_file: Annotated[
            Path | None,
            typer.Option(
                "--body-file",
                "-F",
                help=(
                    "Read body text from file"
                    ' (use "-" to read from standard input)'
                ),
            ),
        ] = None,
    ):
        """Add a comment to an issue."""
        if (body is None) == (body_file is None):
            typer.echo(
                "Specify exactly one of --body or --body-file", err=True
            )
            raise typer.Exit(code=1)
        if body_file is not None:
            if str(body_file) == "-":
                body = sys.stdin.read()
            else:
                body = body_file.read_text(encoding="utf-8")
        else:
            body = TextSanitizer.unescape_whitespace(body)
        body = TextSanitizer.strip_ansi(body)
        match self.backend:
            case "GitHub":
                cmds = ["gh", "issue", "comment", f"{number}", "--body", body]
            case "Gitea":
                cmds = [
                    "gt",
                    "issue",
                    "comment",
                    f"{number}",
                    "--body",
                    body,
                ]
        self._run(cmds)

    def template(
        self,
        label: Annotated[
            str | None,
            typer.Option(help="Issue template to view by label name"),
        ] = None,
    ):
        """View a template for an issue."""
        match label:
            case "bug":
                template_file = "bug_report.md"
            case "enhancement":
                template_file = "feature_request.md"
            case _:
                template_file = "default.md"
        match self.backend:
            case "GitHub":
                pj_forge_dirpath = Path(".github")
            case "Gitea":
                pj_forge_dirpath = Path(".gitea")
            case _:
                pj_forge_dirpath = None
        content = None
        if pj_forge_dirpath is not None:
            pj_template_filepath = (
                pj_forge_dirpath / "ISSUE_TEMPLATE" / template_file
            )
            if pj_template_filepath.exists():
                content = pj_template_filepath.read_text()
        if content is None:
            template_resource = resources.files("gitforge").joinpath(
                "assets", "ISSUE_TEMPLATE", template_file
            )
            content = template_resource.read_text()
        print(content)
