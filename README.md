# Git Forge

![Git](https://img.shields.io/badge/Git-F05032?logo=git&labelColor=gray&logoColor=white)
![GitHub](https://img.shields.io/badge/GitHub-181717?logo=github&labelColor=gray&logoColor=white)
![Gitea](https://img.shields.io/badge/Gitea-609926?logo=gitea&labelColor=gray&logoColor=white)

A unified CLI wrapper for git forges such as GitHub and Gitea.

## 📦 Requirements

This program is a wapper of `gh` and `gt` (gitea-cli) that are CLI tools for Git forges.

- git
- gh (If you use GitHub)
- [gt](https://gitea.com/gitea/cli) (If you use Gitea; run `gt auth login` once)

## ⚙️ Setup

```sh
uv tool install git+https://github.com/shunya-sasaki/gitforge
```

## 🐚 Shell integration

The examples below use `gf`, a thin shell wrapper around `gitforge`.
It is required for `gf worktree switch`, which changes the current
directory of your shell (a child process cannot do this on its own);
every other command is passed straight through to `gitforge`.

Install it by evaluating the output of `gitforge shell-init` from your
shell startup file:

```sh
# zsh (~/.zshrc)
eval "$(gitforge shell-init zsh)"

# bash (~/.bashrc)
eval "$(gitforge shell-init bash)"
```

```fish
# fish (~/.config/fish/config.fish)
gitforge shell-init fish | source
```

```powershell
# PowerShell ($PROFILE)
gitforge shell-init pwsh | Out-String | Invoke-Expression
```

Each snippet also mirrors `gitforge`'s tab-completion onto `gf`. For
zsh and bash, run `gitforge --install-completion` once first to
register the completion.

## 🚀 Usage

`gitforge` auto-detects whether the current repository is hosted on
GitHub or Gitea (from its `origin` remote) and forwards each command to
the matching CLI (`gh` or `gt`). The same commands work on both forges.

Run without arguments to see all available commands:

```sh
gf --help
```

### Local git

```sh
gf status                               # short status, HEAD hash, last commit
gf status --no-copy                     # print the status without copying it
gf commit --title "Title"               # commit staged changes
gf commit --title "Title" --body "Body" # commit with a title and body
gf diff                                 # diff of uncommitted changes vs HEAD
gf diff main                            # diff between main and HEAD
gf diff --untracked                     # ...including untracked files
gf diff --no-copy                       # print the diff without copying it
gf browse                               # open the repository in the browser
```

`gf status` reports the output of `git status --short`, `git rev-parse
HEAD` and `git log -1 --oneline`, each under the command that produced
it.

By default `gf status` and `gf diff` copy their output to the system
clipboard; pass `--no-copy` (`-n`) to disable it.

`gf diff` only covers files git already tracks. Pass `--untracked`
(`-u`) to include untracked files as well; ignored files stay out. The
option applies to the `HEAD` diff only, not to `gf diff <branch>` or
`gf diff --previous`.

### Pull requests

```sh
gf pr list                              # list pull requests
gf pr create --title "Title" --body "Body"   # create a pull request
gf pr create --title "Title" --body "Body" --base dev --label bug --label docs
gf pr view 12                           # view PR #12
gf pr merge 12                          # merge PR #12
gf pr template                          # print the PR template
```

### Issues

```sh
gf issue list                           # list issues
gf issue create --title "Title" --body "Body"   # create an issue
gf issue create --title "Title" --body "Body" -l bug,enhancement
gf issue view 7                         # view issue #7
gf issue comment 7 --body "Comment"     # comment on issue #7
gf issue comment 7 --body-file note.md  # comment from a file ("-" for stdin)
gf issue template --label bug           # print an issue template
```

### Labels & worktrees

```sh
gf label list                           # list repo + org labels (Gitea)
gf label list --no-org                  # list repository labels only
gf label create bug -c d73a4a -d "Something is broken"  # create a label
gf label create --file labels.yaml      # create labels from a YAML file
gf label create --file labels.yaml -f   # ...updating labels that exist
gf label create --file labels.yaml --sync  # make labels match the file
gf label delete bug                     # delete a label (prompts)
gf label delete bug --yes               # delete without prompting
gf worktree --help                      # manage git worktrees
```

The file for `gf label create --file` is a YAML list of labels. `name` is
required; `color` (six hex digits, `#` optional) and `description` are
optional:

```yaml
- name: "type/feat"
  color: "0e8a16"
  description: "A new feature"
- name: "type/fix"
  color: "d73a4a"
  description: "A bug fix"
```

Every label in the file is attempted even if one fails; the command exits
with a non-zero code if any label could not be created.

`--sync` makes the repository's labels match the file exactly. Labels
in the file are created or updated in place (so issues and pull requests
keep them), and every other label is deleted. The labels to delete are
listed and confirmed first; pass `--yes` (`-y`) to skip the prompt.
Nothing is deleted if any label in the file fails to be created or
updated.

## 📚 Reference

The upstream CLI tools that `gitforge` wraps:

- [cli/cli](https://github.com/cli/cli) — `gh`, the official GitHub CLI
- [gitea/cli](https://gitea.com/gitea/cli) — `gt`, the official Gitea CLI (successor of `tea`)

## 📄 License

MIT License

See [LICENSE](./LICENSE) for the detail
