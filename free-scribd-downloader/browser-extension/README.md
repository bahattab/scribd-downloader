# Public Podcast Companion (Chrome / Edge)

This optional, unpacked extension is a user-initiated bridge from the ordinary public Everand podcast search page to Free Scribd Downloader 0.6.11 or newer. It is not a challenge workaround, catalogue crawler, account login helper, media extractor, or a direct-download guarantee. Only a publicly rendered result page that the site actually makes accessible while signed out is supported. The application still checks publisher RSS and requires appropriate authorization before downloading eligible spoken-word episodes.

## التثبيت والاستخدام (بالعربيّة)

1. استعمل ملفّ تعريفٍ مخصّصًا في Chrome أو Edge دون تسجيل دخولٍ إلى Everand؛ ثبِّت الإضافة فيه فقط. لا تستعمل ملفّ تعريفٍ مُسجَّل الدخول.
2. افتح `chrome://extensions` أو `edge://extensions`، ثمّ فعِّل وضع المطوّر (Developer mode)، واختر Load unpacked (تحميل إضافة غير مجمّعة)، وحدِّد مجلّد `browser-extension` الموجود بجوار البرنامج. تطلُب الإضافة عند التثبيت صلاحية الوصول إلى العنوان المحلّيّ `127.0.0.1` فقط؛ ليس لها إذنٌ دائمٌ للوصول إلى Everand أو المواقع الأخرى. يمكنك تثبيت أيقونة الإضافة في شريط المتصفّح.
3. افتح البرنامج، واختر «البودكاست»، ثمّ مصدر البحث «المتصفّح العاديّ (الإضافة)». أدخل اسم البرنامج أو الحلقة، واضغط «بحث».
4. انسخ رمز الاقتران المؤقّت، وافتح رابط البحث العامّ الذي يعرضه البرنامج في المتصفّح الذي ثبَّتَّ فيه الإضافة. الرمز صالحٌ لمرّة واحدة وخمس دقائق، فلا تشاركه.
5. انتظر ظهور نتائج البحث العامّة في Everand. في حال ظهور Client Challenge أو طلب تسجيل دخولٍ أو حجب الوصول، لا تحاول تجاوزَ ذلك؛ الإضافة لا تقرأ الصفحة المحجوبة. يجوز إجراء التحقّق العاديّ الذي يتيحه الموقع بنفسك إن كان متاحًا دون تسجيل دخولٍ.
6. اضغط أيقونة الإضافة، وألصق الرمز، وأكِّد أنّك لم تسجِّل الدخول. اضغط زرّ الإرسال.
7. عُد إلى البرنامج لمراجعة النتائج. لإحضار صفحةٍ أخرى، استخدم التنقّل داخل البرنامج وكرِّر الاقتران. أسماء النتائج الواردة من المتصفّح لا تثبت إمكانيّة تنزيلها؛ يُتحقَّق من مصدر RSS للناشر على نحوٍ مستقلّ.

## Permissions and data

- `activeTab` and `scripting`: run the visible-card projection in the selected tab only after the user opens and clicks the action. No permanent Everand host permission, background scraping, content script, or session access.
- `http://127.0.0.1/*` is the only persistent host permission, disclosed at unpacked installation. It avoids interrupting the popup with a new permission prompt each time. The POST destination is determined only by the one-use, validated local pairing code; redirects and credentials are disabled.
- The submitted payload is limited to the one-use code, exact public search URL, up to 100 visible titles and public catalogue links, pagination count, and next-page indicator. It carries no cookies, account information, private player state, hidden metadata, media, other browsing data, or arbitrary page text.
- A present challenge, sign-in wall, unready or unsupported page is rejected. An explicit zero-results page is distinguishable from absent/loading cards. No results are uploaded automatically.
- Extension installation is manual; no account or paid membership is required to install the local companion. This repository does not publish an extension to a browser store.

## Developer validation

From repository root:

```sh
node --test browser-extension/tests/*.test.mjs
python tests/browser_handoff_smoke.py --report qa/browser-handoff.json
```

For a packaged Windows executable, append `--exe dist/FreeScribdDownloader/FreeScribdDownloader.exe` (requires Playwright Chromium). The smoke replays a separately observed public results fixture, loads the actual packaged extension, runs the real projection on the rendered page, uses the actual popup form and actual extension-origin HTTP against the engine, and checks the application GUI. The real Chrome toolbar click is a separate manual check; Playwright substitutes only that browser-privileged activation and tab selection in the fixture test. No live Everand data is fetched by the fixture replay.

## Public link features (1.1.0)
Open a supported public document, presentation or podcast page and choose Send page reference, or inspect visible explicit external download anchors on Scribd/SlideShare. Select links and send them to the clipboard (maximum 20 per scan). The Windows companion opens a review dialog if clipboard monitoring is enabled. Direct authorized PNG/JPEG links may be merged in the app in the supplied order. This is not a preview capture, authentication workaround, or completeness guarantee.
