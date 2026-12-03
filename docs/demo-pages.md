# Demo site and GIF recording

## GitHub Pages

1. In the repository, open **Settings → Pages** and set **Build and deployment → Source** to **GitHub Actions**.
2. Merge the `demo-pages` workflow to the default branch.
3. Open **Actions → Publish HookStorm demo to GitHub Pages → Run workflow**.
4. After the deploy job succeeds, open the Pages URL shown in the job summary. The landing page links to `report.html`.

The workflow installs the code from the selected commit, starts HookStorm's built-in temporary loopback receiver through `hookstorm demo`, and publishes the resulting self-contained HTML report. It does not contact an external webhook endpoint. The report is regenerated on every manual run.

## Record a terminal GIF with VHS

Install [VHS](https://github.com/charmbracelet/vhs), then from the repository root run:

```bash
vhs demo/recording.tape
```

This creates `demo.gif` in the current directory. The tape uses only the local CLI demo and prints its generated report path. For a longer product walkthrough, use `docs/demo-walkthrough.md` and record only synthetic data; hide personal paths and environment values before publishing.

To regenerate the HTML report locally:

```bash
python -m pip install -e .
hookstorm demo --format html --output demo-report.html
```
