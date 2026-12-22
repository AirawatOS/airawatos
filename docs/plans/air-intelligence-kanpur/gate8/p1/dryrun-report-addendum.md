# P1 dry-run report: addendum (22 December 2026)

This addendum adds to `dryrun-report.md`. That report stays as committed in the freeze commit `46c48c4`. Nothing here changes the frozen protocol (sha256 `ffa7612a…bcced`) or its hash.

## A1. Deploys missing from the report's §8 table

| Item | Deployed (UTC) | Services restarted | In the P1 data path? | Effect on the dry run |
|---|---|---|---|---|
| **Window 3** | 21 Dec 16:00–16:05 | network (PQ-574), app-host (PQ-588) 16:00, kernel (PQ-590) 16:03 | yes: network (pin lookups), kernel (ingestion writes) | none. CAMS 16:12 ok (it also re-stored the missed hour 15:00), iDSS 16:26 ok, P1 16:50 exit 0. |
| **Window 4 part 1** | 21 Dec 16:55 (kernel restart 16:55:17) | kernel | kernel (ingestion writes) | none. It came after the final window run (16:50). The later dry-run runs 17:50–23:50 all exited 0, and iDSS and CAMS were ok every hour. |

Window 3 changes:
- **PQ-574:** the interim publish guard; runs pinned.
- **PQ-588:** app-host serves each organisation's installed app version.
- **PQ-590:** the kernel skips token-less install rows.
- **A back-fill of 8 install rows:** app installs, including `org-setup@kmc`. None was a kmc ingestion driver.

Window 4 part 1 changes:
- **PQ-594:** kernel owner-privacy reads.
- **PQ-592:** as-of push-down without sorts.

**Likely cause of the 15:10 CAMS refusal** (§7.4 of the report). The ops log has since traced the intermittent `GET /v1/components` HTTP 500s to kernel KV pool exhaustion: scheduler bursts against a pool of 8 connections. The fix, p597 / PQ-602, was deployed on 22 Dec in window 4 part 2. This is the probable cause, not a proven one.

## A2. Deploys around the start of P1 (C5 announcements by the main session)

**Window 4 part 2, 22 Dec:**

| Time (UTC) | Change |
|---|---|
| 00:20 | app-host cache added (no restart) |
| 00:36:07 | kernel restart: PQ-597 owner privacy, PQ-602 KV pool |
| 00:36:44 | network restart: PQ-599 |
| ≈ 00:38 | app-host restart: PQ-595 bridge, PQ-596 pins, PQ-598 files. 9 install rows back-filled, none for kanpur-idss, cams-regional or firms-fire. |
| ≈ 00:39 | automation restart: PQ-600 |
| 00:39 | uidai role grants revoked (unrelated to kmc) |

**Next:** a kernel restart for PQ-603 (authority writes) between 01:01 and 01:11.

None of these touched the kmc driver installs, `/data/p1*`, the P1 image or the timer. The first official P1 run (00:50:02) came after the window 4 part 2 restarts. It exited 0, and its isolation check passed at 00:52:14. The results of the checks after the PQ-603 restart are in the ops log, PQ-610.

## A3. Keeping the freeze commit reachable

The freeze commit `46c48c4e826c688384c61dea3a79507ce68a370f` was merged by PR #74 (merge commit `cff689d1`) into `docs/air-intelligence-kanpur-discovery`. That is the branch of PR #73.

**airawatos #73 must be merged into main with a merge commit, not a squash or a rebase.** Otherwise the freeze commit drops out of main's history, and every P1 line's `protocol_commit` would point to a commit that is not on main.
