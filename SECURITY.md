# Security

Report vulnerabilities privately through GitHub:

https://github.com/foxtrotdev/viewowl-mcp/security/advisories/new

Do not open a public issue for a security problem.

## In scope

- the MCP server (`viewowl_mcp.py`) and its stdio transport,
- ADB command construction and device selection,
- reading and validating capture ZIPs,
- the helper scripts in this repository.

## Out of scope

- the ViewOwl Android app — report those at
  https://github.com/foxtrotdev/viewowl/security/advisories/new,
- content of the screens you inspect,
- third-party apps.

Include the Python version, the MCP client, the device, and reproduction steps.
Never attach capture archives with personal data, tokens, or keys.
