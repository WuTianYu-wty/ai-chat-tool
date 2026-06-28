# Public Repo Safety Checklist

Use this checklist before initializing, committing, or pushing a public GitHub repository.

## Files That Must Stay Private

- Real environment files: `.env`, `.env.*`
- Keys and certificates: `*.key`, `*.pem`, `secrets/`, `private/`
- Runtime logs and temporary output: `logs/`, `work/`, `output/`, `outputs/`
- Local agent state: `.codex/`, `.claude/`, `.playwright-cli/`
- Real system prompts and private agent instructions: `AGENTS.md`, `CLAUDE.md`, `system-prompts/`, `prompts/private/`, `*.prompt.local.*`

Only `.env.example` may be committed, and it must contain empty values or placeholders.

## Required Secret Scan

Run this before committing:

```powershell
.\scripts\secret-scan.ps1
```

The scan checks for likely real API keys, non-empty API key assignments, private key blocks, prompt-related markers, and local absolute paths. Blocking secret findings must be fixed before any commit or push. Review markers require manual inspection because normal product UI code may mention system prompts without containing private prompt text.

## Manual Staged Diff Review

After `git add`, inspect the staged diff before committing:

```powershell
git diff --cached -- . ':!package-lock.json'
```

Confirm the staged diff does not include:

- Real API keys, account tokens, cookies, or bearer tokens
- Real system prompts, private Agent instructions, or private policy text
- Chat transcripts, local logs, screenshots containing keys, or temporary output
- Sensitive local machine paths, usernames, or private project paths

## GitHub Upload Rule

Use the currently logged-in GitHub account `WuTianYu-wty`. Create the repository as public only after the secret scan and staged diff review pass. The repository name defaults to the current project directory name unless a different name is explicitly chosen.
