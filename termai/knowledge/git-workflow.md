# Git workflow

## Daily loop
```bash
git status
git diff
git add -A
git commit -m "type: short summary"
git push
```

## Commit messages (Conventional Commits)
- `feat: add streaming output`
- `fix: handle empty tool arguments`
- `docs: document reverse-engineering mode`
- `refactor: split provider adapters`
- `test: cover path traversal guard`
- `chore: bump dependencies`

## Branches
```bash
git switch -c feat/my-feature
# work, commit...
git push -u origin feat/my-feature
gh pr create --fill
```

## Undo safely
- Unstage: `git restore --staged <file>`
- Discard local change: `git restore <file>`
- Amend last commit (not yet pushed): `git commit --amend`
- Revert a pushed commit: `git revert <sha>` (keeps history)
- Move branch back (local, careful): `git reset --soft HEAD~1`

## Inspect
- `git log --oneline --graph --decorate -20`
- `git show <sha>`, `git blame <file>`
- `git stash` / `git stash pop` for quick context switches.

## GitHub CLI
- `gh repo create <name> --public --source=. --push`
- `gh pr create --fill`, `gh pr checkout <n>`, `gh pr view --web`
- `gh issue create`, `gh run list`, `gh release create`.

## Safety
- Never commit secrets; add `.env` to `.gitignore`.
- Review `git diff` before committing.
- Avoid force-push on shared branches; use `--force-with-lease` if necessary.
