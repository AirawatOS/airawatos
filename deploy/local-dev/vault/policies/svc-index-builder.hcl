# Declared-index builder (kernel #9) — least-privilege Vault policy.
# The builder runs `python -m tools.db_migrate --declared-indexes --watch 900` as the `migrator` database role, the
# only role that may run DDL (4b). Its ONLY door: read the migrator's database password. Nothing else — no service
# identity, no transit, no other secret.
path "secret/data/localdev/migrator/*"     { capabilities = ["read"] }
path "secret/metadata/localdev/migrator/*" { capabilities = ["read", "list"] }
