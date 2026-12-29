# Visible Chrome Windows acceptance, 2026-12-28

Status: **release held**. No 0.6.16 installer was rebuilt or published in this run.

- Source candidate: `df45239feff05df29b66d31a007438306a7e6633`
- [Windows Actions run 52269498102](https://github.com/bahattab/scribd-downloader/actions/runs/52269498102)
- Actions artifact: offline-0616-qa-reports, artifact 18039078789.
- Verified artifact ZIP SHA-256: `d6fd575ea5f51d1c3253efee3acf0747b7ad8fcdde585f296107cb7d2213515e`.
- Local regression run: 179 tests, 177 passed and 2 Windows-only skipped.
- Actual Windows source UI observed native non-minimized Chrome windows and started ordinary navigation for all three catalogue searches. Each independently returned zero official results with challenge/access-restriction detection. No independent index was enabled; no UI errors were recorded.
- The separate Windows authorized project-owned original HTML fixture passed: actual visible Chrome, HTTP 200, two printed PDF pages, text order verified. This is **not** platform capture evidence.
- Actual platform capture was not attempted after the official search was restricted. No alternative access path, no concealed browser fallback.
- The source acceptance gate held the new build and installed acceptance. REA binary inspection for this candidate was therefore not run. Main and published release remain unchanged.
- The observable browser is a separate ordinary Chrome window with a temporary signed-out profile, not an embedded WebView or the user's personal browser session.

These JSON reports are copied from the verified Actions artifact, not inferred from a simulated network response.
