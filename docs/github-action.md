# HookStorm GitHub Action

The repository-root `action.yml` provides a reusable composite action. It installs a
specified published release from PyPI, runs one scenario, and writes an HTML, JSON,
or JUnit report. The runner must already have Python 3.11+ and pip available.

```yaml
name: Webhook contract
on:
  workflow_dispatch:
jobs:
  webhook-test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
      - uses: actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0
        with:
          python-version: "3.12"
      - name: Run HookStorm
        uses: blvxx/HookStorm@273e5db9b3e4957c75c26db021f03aefede5e777
        with:
          version: "<published-version>"
          scenario: scenarios/payment.yaml
          target-url: ${{ vars.HOOKSTORM_TARGET_URL }}
          secret: ${{ secrets.HOOKSTORM_SECRET }}
          allow-remote: "true"
          report-format: junit
          report-path: test-results/hookstorm.xml
      - name: Upload report
        if: always()
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9
        with:
          name: hookstorm-report
          path: test-results/hookstorm.xml
```

The example pins the action to the reviewed commit that introduced the composite action.
For production, keep this immutable SHA pin and update it deliberately when adopting a
new reviewed action revision. Pin the HookStorm `version` input
to a published version for reproducible builds. The PyPI distribution must exist
before this action can install it; creating the GitHub Action does not publish the
package.

## Inputs

| Input | Required | Default | Description |
|---|---:|---|---|
| `version` | yes | — | Exact published HookStorm version installed from PyPI |
| `scenario` | no | `scenarios/webhook.yaml` | YAML scenario path in the checked-out application |
| `target-url` | yes | — | Authorized webhook endpoint |
| `secret` | no | — | Signing secret, supplied as a GitHub Actions secret |
| `allow-remote` | no | `false` | Allow remote HTTPS; disabled by default |
| `allow-insecure-http` | no | `false` | Allow remote plaintext HTTP; also enables remote mode |
| `report-format` | no | `html` | `html`, `json`, or `junit` |
| `report-path` | no | `hookstorm-report.html` | Report output path |

The action does not check out your repository, configure Python, upload artifacts,
or create a staging endpoint. Add checkout and Python setup before it, and upload
the report with your preferred artifact action afterwards.

Remote execution is opt-in. Use a dedicated staging endpoint you own or are
authorized to test; do not use production payment or customer-facing endpoints.
Only enable `allow-insecure-http` for isolated test systems that cannot use HTTPS.
The signing secret is passed through the environment and is not placed in command
arguments or printed by the action. Keep the job on trusted branches and protect
staging credentials with a GitHub Environment and reviewers.

The action uses `--no-history` so it does not create a local SQLite history database
in the consuming project. It returns the report path as the `report-path` output.