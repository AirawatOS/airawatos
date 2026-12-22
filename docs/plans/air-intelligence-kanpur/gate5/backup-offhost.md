# Off-host backup: setup steps (owner or AWS admin) and status

**Staging is in `ap-south-1` (Mumbai). Proposed second region: `ap-south-2` (Hyderabad).**

## Status (2026-12-20)

| Item | State |
|---|---|
| Nightly timer `airawat-backup.timer` | **Installed and enabled.** It runs at 21:00 UTC (02:30 IST) under `nice`/`idle` IO. |
| Failure monitoring | `OnFailure=airawat-backup-alert.service` writes `/data/backups/ALERT` and a syslog line (`airawat-backup: BACKUP FAILED`). **Tested:** a deliberate failure produced the alert. |
| First run through the service (2026-12-20 11:51 UTC) | **Local backup complete in 19 min.** DB dump 1.78 GB (sha256 `aacff979…`) in 941 s; filestore snapshot of 102,402 files in 213 s; config archive in 7 s. It then **exited 3 (no off-host copy) and the alert fired, as designed.** |
| Database and filestore consistency | The database is dumped **first**, then the filestore is snapshotted. The filestore is content-addressed and append-only, so every file a dumped record references already exists in the later snapshot. `restore_test.sh` checks this on a sample of references. |
| Off-host copy | **Not configured.** Every nightly run therefore ends with exit 3 and raises the alert until it is. |
| Restore from off-host | Not possible yet |
| Original volume copies (`_data.pre-move`, ~83 GB) | **Kept.** They are deleted only after an off-host restore succeeds and the migration has been stable. |
| Two missing map files | 2 OSM extract assets (8 records, bmc/kmc/nashik, created 22–27 Aug) were already missing before the move. This is a separate issue (osm drivers), not related to the migration. Fix: re-upload the OSM extracts through those drivers' Settings, or retract the 8 asset records. Owner's choice. |

## What only you (or an AWS admin) can do

I don't create accounts, keys or buckets. These are the commands to run from your own AWS session.

**1. Bucket in the second region**, with versioning and object lock in compliance mode for 35 days:
```
aws s3api create-bucket --bucket airawat-staging-backup-<suffix> --region ap-south-2 \
  --create-bucket-configuration LocationConstraint=ap-south-2 --object-lock-enabled-for-bucket
aws s3api put-object-lock-configuration --bucket airawat-staging-backup-<suffix> \
  --object-lock-configuration '{"ObjectLockEnabled":"Enabled","Rule":{"DefaultRetention":{"Mode":"COMPLIANCE","Days":35}}}'
aws s3api put-bucket-encryption --bucket airawat-staging-backup-<suffix> \
  --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"aws:kms"}}]}'
aws s3api put-public-access-block --bucket airawat-staging-backup-<suffix> \
  --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
```
- Versioning is enabled automatically with object lock.
- Retention by lifecycle rule: expire noncurrent versions after 190 days. Daily objects live 35 days. The weekly and monthly copies are kept under separate prefixes, `weekly/` (90 days) and `monthly/` (190 days).

**2. Write-only access from the staging instance.** Attach an instance role (or a key installed by the admin) with **only**:
```
s3:PutObject, s3:ListBucket   on arn:aws:s3:::airawat-staging-backup-<suffix> and /*
```
No `GetObject` and no `DeleteObject`, so the staging host can't read back or destroy backups. Restores run from a separate, owner-held credential.

**3. Encryption key.** Create it on **your own machine**. The private key never goes to staging:
```
brew install age
age-keygen -o ~/airawat-backup-key.txt      # keep offline (password manager / hardware)
grep 'public key' ~/airawat-backup-key.txt  # → age1…  send me ONLY this line
```

**4. Then I will:**
- install the AWS CLI and `age` on staging;
- set `OFFHOST_TARGET=s3://airawat-staging-backup-<suffix>/airos` and `BACKUP_AGE_RECIPIENT=age1…` in `/etc/airawat-backup.env`;
- run a backup;
- ask you to run the restore test **from the off-host copy**, decrypting on an isolated machine with your key. The script and steps will be in `restore_test.sh`.

## Objectives

| | Value |
|---|---|
| RPO | 24 h now. About 5 min with WAL archiving to the same bucket (next step after off-host works). |
| RTO | Database restore measured at **23 min** (2 CPUs, isolated). Full rebuild estimated at 2–4 h, including a 14 GB filestore download. |
| Retention | Local: 7 daily dumps, 7 filestore snapshots, 14 config archives. Off-host: 35 days daily, 90 days weekly, 190 days monthly. |
| Restore test | Monthly, and after each schema change. From the off-host copy once available. |
