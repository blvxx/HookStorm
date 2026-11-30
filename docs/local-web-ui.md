# Local Web UI

HookStorm includes an optional local browser console for engineers who prefer a visual view of scenarios and run history. It is a thin interface over the existing HookStorm core, not a second execution engine or a hosted service.

## Start the console

Create a starter scenario if your project does not already have one:

~~~bash
hookstorm init --no-workflow
~~~

Start the UI from the project directory:

~~~bash
hookstorm ui
~~~

The server prints a URL similar to **http://127.0.0.1:8765/**. Open that address in your browser. The UI reads top-level YAML files from the **scenarios** directory.

To use the repository's examples instead:

~~~bash
hookstorm ui --scenarios-dir examples
~~~

To select a different local port or open the browser automatically:

~~~bash
hookstorm ui --scenarios-dir examples --port 9000 --open-browser
~~~

Stop the server with Ctrl+C.

## What the first version includes

- A list of valid YAML scenarios from one configured directory.
- A local receiver target field and a button to run the selected scenario.
- Recent sanitized run history from the same SQLite database used by the CLI.
- Delivery-level outcomes, HTTP status codes, attempt counts, and business-state verification status.

Use the CLI when you need to create HTML, JSON, or JUnit reports, compare baselines, or use advanced options that are not exposed in this first UI version.

## Security boundary

The console is deliberately local-only:

- The server binds to **127.0.0.1**; there is no host or network-interface option.
- Unexpected Host and Origin headers are rejected. The API does not enable CORS.
- Scenario selection is restricted to regular YAML files directly inside the configured directory; path traversal and symlink scenarios are rejected.
- The UI can run only loopback targets. Remote targets and remote verification URLs remain blocked by HookStorm's existing target-safety checks.
- Runs are serialized so the browser cannot start overlapping UI runs.
- Request bodies are limited to 16 KiB. Standard browser security headers and a restrictive Content Security Policy are sent.
- The UI never accepts or displays secrets. Signing and verification credentials continue to come from environment variables, such as **HOOKSTORM_SECRET**.
- Run results are read back from HookStorm's sanitized local history store.

Do not expose the port through a reverse proxy, tunnel, firewall rule, or port forward. Use a development receiver or an isolated staging receiver that you are authorized to test. Remote-target support, shared workspaces, authentication, and cloud hosting are intentionally outside this first version.
