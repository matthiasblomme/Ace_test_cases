# AdminMcpErrorVisibility

Question: does the admin MCP server on ACE 13.0.10.0 show why a deployed flow failed?

| Flow | URL | Behaviour |
|---|---|---|
| `Uncaught` | `/errvis/uncaught` | Compute throws, nothing catches it: HTTP 500 |
| `Caught` | `/errvis/caught` | same throw, the catch path answers `{"error":"failed"}` and loses the text |
| `MissingDsn` | `/errvis/dsn` | Compute selects from an ODBC DSN that does not exist: HTTP 500 |

`Caught` answers HTTP 200: the Compute node sets the reply status in `OutputLocalEnvironment` with
the default compute mode, so the 500 is never passed on. That makes it a silent failure, which suits
the test.

## Run

1. Start a stand-alone server with `MCP.Admin` enabled and the admin tools enabled.
2. `ibmint package --input-path <repo> --project AdminMcpErrorVisibility --output-bar-file errvis.bar`,
   then deploy it.
3. Call the three URLs, then `get_operational_health` with `applicationName` and
   `messageFlowName` (`com.example.errvis.<Flow>`).
4. Switch on the exception log (`POST /apiv2/start-exception-log`) and call `caught` again.

## Result (13.0.10.0, Windows, stand-alone server, 2026-12-28; `Uncaught` and `Caught` repeated 2026-12-31)

| Flow | Exception log off (default) | Exception log on |
|---|---|---|
| `Uncaught` | `errors`: BIP3120E, BIP2230E, BIP2488E | same, plus the exception log copies |
| `Caught` | `healthy`, only severity I entries; `unknown` with `severityCode: W,E,S` | `errors`: BIP2230E, BIP2488E, node `Failing step` |
| `MissingDsn` | `errors`: BIP2322E with SQL state IM002, BIP2393E and BIP2348E with the DSN name | not repeated |

- The text of the `THROW` is in BIP2951I, severity I. A severity filter of `W,E,S` hides it;
  `list_activity` on the flow shows it.
- In an unfiltered health call each uncaught error counted twice: once under the flow and once
  under `(server level)`.
- After a server restart the earlier errors were gone (`dataSource: in_memory`).
