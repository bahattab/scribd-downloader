# Independent Windows candidate (0.6.16 — QA only, not a release)

The installer in the GitHub Actions **build-only** artifact is a candidate for
testing on a real Windows 10/11 desktop, outside GitHub Actions. It bundles
Python, LibreOffice and OCR. The candidate has an independent installer identity, directory, shortcuts and QA queue. Keep the
published v0.6.15 installer available. Do not manually select the stable application’s folder or use the production queue for this diagnostic. Chrome must already be
installed. The candidate uses a separate temporary signed-out Chrome window.

## Run on an interactive Windows computer

1. Extract the QA archive. Check the setup EXE SHA-256 against the supplied
   .sha256 file using Windows PowerShell `Get-FileHash -Algorithm SHA256 <file>`.
   The installer is not a published release. Only run it if you trust this
   repository and the expected digest matches. Keep the QA-specific default folder.
2. Save existing work and close Free Scribd Downloader. Run the included
   `Start-Independent-QA.cmd` next to the QA files; it asks for the installed EXE
   location and starts it using an isolated temporary queue.
3. In **Search sites**, leave visible Google Chrome checked, uncheck public web
   index, and make **one** search per site:
   - Scribd: Research Process
   - SlideShare: Research Process
   - Everand: TED Talks Daily
4. Observe ordinary browser navigation. If the page presents a restriction or
   challenge, record that outcome; don't attempt to automate or circumvent it.
   Each search must finish before starting the next site.
5. Click **Export QA report**. It exports the fixed test queries only, official
   public result metadata shown in the UI, and native Chrome window evidence.
   It does not export private user searches, cookies, profile contents, queue
   paths, credentials, or document content. The result is a local JSON file;
   you choose whether to share it. The filename is
   `Free-Scribd-Downloader-0.6.16-Independent-QA.json`. It is normally in
   the browser Downloads folder, not the transfer save folder. Open the browser's
   downloads (Ctrl+J) and choose Show in folder to find it. If prompted, choose
   a location yourself. Export before closing the application, then attach the
   file to the review conversation. Keep the build identity JSON and checksum.
6. Close the application. Confirm the temporary browser windows also close.
   Manually tell the reviewer whether the test ran on your Windows desktop
   outside the CI environment and whether you observed each window.
7. If an official search succeeds, a separate acceptance test must demonstrate
   capture of a genuinely complete publisher-authorized public document on
   both document sites. Do not download a restricted preview or material
   whose authorization cannot be established. Public free podcast access
   is verified separately from a catalogue hit. If the source route is
   unverified, stop and report it rather than claiming completion.

The QA report deliberately never authorizes publication. Search success is not
proof of capture success, and a user-run report alone is not independent
verification of the device identity. This build-only workflow performs no
official search; actual live acceptance must occur outside it.


### RC2: historical comparison and public search

The historical Windows package is checksum-verified and run with its shipped offline
self-test on a separate Windows runner. This checks the 0.5 engine, PDF write and
bundled browser/driver, not access to Research Process. Its forced embed/style rewrite
is not part of the ordinary visible print flow. The candidate reassembles pages from
the browser-produced PDF in order, subject to page and size limits. The optional
public search index can now use Bing, DuckDuckGo or Google for public result metadata
only. A result is not proof that a file may be downloaded. The live report records
separate catalogue, direct-file and ordinary viewer results, including Research Process.
