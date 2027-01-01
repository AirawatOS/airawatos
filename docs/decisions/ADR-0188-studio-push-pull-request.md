# ADR-0188 — Studio ⬆ Push: a pull request from a Studio draft

**Status:** Proposed (design only; nothing is built). ⬇ Pull, its counterpart, was approved by the owner on 2027-01-01 and is built and deployed on staging (PQ-652, monorepo PR airawat-stack/airawat#192).
**Date:** 2027-01-01
**Related:**
- ADR-0083: developer git binding (`dev.git_binding`) and the git-publisher engine.
- ADR-0113: who may build in Studio, and per-component ownership.
- ADR-0176: delegated authority, no borrowed identities.
- ADR-0185: Studio works on published components.
- ADR-0187: the Operations app.
- Gate 8 H2 (PQ-584) and PQ-647: the Studio folder gate.
- Reuse platform mechanisms: approvals go through a service workflow, a case and the Task Inbox.

## The problem

Pull closes half of the loop: a merged change reaches a Studio draft with one button, through the same folder gate as Save, with undo and provenance. The other half is still manual. When a developer changes a component in Studio (by hand, or with 🔧 Fix with AI), the only way into the repository today is:
1. copy the files out;
2. make a branch;
3. commit;
4. open a pull request by hand.

In practice, this means:
- edits are made twice, or lost on the next Pull;
- reviewers cannot tell which Debug run and which draft the change came from;
- components that were created in Studio have no folder in the repository at all.

## Decision

**⬆ Push** opens a **pull request** from a Studio draft. It never writes to the default branch, and it never merges. The repository's own review and CI decide; Pull then brings the merged result back.

### 1. What a push is

- **One branch and one commit per push.** The branch is `studio/<organisation>/<component-name>/<short-id>`.
- **The commit holds the draft's files exactly as Pull would have written them.** The exclusions are the same as the certification digest: `__pycache__`, `.git`, `*.pyc`, `*.log`. The commit message is the `# comment` of the `version:` line in meta.yaml.
- **The base is the commit the draft was last pulled from** (the provenance Pull records). So the pull request shows only the Studio edits. If the branch has moved on in that folder since, Studio says so first: "main has 2 newer commits here — ⬇ Pull first, or push anyway (the pull request will show conflicts)".
- **The pull request body says where the change came from:**
  - the component and its version;
  - who pushed it;
  - the base commit;
  - the draft's artifact digest;
  - the last green ▶ Debug receipt, if there is one;
  - whether the draft is certified;
  - a Fix with AI proposal id, when the change came from one.

### 2. Who may push

- **The person.** A Studio builder of the component's **own** organisation with a developer or lead role (`studio.developer`, `studio.project-manager`, or the organisation admin). These are the same checks as Save (ADR-0113 S2, p147).
- **The organisation.** Which organisations may push to which repository is configuration that the platform administrator sets in Settings → Supply chain → Source repository (`push_orgs`). It is never code. By default only organisations marked `environment: development|sandbox` in the network tenant registry may push.
- **Platform engines can be pushed too.** The folder gate refuses Studio *writes* to in-process platform engines, because "they change only through a reviewed release". A pull request **is** that reviewed release, so Push reads the draft (or a Fix with AI proposal) and does not need write access to the folder.
- **Review is required, and it happens in the repository.** Branch protection on the default branch requires at least one approving review (CODEOWNERS) and green CI. Studio cannot merge and never asks for merge rights.
- **Optional platform-side approval.** An organisation can also require its lead's approval before a pull request is opened. That approval is a service workflow step (case → Task Inbox), not a new mechanism.

### 3. Credentials and secrets

- **A GitHub App, not a person's token** (ADR-0176: no borrowed identities).
  - It is installed on the one repository only.
  - Its permissions are *Contents: read & write* and *Pull requests: read & write*. It gets no administration, no workflow, and no secrets permissions.
  - For each push it mints a one-hour installation token. That token is never stored.
- **The App's private key is a platform secret in Vault.** The platform administrator sets it in Settings (the same pattern as the provider keys, PQ-644, and the read token, PQ-652): status for everyone, the value never shown again.
- **The push itself runs as the confined git-publisher engine (ADR-0083).** The launcher materialises the key into that engine's container. App Host only asks for the run with the person's authority, so App Host never holds a write credential.
- **Pull's read-only token stays separate.** A leaked read token cannot write.
- **Who is named where.** The commit's author is the GitHub App; a `Studio-Pushed-By: user://<org>/<user>` trailer names the person. A developer who has linked their own git login (ADR-0083 `me` binding) may be named as co-author. The person is never impersonated.

### 4. Components that exist only in Studio

- **Studio proposes a path from configuration.** Push offers `components/<kind-dir>/<name>`, using the repository's kind → folder convention (for example `engine → system/engines`, `app → apps`, `driver → drivers`). The developer confirms the path.
- **An existing folder is never reused.** Push refuses a path that exists and declares another `component_id`, or that declares the same id somewhere else.
- **No mapping is stored.** After the merge, Pull finds the component by its `component_id` like any other. The repository stays the only source of where a component lives.

### 5. CI, merge, and closing the loop

1. The pull request runs the repository's CI (unit tests, route inventory, conformance). Studio's ⬇ Pull / ⬆ Push sheet shows the pull request's state and checks, read with the read token (`pulls/<n>`, `commits/<sha>/check-runs`).
2. Reviewers may change the branch. Studio shows that the pull request has moved on from the draft.
3. After the merge, ⬇ Pull shows the merge commit as the latest change in that folder. Pulling it makes the draft equal to the default branch, reviewers' edits included, and the provenance now names the merge.
4. Then ✔ Certify → ⬆ Publish → Install, as today. Certification stays with the network; a green CI run does not certify.

### 6. Record and audit

- **A record in the organisation's registry.** Each push writes a `studio.repo_push` record:
  - the component and the repository;
  - the path, branch and base;
  - the head commit and the pull request number;
  - who pushed it, when, and its state.
  - This is a new record type, proposed through the Commons like any other, so the record stays governed.
- **A log line.** App Host logs `[repo] push …` lines in the same form as `[repo] pull …`.
- **Operations.** The Operations app (ADR-0187) can list open Studio pull requests per organisation.

## Alternatives considered

- **Push straight to the default branch.** Rejected: it would bypass review and CI, and Studio would become a second door into the release.
- **Each developer's personal access token.** Rejected: it is a borrowed identity (ADR-0176). Its scope is the person's, not the component's, and it is stored per person.
- **App Host holds a write token.** Rejected: App Host is the most exposed service. The write credential belongs in the confined publisher.
- **Repository CI pulls from the platform.** Rejected: it needs an inbound credential to the platform, and it does not give the developer a pull request to follow.

## Consequences

- One reviewed path in both directions: repository → ⬇ Pull → draft, and draft → ⬆ Push → pull request → review → merge → ⬇ Pull.
- Studio-only components get a home in the repository without an operator.
- Two platform secrets to look after, each with its own status in Settings: the read token and the App's private key.
- The staging App Host has no Vault read path today (no `SECRETS_INTERNAL`), so Pull's read token lives in App Host's key store, a persistent volume with mode 600. Push runs in the git-publisher engine and does not depend on that.

## Stages

1. **Push opens a pull request** for components that already have a repository folder (from Pull's provenance). Pull request state is shown in Studio.
2. **Studio-only components:** the path is proposed, confirmed, and checked.
3. **Optional organisation approval** before a pull request is opened (service workflow), and the pull-request list in Operations.
