# Free Scribd Downloader • 0.6.3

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
- قائمة دائمة حتى 1,000 مهمّة؛ حفظ الحالة والإعدادات على جهازك واستبدال حالة التنزيلات المقطوعة بإيقاف مؤقّت.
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

## الخصوصيّة والتشغيل

المحرّك يستمع إلى `127.0.0.1` فقط، مع التحقّق من المصدر والرمز الداخليّ لطلبات التغيير. يُخزّن سجلّ التنزيلات والإعدادات والملفّات المُستورَدة في مجلّد بيانات محليّ مستقلّ عن v0.5.0؛ على Windows يكون `%LOCALAPPDATA%\FreeScribdDownloader-0.6`. حذف المهمّة يحذف نسخة الاستيراد الداخليّة ويحافظ على الملفّات المحفوظة. لا تُنشر الحالة إلى GitHub. لا تُدخِل روابط سرّيّة في قائمة قابلة للتصدير. لا تُعرِض هذا الخادم مباشرةً على الإنترنت.

## الاختبار والبناء

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
node --check web/app.js
python app.py --self-test self-test.json
python -m pip install playwright
python -m playwright install chromium
python tests/browser_smoke.py --screenshots qa
```

اختبارات وحدة وتكامل محليّة تشمل تحويل PDF، استخراج نصّ الشرائح، روابط التنزيل الصريحة، سلامة الأسماء، التصفية الشبكيّة، الطابور والأولويّة، الإيقاف والاستئناف، الاحتفاظ بالحالة، وواجهة HTTP. استخدم «اختبار التنزيل» لإنشاء مستند أصليّ تجريبيّ وتحويله، دون الاتصال بـ Scribd.

## Engineering notes (English)

The existing 0.5.0 repository was reviewed at commit `edd5ec3d7fe114e40246e77693d03964542950a5`. It provided a sequential desktop/web workflow, ephemeral jobs and PDF output. Version 0.6.3 is a self-contained successor with a Python scheduler and local browser-based desktop UI, preserving the project's Arabic filenames and safe duplicate handling. It deliberately uses explicit authorized download links rather than the earlier embed rendering worker. The app uses original branding and layout; the reference is [qBittorrent](https://github.com/qbittorrent/qBittorrent), not its BitTorrent engine or a replica of its interface.

Runtime: Python 3.10+, pypdf, python-docx; LibreOffice optional. PyInstaller is needed only for the Windows build script. Tests use original/generated fixtures, not protected content. The Windows release workflow gates publishing on a native executable self-test, browser smoke test, real HTTPS fixture download, and installed-app test. The Scribd public-domain probe records success or unavailability separately; an unavailable probe does not mean Scribd downloading succeeded.
