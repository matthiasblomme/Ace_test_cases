# node-dual-vault - node vault plus external directory vault on one integration node

Question: can one ACE integration node use its own node vault AND an external directory vault
at the same time? The `mqsicreatebroker` help shows `--vault-key` and `--ext-vault-dir`
together in one syntax line; an earlier note read `--ext-vault-dir` as "instead of" the
node's own vault.

## Run

```
run_test.cmd [ACE version] [base dir]
```

Defaults: ACE 13.0.9.0, base dir `%TEMP%\ace-dualvault`. No admin rights needed. The keys and
credentials in the script are dummies. The script deletes the node and the base dir at the end.

## Result - 2026-12-22, ACE 13.0.9.0, Windows 11, not elevated

| Step | Outcome |
|---|---|
| `mqsivault --ext-vault-dir ... --create` | BIP8071I |
| `mqsicredentials --ext-vault-dir ... --create` EXTCRED | BIP15119I |
| `mqsicreatebroker DUALVAULT --vault-key ... --ext-vault-dir ...` | BIP8071I |
| `mqsistart` with `--vault-key` only | rc 2000, BIP10000W: node contains an external directory vault, a valid external directory vault key must be supplied |
| `mqsistart` with `--vault-key` and `--ext-vault-key` | BIP8096I, node started |
| `mqsicreateexecutiongroup -e SRV1` | BIP1117I |
| `mqsicredentials --integration-node` NODECRED without `--vault-key` | rc 7105, BIP15158E |
| same with `--vault-key` (node running) | BIP15119I |
| `mqsicredentials --report --integration-server SRV1` | NODECRED from provider `nodevault`, EXTCRED from provider `extdirvault` |
| `mqsistop` + `mqsideletebroker` | BIP8071I, node and Windows service gone |

Conclusion: yes. One node holds both vaults, `mqsistart` needs both keys, and its servers see
credentials from both providers. Adding a credential to the node vault of a running node
works when `--vault-key` is passed.
