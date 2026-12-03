# pytest integration

Install HookStorm with its optional pytest dependency:

```bash
pip install "hookstorm[pytest]"
```

The installed pytest entry point loads the `hookstorm` fixture automatically:

```python
def test_webhook_retries(hookstorm):
    result = hookstorm.run("tests/scenarios/payment.yaml")
    assert result["summary"]["success"], result
```

`hookstorm.run()` accepts either a YAML file path or a scenario mapping and returns
the same result dictionary as `run_scenario()`. The fixture uses `HOOKSTORM_TARGET`
(or `HOOKSTORM_TARGET_URL`) as the target and `HOOKSTORM_SECRET` for signing.

Remote targets are denied by default. Set `HOOKSTORM_ALLOW_REMOTE=1` or pass
`allow_remote=True` only when the endpoint is yours or you are explicitly authorized
to test it. Remote plaintext HTTP additionally requires
`HOOKSTORM_ALLOW_INSECURE_HTTP=1` or `allow_insecure_http=True`.

```bash
HOOKSTORM_TARGET=https://staging.example.test/webhooks/payment \
HOOKSTORM_SECRET="$WEBHOOK_TEST_SECRET" \
HOOKSTORM_ALLOW_REMOTE=1 \
pytest -m integration
```

The fixture does not install pytest as a mandatory HookStorm dependency; use the
`pytest` extra in development and test environments.