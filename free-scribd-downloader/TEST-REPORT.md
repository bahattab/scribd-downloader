# Verification strategy — 0.6.1

Source unit/integration tests and isolated loopback self-test must pass. The Windows Actions workflow also builds executables, installs the setup silently, exercises the installed binary, runs Chromium smoke tests, checks a real HTTPS download and records an ordinary Scribd public-domain probe. Artifact reports are published only after the release gate succeeds. The installer is unsigned; a restricted Scribd page is not a successful download.
