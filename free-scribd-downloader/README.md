# Free Scribd Downloader • 0.6.7

**برنامج مستقلّ لإدارة تنزيل المستندات**، تطوير للإصدار 0.5.0 من مشروع [Free Scribd Downloader](https://github.com/bahattab/scribd-downloader). يستبدل واجهة تنزيل الدفعة الواحدة بلوحة إدارة تنزيلات دائمة، مستوحاة وظيفيًّا من qBittorrent، من دون الاعتماد عليه أو نسخ تصميمه حرفيًّا.

## تشغيل Windows

1. فكّ ضغط الحزمة في مجلّد مستقلّ.
2. إذا لم يكن Python 3.10 أو أحدث موجودًا، نزّله من https://www.python.org/downloads/windows/.
3. شغّل `Setup-Windows.cmd` مرّة واحدة لتثبيت الاعتماديات في بيئة خاصّة.
4. شغّل `Start-Windows.cmd`. تُفتَح نافذة تطبيق عبر Microsoft Edge إذا كان متاحًا، أو المتصفّح الافتراضيّ. يجب إبقاء نافذة المحرّك مفتوحة، أو الخروج من قائمة «خروج» لإيقافه وحفظ حالته.
5. للمعالجة المحلّية دون اتصال، استخدم زر «اختبار التنزيل»، أو «استيراد ملفّات» لاختيار مستندات لديك حقّ تحويلها.
6. النسخة المُثبّتة: تحقّق من [صفحة الإصدارات](https://github.com/bahattab/scribd-downloader/releases) لتحميل Windows Setup عند اكتمال البناء. لبناء الحزمة من المصدر ثبّت Inno Setup 6 ثم شغّل `Build-Windows.cmd`. ملفّات البناء غير مُوقَّعة توقيع Authenticode.

على Linux أو macOS: `sh Start-Unix.sh`. يمكن التشغيل من الطرفية بـ `python app.py --no-browser` واستخدام عنوان `127.0.0.1` المطبوع. لا يتطلّب البرنامج Node.js أو qBittorrent أو أيّ خدمة خارجية لتحويل المستندات.

## الوظائف

- إضافة رابط أو قائمة من 100 رابط لكل دفعة؛ استيراد قوائم TXT وحافظة النصوص.
- قائمة دائمة حتى 20,000 مهمّة؛ حفظ الحالة والإعدادات على جهازك واستبدال حالة التنزيلات المقطوعة بإيقاف مؤقّت.
- 1–4 عمليات متزامنة؛ أولوية قابلة للتعديل، وتصفية، وتصنيف، وبحث وفرز، وتحديد متعدد.
- إيقاف/استئناف/إلغاء، إعادة المحاولة يدويًّا، وإعادة تلقائية لأخطاء الشبكة (0–2). الاستئناف يعيد طلب الملف من أوّله ولا يعد باستئناف من البايت المُنقَطع؛ تُحفَظ الصيغ التي اكتملت بالفعل.
- متابعة حجم الملفّ، البايتات المحمّلة، السرعة ومخطّط السرعة الفعليّة، والوقت المتبقّي عندما يُعرَف الحجم والسرعة؛ لا تُختلق قيم غير متاحة. النسبة تجمع 85% لنقل المصدر و15% للتحويل والحفظ.
- حفظ PDF أو DOCX أو TXT أو مجموعة منها في المهمّة نفسها. PDF الأصليّ وDOCX الأصليّ يُحفَظان كما هما. التصدير إلى DOCX/TXT من PDF/PPTX هو استخراج نصّيّ، وليس إعادة بناء تنسيق الشرائح أو الصور. لا يوجد OCR. تحويل DOCX/PPTX/TXT إلى PDF يتطلّب [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/)، مع الحفاظ على التخطيط بحسب قدرة محرّك التحويل. لا يتطلّب PDF الأصليّ LibreOffice.
- حدّ 50 MB لكلّ ملفّ و500 صفحة PDF؛ حدود لمحتوى Office المضغوط. لا يُستبدَل ملفّ موجود؛ يُضاف رقم عند تكرار الاسم. عند إخفاق بعض الصيغ يظهر «مكتمل جزئيًّا».
- واجهة عربيّة وإنجليزية، ووضع فاتح وداكن، ولوحة تفاصيل، وسجلّ عمليّات، وفتح الملفّات ومجلّداتها، وتصدير قائمة المهام بصيغة JSON.

## حدود Scribd

البرنامج مجانيّ ولا يطلب تسجيل الدخول إلى Scribd. يدعم رابط تنزيل مباشر متاح علنًا، أو صفحة Scribd عادية تعرض رابط ملفّ صريحًا ومتاحًا للتنزيل، أو استيراد مستند حصلت عليه بصورة مشروعة. لا يستخدم واجهات غير معلنة أو مسار العرض المُضمّن لاستخراج المستندات غير المسموح بتنزيلها؛ لا يتجاوز اشتراكًا أو طلب دخول أو CAPTCHA. حسب مركز مساعدة Scribd، يحدّد الناشر ما يمكن تنزيله، ومعظم المستندات القابلة للتنزيل تتطلّب اشتراكًا: https://support.scribd.com/hc/en-us/articles/30718664900500-Downloading-documents-from-Scribd. عند غياب رابط تنزيل متاح تظهر حالة «غير متاح». إن كان الملفّ مسموحًا به عبر حسابك، استخدم زرّ التنزيل الرسميّ، ثم استورده للمعالجة.

يدعم المحرّك أيضًا روابط التنزيل العامّة التي تُصرّح بنوع الملفّ أو سمة التنزيل وإن لم تحتوِ على امتداد. عند ظهور زرّ تنزيل دون رابط ملفّ عام، يُوضّح السبب بدل اعتبار الصفحة مستندًا.

لا يوجد في الإصدار الحاليّ بحث شامل داخل فهرس Scribd؛ البحث في جدول مهامّك محلّيّ. لا يُدّعى أنّ كلّ مستند Scribd يمكن تنزيله بلا حساب. لا توجد آليّة تورنت، أو رفع للملفّات، أو مشاركة P2P.

## تنزيل البودكاست واستيراد الصور وعروض SlideShare (0.6.6)

- **بودكاست:** من زرّ «البودكاست»، ألصِق رابط البرنامج أو الحلقة من Everand؛ يبحث المحرّك تلقائيًّا عن RSS الرسميّ، ويمكن أيضًا إدخال رابط RSS مباشرةً. اختر حلقةً، أو دفعةً تصل إلى 100 حلقة، أو «تنزيل جميع الحلقات» المتاحة مؤهَّلةً في الموجز، وأكِّد الإذن بالتنزيل. تُحفَظ ملفات MP3 الفعليّة المُعلَنة في RSS بعد التحقُّق من نوعها ومُدّتها وبصمة SHA-256. الحدّ 150 MB للحلقة. يعرض التطبيق الناشر، ومصدر الموجز، ورابط الملفّ، والمُدّة. لا يستعمل مشغّل Everand أو واجهات خاصّة، ولا يُنزّل البودكاست الموسيقيّ على أساس أنّه كلام. أرشيف RSS قد لا يشمل كلّ الحلقات التاريخيّة.
- **روابط Everand:** مثال [البرنامج](https://www.everand.com/podcast-show/414106971/TED-Talks-Daily) مرتبط بموجز [Acast الرسميّ](https://feeds.acast.com/public/shows/ttd) الذي يُعلن عنه [موقع البرنامج](https://shows.acast.com/ttd). رابط [الحلقة](https://www.everand.com/listen/podcast/731670963) أو صيغة /podcast/ يُقابل عنوان Sunday Pick وتاريخ 12 مايو 2024؛ المعرّف الرقميّ في Everand غير متحقَّق منه استقلاليًّا، لذا يجب تطابق العنوان والتاريخ في RSS نفسه. إذا غاب التطابق، لا تُحفَظ نسخة بديلة. في 0.6.7 يُكتشف RSS لروابط البرامج والحلقات غير المفهرسة سابقًا عبر الصفحة العامّة المرتبطة بمعرّف Everand، ودليل Apple Podcasts العامّ، والتحقُّق من العنوان وبيانات الناشر وعناوين الحلقات في RSS. إذا لم تكفِ بيانات صفحة Everand العامّة، يبحث البرنامج عن مرشّح فريد من عنوان الرابط، ويطابق عنوان الناشر والحلقة وتاريخها في الدليل وRSS، ويطلب تأكيد هويّة المرشّح بصورة منفصلة قبل إضافته؛ لا يُعدّ ذلك إثباتًا لمعرّف Everand الرقميّ. عند التعارض أو الغموض لا يُنزَّل أيّ ملفّ بديل. لا يمكن ضمان مطابقة جميع الأدلة أو الحلقات الخاصة.
- **SlideShare:** يقبل روابط /slideshow/ و/المؤلّف/العرض، ويفحص رابط ملفّ عامّ وصريح نصَّتْ عليه الصفحة إذا وُجد. لا يجمع صور معاينات الشرائح أو يستخدم نقاط تنزيل داخليّة. [سياسة التنزيل الرسميّة](https://support.scribd.com/hc/en-us/articles/360055178051-Downloading-Slideshare-content). إذا لم يُعلن الناشر ملفًّا مجانيًّا، تظهر حالة «غير متاح»؛ يمكنك استيراد العرض المرخَّص.
- **Scribd:** صيغة /embeds/المعرّف/content تُحوَّل إلى رابط /document/المعرّف العاديّ قبل الاتّصال. لا يتّصل المحرّك بمسار المعاينة.
- **الصور إلى PDF:** اختر 1–50 صورة PNG/JPEG تملكها أو لديك إذن باستخدامها، ورتّبها في القائمة. الناتج PDF محلّيّ، صفحة لكلّ صورة، حدّ 50 MB إجماليًّا للصور و40 مليون بكسل إجماليًّا. لا يجمع صورًا من معاينات الكتب المحميّة، ولا يحتوي الناتج على OCR؛ لا يدعم إخراج DOCX/TXT من هذه الصور.


### البحث الآليّ وخيار تنزيل الكلّ (0.6.7)

1. افتح «البودكاست» وألصق رابط صفحة Everand العامّة؛ لا يلزم إدخال RSS يدويًّا.
2. اعرض الحلقات ومصدر الناشر الذي تحقّق منه البرنامج. للحلقة المفردة يُتحقّق من العنوان وتاريخ النشر المعلن.
3. اضغط «تنزيل جميع الحلقات» بعد تأكيد الإذن. يشمل الطابور جميع ملفات MP3 العامّة المؤهّلة في الموجز الحاليّ، لا الصفحة أو نتائج التصفية فقط. يعرض البرنامج العدد والحجم المُعلن، وقد يكون بعض الأحجام مجهولًا. تُستبعَد الحلقات المصنَّفة موسيقى بوضوح، ولا يُنفَّذ تحليل صوتيّ للتصنيف؛ اختر فقط المحتوى الكلاميّ المسموح بتنزيله.
4. يمكن إضافة الطابور موقوفًا مؤقّتًا واستئنافه لاحقًا. الحدّ 10,000 حلقة لكلّ موجز و20,000 سجلّ في الطابور؛ منع التكرار وفق مصدر RSS ومعرّف الحلقة. لا يعني عدد Everand أن جميع الحلقات موجودة في RSS: مثلًا، [The Kids of Rutherford County](https://www.everand.com/podcast-show/679038712/The-Kids-of-Rutherford-County) ظهر في موجز [الناشر](https://feeds.simplecast.com/Kr7O_C5R) بحلقتين عامّتين فقط أثناء التحقّق.
5. يستخدم البحث [Apple iTunes Search API](https://developer.apple.com/library/archive/documentation/AudioVideo/Conceptual/iTuneSearchAPI/) لاكتشاف روابط الموجزات العامّة، ولا ينزّل معاينات من Apple أو يحاول تجاوز اشتراك Everand. إذا غابت بيانات صفحة Everand العامّة، يظهر مرشّح موثوق المصدر للتأكّد من هويّته؛ وإذا لم يُعثر على مرشّح فريد مطابق في RSS أو تعارضت البيانات، يعرض السبب ولا يُنزّل برنامجًا آخر.

المراجع الوظيفيّة (لم تُنسخ منها شيفرة تجاوز القيود): [Phoenix124](https://github.com/Phoenix124/scribd-downloader)، [the mrsami](https://github.com/themrsami/scribd-downloader)، [vaginessa](https://github.com/vaginessa/Scribd-Downloader)، [evmer](https://github.com/evmer/scribd-downloader)، [mrtztg](https://github.com/mrtztg/scribd_dl)، [bisnuray](https://github.com/bisnuray/ScribdDownloader)، [tobiasBora](https://github.com/tobiasBora/Scribd-downloader)، [young-piu](https://github.com/young-piu/scribd-pdf-downloader)، [luigi8bits](https://github.com/luigi8bits/scribd-dl).

## البحث التلقائيّ عن الطبعات الرسميّة البديلة (0.6.5)

فعّل «البحث تلقائيًّا عن طبعات رسميّة مجانيّة» عند إضافة رابط أو دفعة روابط Scribd. لم تعد القائمة محصورة في معرّفين. يحاول المحرّك قراءة بيانات النشر العامّة للصفحة، والبحث حسب DOI أو معرّف إصدار arXiv أو العنوان في فهارس النشر والمكتبة.

- **arXiv وPLOS:** جلب السجلّ الرسميّ ورابط PDF المُعلَن فيه، والتحقّق من المعرّف (بما فيه إصدار arXiv المحدّد)، والعنوان والمؤلّف في الملفّ.
- **Crossref وLibrary of Congress:** البحث عن السجلّات المرشّحة حسب العنوان. لا تعني نتيجة البحث أنّها مطابقة أو أنّ PDF متاح.
- **Europe PMC:** البحث عن سجلّ DOI مفتوح الوصول ورابط PDF مُعلن من المستودع. التوافر يعتمد على المصدر.
- عند تعذّر الوصول إلى بيانات مستند Scribd العامّة، لا يكفي اسم URL لإثبات هويّة الملفّ؛ يعرض البرنامج السجلّ المرشّح ويطلب من المستخدم تأكيد هويّة العمل قبل الحفظ. لا يُحفَظ شيء عند غياب التطابق أو وجود تعارض. لا يدّعي البرنامج مطابقة بايتات ملفّ Scribd أو تنسيقه.
- في التفاصيل: الناشر، المعرّف، رابط السجلّ والملفّ الرسميّ، عدد صفحات PDF، أساس التحقّق، وبصمة SHA-256 في سجلّ الطابور. يبقى وضع التنزيل العامّ المباشر واستيراد الملفّات كما هو.
- يمكن البحث عن أيّ رابط مستند Scribd صالح، لكنّ تغطية الفهارس والتوافر المجانيّ ليست شاملة. العروض والكتب غير المتاحة في المصادر المدعومة قد لا ينتج عنها PDF.
- المستندان المُراجَعان في 0.6.4 لا يزالان مدعومين ببصمتيهما المُثبّتتين.

المراجع الرسميّة: [arXiv](https://info.arxiv.org/help/api/user-manual.html)، [PLOS](https://api.plos.org/)، [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)، [Library of Congress](https://www.loc.gov/apis/json-and-yaml/requests/endpoints/)، [Europe PMC](https://dev.europepmc.org/RestfulWebService).

## الخصوصيّة والتشغيل

المحرّك يستمع إلى `127.0.0.1` فقط، مع التحقّق من المصدر والرمز الداخليّ لطلبات التغيير. يُخزّن سجلّ التنزيلات والإعدادات والملفّات المُستورَدة في مجلّد بيانات محليّ مستقلّ عن v0.5.0؛ على Windows يكون `%LOCALAPPDATA%\FreeScribdDownloader-0.6`. حذف المهمّة يحذف نسخة الاستيراد الداخليّة ويحافظ على الملفّات المحفوظة. لا تُنشر الحالة إلى GitHub. لا تُدخِل روابط سرّيّة في قائمة قابلة للتصدير. لا تُعرِض هذا الخادم مباشرةً على الإنترنت.

## الاختبار والبناء

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
node --check web/app.js
python app.py --self-test self-test.json
python -m pip install playwright "mutagen>=1.47,<2"
python -m playwright install chromium
python tests/browser_smoke.py --screenshots qa
```

اختبارات وحدة وتكامل محليّة تشمل تحويل PDF، استخراج نصّ الشرائح، روابط التنزيل الصريحة، سلامة الأسماء، التصفية الشبكيّة، الطابور والأولويّة، الإيقاف والاستئناف، الاحتفاظ بالحالة، وواجهة HTTP. استخدم «اختبار التنزيل» لإنشاء مستند أصليّ تجريبيّ وتحويله، دون الاتصال بـ Scribd.

## Engineering notes (English)

The existing 0.5.0 repository was reviewed at commit `edd5ec3d7fe114e40246e77693d03964542950a5`. It provided a sequential desktop/web workflow, ephemeral jobs and PDF output. Version 0.6.4 is a self-contained successor with a Python scheduler and local browser-based desktop UI, preserving the project's Arabic filenames and safe duplicate handling. It deliberately uses explicit authorized download links rather than the earlier embed rendering worker. The app uses original branding and layout; the reference is [qBittorrent](https://github.com/qbittorrent/qBittorrent), not its BitTorrent engine or a replica of its interface.

Runtime: Python 3.10+, pypdf, python-docx; LibreOffice optional. PyInstaller is needed only for the Windows build script. Tests use original/generated fixtures, not protected content. The Windows release workflow gates publishing on a native executable self-test, browser smoke test, real HTTPS fixture download, and installed-app test. The Scribd public-domain probe records success or unavailability separately; an unavailable probe does not mean Scribd downloading succeeded.
