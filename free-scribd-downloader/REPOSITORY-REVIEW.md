# Repository review — 0.7.0

The nine repositories were read as source code. This table supersedes the 0.6.14 one below where they differ.

| Repository | Mechanism found | Decision |
|---|---|---|
| [themrsami](https://github.com/themrsami/scribd-downloader) | Selenium, embed viewer, `docManager`, one sheet per `.outer_page` | **Used.** This is the 0.5 engine; ported to the DevTools protocol. |
| [luigi8bits](https://github.com/luigi8bits/scribd-dl) | Puppeteer, embed viewer, SlideShare images from `srcset` | **Approach used** for SlideShare. |
| [young-piu](https://github.com/young-piu/scribd-pdf-downloader) | Embed viewer, `.outer_page` | Same method; adds nothing further. |
| [evmer](https://github.com/evmer/scribd-downloader) | Playwright page capture | Not used: image-only pages lose the text. |
| [Phoenix124](https://github.com/Phoenix124/scribd-downloader), [vaginessa](https://github.com/vaginessa/Scribd-Downloader) | `jsonp` page assets | Not used: depends on page internals and rebuilds the layout. |
| [tobiasBora](https://github.com/tobiasBora/Scribd-downloader) | README says that it no longer works | Not used. |
| [bisnuray](https://github.com/bisnuray/ScribdDownloader) | Account cookies, premium access | Rejected. |
| [mrtztg](https://github.com/mrtztg/scribd_dl) | Premium account | Rejected. |

# Repository review — 0.6.14

Public README and repository metadata were reviewed as design references only. No third-party source code was copied. Their claims are not evidence that a particular website currently offers any download. The app continues to respect source access and explicit authorization.

| Repository | Relevant ideas and decision |
|---|---|
| [Phoenix124](https://github.com/Phoenix124/scribd-downloader) | Separate document and image-PDF modes; independent implementation for authorized external direct images. |
| [themrsami](https://github.com/themrsami/scribd-downloader) | Format selection, batch and browser UX; supported already, no code reused. |
| [vaginessa](https://github.com/vaginessa/Scribd-Downloader) | Output page ordering and image format concepts only; reject extraction from blurred or restricted pages. |
| [evmer](https://github.com/evmer/scribd-downloader) | Image page sizing; do not adopt sign-in or session-dependent extraction. |
| [mrtztg](https://github.com/mrtztg/scribd_dl) | Batch queue concept only; do not adopt premium account audiobook acquisition. |
| [bisnuray](https://github.com/bisnuray/ScribdDownloader) | No account-cookie or proxy extraction adopted. |
| [tobiasBora](https://github.com/tobiasBora/Scribd-downloader) | README acknowledges historical tool no longer works; no code adopted. |
| [young-piu](https://github.com/young-piu/scribd-pdf-downloader) | Page ordering/progress and browser UI concepts only; no restricted rendering capture. |
| [luigi8bits](https://github.com/luigi8bits/scribd-dl) | Site-specific route classification, document image mode and podcast format separation. Independent visible-link companion and public image pipeline. |

Only explicitly available public publisher files, ordinary references, official editions, publisher-declared podcast RSS enclosures, and user-owned/authorized local images are supported. This release does not claim that every document is publicly downloadable or that every page of an original document is represented by the links supplied.
