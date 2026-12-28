'use strict';
const $=s=>document.querySelector(s), $$=s=>Array.from(document.querySelectorAll(s));
const ar={browse:'استعراض…',workspace:'مدير تنزيل المستندات',connecting:'جارٍ الاتصال',settings:'الإعدادات',file:'إضافة روابط',import:'استيراد ملفات',test:'اختبار التنزيل',export:'تصدير القائمة',exit:'خروج',add:'إضافة روابط',resume:'استئناف',pause:'إيقاف مؤقّت',retry:'إعادة المحاولة',cancel:'إلغاء',remove:'حذف',pauseAll:'إيقاف الكلّ',resumeAll:'استئناف الكلّ',transfers:'التنزيلات',formats:'الصِّيَغ',categories:'التصنيفات',local:'مساحة عمل محليّة',private:'ملفّاتك تبقى على جهازك',active:'نشِطة',completed:'مكتملة',speed:'سرعة التنزيل',speedShort:'السرعة',queueOrder:'ترتيب الطابور',newest:'الأحدث أولًا',name:'الاسم',progress:'التقدُّم',size:'الحجم',format:'الصيغة',status:'الحالة',eta:'متبقٍّ',priority:'الأولويّة',category:'التصنيف',added:'تاريخ الإضافة',emptyTitle:'لا توجد تنزيلات',emptyDesc:'أضِف روابط Scribd أو استورِد مستندات مسموحًا بها للبدء.',general:'عامّ',files:'الملفّات',log:'سجلّ التنفيذ',ready:'المحرِّك جاهز',addDesc:'ألصِق حتى 100 رابط، كلّ رابط في سطر.',documentLinks:'روابط المستندات',paste:'لصق من الحافظة',loadList:'تحميل قائمة TXT',selectFiles:'اختيار ملفّات',importHint:'PDF, DOCX, PPTX, TXT · 50 MB لكلّ ملفّ',outputFormats:'صِيَغ الحفظ',folder:'مجلّد الحفظ',formatHint:'تحويل DOCX وTXT نصّيّ. تحويل ملفّات Office إلى PDF يستخدم محرّك LibreOffice المحليّ.',addPaused:'إضافة بحالة الإيقاف المؤقّت',close:'إغلاق',startDownloads:'إضافة إلى الطابور',settingsDesc:'إدارة محرِّك التنزيل المحليّ.',workers:'الحدّ الأقصى للتنزيلات المتزامنة',rate:'حدّ السرعة لكلّ تنزيل (KiB/s، صفر = بلا حدّ)',retries:'إعادة المحاولة تلقائيًّا عند خطأ الشبكة',policy:'لا يتطلّب البرنامج حسابًا. يُنزِّل الملفّات المتاحة للتنزيل علنًا أو الملفّات التي تستوردها.',save:'حفظ الإعدادات',all:'كلّ التنزيلات',queued:'في الانتظار',paused:'متوقّفة مؤقّتًا',failed:'متعثّرة',cancelled:'مُلغاة',selectTransfer:'اختر تنزيلًا لعرض تفاصيله وملفّاته.',noFiles:'لا توجد ملفّات محفوظة بعد.',noLogs:'لا توجد أحداث بعد.',selected:'مُحدَّد',items:'تنزيل',running:'الطابور يعمل',stopped:'الطابور متوقّف',source:'المصدر',destination:'الوجهة',openFolder:'فتح المجلّد',openFile:'فتح الملفّ',openSource:'فتح المصدر',details:'التفاصيل',message:'الرسالة',attempt:'المحاولة',saved:'المحفوظ',noSelection:'حدِّد تنزيلًا أولًا.',removeConfirm:'حذف المهامّ المُحدَّدة من القائمة؟ ستبقى الملفّات المحفوظة.',exitConfirm:'إغلاق المحرِّك؟ ستتوقّف التنزيلات الجارية مؤقّتًا.',setCat:'أدخِل التصنيف الجديد',officeYes:'LibreOffice متاح للتحويل إلى PDF.',officeNo:'LibreOffice غير مُثبَّت في بيئة التطوير؛ ملفات PDF الأصليّة تُحفَظ مباشرةً.',officeMissingBundled:'محرّك LibreOffice المُرفق غير متاح؛ أعِد تثبيت حزمة البرنامج الكاملة.',online:'محلّيّ متّصل',offline:'المحرِّك غير متّصل',chooseFormat:'اختر صيغة حفظ واحدة على الأقلّ.',selectImport:'اختر ملفّات للاستيراد.',addedResult:'أُضيفت إلى الطابور',duplicates:'مُكرَّرة',savedSettings:'تمّ حفظ الإعدادات.',nothing:'لا يطابق أيّ تنزيل هذا المرشِّح.',search:'ابحث بالاسم أو الرابط أو التصنيف…',speedHistory:'سرعة التنزيل الفعليّة · آخر 30 ثانية',uncategorized:'بلا تصنيف',localSample:'عيّنات محليّة',Queued:'في الانتظار',Resolving:'جارٍ التحقُّق',Downloading:'جارٍ التنزيل',Converting:'جارٍ التحويل',Completed:'مكتمل',Partial:'مكتمل جزئيًّا',Failed:'تعذَّر',Unavailable:'غير متاح',Paused:'متوقّف مؤقّتًا',Pausing:'جارٍ الإيقاف',Cancelled:'أُلغي',Cancelling:'جارٍ الإلغاء'};
const en={all:'All downloads',queued:'Queued',paused:'Paused',failed:'Needs attention',cancelled:'Cancelled',selectTransfer:'Select a transfer to view its details and files.',noFiles:'No saved files yet.',noLogs:'No events yet.',selected:'selected',items:'transfers',running:'Queue running',stopped:'Queue paused',source:'Source',destination:'Destination',openFolder:'Open folder',openFile:'Open file',openSource:'Open source',details:'Details',message:'Message',attempt:'Attempt',saved:'Saved',noSelection:'Select a transfer first.',removeConfirm:'Remove selected transfers from the list? Saved files are kept.',exitConfirm:'Exit the engine? Active transfers will be paused.',setCat:'Enter the new category',officeYes:'LibreOffice detected: Office → PDF is available.',officeNo:'Source mode: LibreOffice not detected. Original PDFs can still be saved directly.',officeMissingBundled:'Bundled Office runtime missing. Reinstall the complete application.',online:'Local engine online',offline:'Engine offline',chooseFormat:'Choose at least one output format.',selectImport:'Choose files to import.',addedResult:'Added to queue',duplicates:'duplicates',savedSettings:'Settings saved.',nothing:'No transfers match this filter.',search:'Search title, URL, category…',speedHistory:'Actual download speed · last 30 seconds',uncategorized:'Uncategorized',localSample:'Local samples'};
Object.assign(en,{officialCopy:'Use a verified official publisher edition (not the original Scribd file)',officialPublisher:'Official publisher',officialUrl:'Verified official file URL',officialEdition:'Edition difference',officialVerified:'Publisher PDF verification',verified:'Verified against reviewed SHA-256',pendingVerification:'Pending download verification',officialDifferent:'Same legal work; different edition and layout. Not the exact Scribd file.',officialMissing:'No verified edition for one or more entered links. Nothing will be queued.',officialSelect:'Supported Scribd documents:',openOfficial:'Open publisher PDF',originalPages:'Scribd pages',officialPages:'Official pages'});
Object.assign(ar,{officialCopy:'تنزيل طبعة رسميّة مُتحقَّق منها من الناشر (ليست ملفّ Scribd الأصليّ)',officialPublisher:'الناشر الرسميّ',officialUrl:'رابط الملفّ الرسميّ المُتحقَّق منه',officialEdition:'اختلاف الطبعة',officialVerified:'التحقُّق من ملفّ الناشر',verified:'مطابق لبصمة SHA-256 المُراجَعة',pendingVerification:'في انتظار التحقُّق عند التنزيل',officialDifferent:'العمل القانونيّ نفسه؛ طبعة وتخطيط مختلفان. ليس ملفّ Scribd الأصليّ.',officialMissing:'لا توجد طبعة مُتحقَّق منها لرابط واحد أو أكثر. لن تُضاف أيّ مهمّة.',officialSelect:'مستندات Scribd المدعومة:',openOfficial:'فتح PDF من الناشر',originalPages:'صفحات Scribd',officialPages:'صفحات الطبعة الرسميّة'});
Object.assign(en,{officialCopy:'Search official free editions automatically (not original Scribd bytes)',officialMissing:'New links will be searched using public metadata and official catalogs. Only confirmed publication identities are downloaded.',officialSelect:'Previously reviewed editions:',officialDifferent:'Same identified work; the exact Scribd upload and layout are unverified.',discovered:'PDF identifier, title and author verified',identityBasis:'Identity evidence',linkIdentity:'Versioned identifier or DOI filename supplied in the link; uploaded bytes not verified',userIdentity:'Publication identity confirmed by you; official PDF independently verified',confirmCandidate:'Confirm publication and try download',confirmPrompt:'Have you personally checked that this official record is the same publication as the Scribd document? The original upload and its layout remain unverified.',metadataIdentity:'Public document metadata; uploaded bytes not verified',titleIdentity:'Public title and author; uploaded bytes not verified',searchPending:'Official search pending or unconfirmed',unknownPages:'Unknown',candidateHeading:'Search suggestions — not verified as the same document; no files saved',candidateLink:'Open bibliographic record',openRecord:'Open official record',identifier:'Publication identifier'});
Object.assign(ar,{officialCopy:'البحث تلقائيًّا عن طبعات رسميّة مجانيّة (ليست ملفّات Scribd الأصليّة)',officialMissing:'سيُبحث عن الروابط الجديدة عبر البيانات العامّة والفهارس الرسميّة. لا تُنزَّل إلا نسخة ذات هويّة نشر مُتحقَّق منها.',officialSelect:'طبعات راجعناها سابقًا:',officialDifferent:'العمل المُحدَّد نفسه؛ لم تُتحقَّق مطابقة ملفّ Scribd أو تنسيقه.',discovered:'تمّ التحقُّق من معرّف PDF وعنوانه ومؤلِّفه',identityBasis:'دليل الهويّة',linkIdentity:'معرّف إصدار أو اسم ملفّ DOI في الرابط؛ لم تُتحقَّق بايتات الملفّ المرفوع',userIdentity:'أكّدتَ هويّة العمل؛ وتحقّق البرنامج من PDF الرسميّ بصورة مستقلّة',confirmCandidate:'تأكيد هويّة العمل ومحاولة التنزيل',confirmPrompt:'هل تحقّقتَ بنفسك من أنّ هذا السجلّ الرسميّ يخصّ العمل نفسه في Scribd؟ لم تُتحقَّق مطابقة الملفّ المرفوع أو تنسيقه.',metadataIdentity:'بيانات المستند العامّة؛ لم تُتحقَّق بايتات الملفّ المرفوع',titleIdentity:'العنوان والمؤلِّف من البيانات العامّة؛ لم تُتحقَّق بايتات الملفّ المرفوع',searchPending:'البحث الرسميّ قيد الانتظار أو لم تثبت المطابقة',unknownPages:'غير معلوم',candidateHeading:'اقتراحات البحث — لم تثبت مطابقتها للمستند؛ لم تُحفَظ ملفّات',candidateLink:'فتح السجلّ الببليوغرافيّ',openRecord:'فتح سجلّ الناشر',identifier:'معرّف النشر'});
Object.assign(en,{podcasts:'Podcasts',imagesToPdf:'Images to PDF',podcastTitle:'Download podcast episodes',podcastDesc:'Choose spoken-word episodes publicly offered by a publisher in a podcast feed.',podcastLink:'Public podcast RSS feed or supported show URL',podcastPreview:'Load episodes',feedUrl:'Feed source',podcastPublisher:'Publisher',mediaUrl:'Media file',duration:'Duration',podcastLength:'Declared size',podcastTotal:'Available episodes',selectPage:'Select this page',clearEpisodes:'Clear selection',prevPage:'Previous',nextPage:'Next',podFilter:'Filter episodes…',noEpisodes:'No matching episodes.',maxEpisodes:'Select up to 100 episodes.',loadingEpisodes:'Loading public episodes…',podcastHint:'Only public, permitted spoken-word recordings. MP3 is saved as offered by the publisher; no music or restricted audio bypass.',podcastPermission:'I have permission to download the selected publicly offered spoken-word episodes.',needPreview:'Load episodes and select at least one.',imageDialogTitle:'Combine local images into a PDF',imageDesc:'Import your own authorized PNG or JPEG snapshots from this device. No webpage capture or scraping.',imageFiles:'Select local PNG or JPEG images',imageHint:'1–50 images; 50 MB combined. Each image becomes one PDF page in the order below. PDF is image-only (no OCR).',imageTitle:'PDF title',imagePermission:'I own or have permission to combine these local images.',imageCreate:'Create PDF task',imageDefault:'My image pages',imageCount:'images',imageLimit:'Choose 1–50 PNG or JPEG images, at most 50 MB combined.',imageEmpty:'No images selected.',imageMoveUp:'Move earlier',imageMoveDown:'Move later',imageRemove:'Remove image',imageReadError:'Could not read a selected local image.',openFeed:'Open publisher feed',publicHttps:'Enter a complete public HTTPS URL.',mappingNote:'Source identification',localImages:'Local images',seconds:'seconds'});
Object.assign(ar,{podcasts:'البودكاست',imagesToPdf:'الصور إلى PDF',podcastTitle:'تنزيل حلقات البودكاست',podcastDesc:'اختر حلقات الكلام المسموح بتنزيلها علنًا عبر موجز الناشر.',podcastLink:'رابط موجز RSS العامّ للبودكاست أو البرنامج المدعوم',podcastPreview:'تحميل قائمة الحلقات',feedUrl:'مصدر الموجز',podcastPublisher:'الناشر',mediaUrl:'ملفّ الوسائط',duration:'المدّة',podcastLength:'الحجم المعلن',podcastTotal:'الحلقات المتاحة',selectPage:'تحديد هذه الصفحة',clearEpisodes:'إلغاء التحديد',prevPage:'السابق',nextPage:'التالي',podFilter:'ابحث في الحلقات…',noEpisodes:'لا توجد حلقات مطابقة.',maxEpisodes:'حدِّد حتى 100 حلقة.',loadingEpisodes:'جارٍ تحميل الحلقات العامّة…',podcastHint:'التسجيلات الكلاميّة العامّة المسموح بها فقط. يُحفَظ MP3 كما يقدِّمه الناشر، دون تنزيل موسيقى أو تجاوز القيود.',podcastPermission:'أؤكِّد أنَّ لديَّ الحقّ في تنزيل الحلقات الكلاميّة المُحدَّدة والمتاحة علنًا.',needPreview:'حمِّل قائمة الحلقات وحدِّد حلقةً واحدةً على الأقلّ.',imageDialogTitle:'دمج الصور المحليّة في PDF',imageDesc:'استورد صور PNG أو JPEG التي تملك حقّ استخدامها من هذا الجهاز فقط؛ دون التقاط صفحات المواقع أو استخراجها.',imageFiles:'اختيار صور PNG أو JPEG محليّة',imageHint:'من صورة واحدة إلى 50 صورة، بحجم إجماليّ 50 MB. كلّ صورة صفحة PDF وفق الترتيب أدناه؛ دون تعرّف نصّيّ (OCR).',imageTitle:'عنوان ملفّ PDF',imagePermission:'أؤكِّد أنَّني أملك هذه الصور المحليّة أو لديَّ الحقّ في دمجها.',imageCreate:'إنشاء مهمّة PDF',imageDefault:'صفحات الصور',imageCount:'صورة',imageLimit:'اختر من صورة واحدة إلى 50 صورة PNG أو JPEG، بحجم إجماليّ لا يتجاوز 50 MB.',imageEmpty:'لم تُحدَّد صور.',imageMoveUp:'تقديم الصورة',imageMoveDown:'تأخير الصورة',imageRemove:'إزالة الصورة',imageReadError:'تعذّرت قراءة إحدى الصور المحليّة.',openFeed:'فتح موجز الناشر',publicHttps:'أدخِل رابط HTTPS عامًّا وكاملًا.',mappingNote:'تحديد المصدر',localImages:'صور محليّة',seconds:'ثانية'});
Object.assign(en,{podcastLink:'Everand show/episode URL or official public RSS feed',downloadAllPodcasts:'Download all eligible episodes',podAllScope:'Whole feed (ignores the current search filter and page)',podKnownSize:'Known declared size',podUnknownSize:'episodes with unknown size',podMusicOmitted:'Explicitly music-focused items omitted',podBulkConfirm:'Add all eligible episodes from the loaded feed to the queue? The search filter does not limit this action. Duplicate jobs are skipped. Confirm that all intended recordings are public, permitted spoken-word episodes, not music or restricted audio.',podcastHint:'Only permitted public spoken-word recordings. Known music items are omitted, but metadata screening cannot guarantee that recordings contain no protected music. Review the episodes before queuing.',podcastPermission:'I have reviewed the intended episodes (including the whole feed when downloading all) and have permission to download these public spoken-word recordings, not music or restricted audio.',queueSelectionAll:'Select all matching transfers, across pages',feedTruncatedNote:'Feed preview is capped at 10,000 eligible entries; this action cannot access unavailable entries outside the preview.'});
Object.assign(ar,{podcastLink:'رابط برنامج أو حلقة من Everand أو موجز RSS الرسميّ العامّ',downloadAllPodcasts:'تنزيل كلّ الحلقات المؤهَّلة',podAllScope:'الموجز بأكمله (دون تقيد بمرشِّح البحث أو الصفحة الحاليّة)',podKnownSize:'إجماليّ الأحجام المُعلَنة المعروفة',podUnknownSize:'حلقة بحجم غير معلوم',podMusicOmitted:'عناصر موسيقيّة معرَّفة صراحةً استُبعِدت',podBulkConfirm:'هل تريد إضافة كلّ الحلقات المؤهَّلة من الموجز المحمَّل إلى الطابور؟ لا يقيّد مرشِّح البحث هذا الإجراء. تُتخطّى المهامّ المكرَّرة. أكِّد أنّ جميع التسجيلات المقصودة كلاميّة عامّة ومسموح بتنزيلها، وليست موسيقى أو مواد مقيّدة.',podcastHint:'التسجيلات الكلاميّة العامّة والمسموح بها فقط. تُستبعَد العناصر الموسيقيّة المعروفة، لكنّ فحص البيانات الوصفيّة لا يضمن خلوّ التسجيلات من موسيقى محميّة. راجع الحلقات قبل إضافتها إلى الطابور.',podcastPermission:'أؤكِّد أنّني راجعت الحلقات المقصودة (بما فيها الموجز الكامل عند تنزيل الكلّ)، وأنّ لديّ الحقّ في تنزيل هذه التسجيلات الكلاميّة العامّة، وليست موسيقى أو مواد مقيّدة.',queueSelectionAll:'تحديد كلّ التنزيلات المطابقة عبر الصفحات',feedTruncatedNote:'معاينة الموجز محدودة بـ10,000 إدخال مؤهَّل؛ لا يشمل هذا الإجراء الإدخالات غير المتاحة خارج المعاينة.'});
Object.assign(en,{podIdentityPermission:'Everand identity metadata was unavailable. I confirm that the candidate title, publisher and episode date (if shown) match the requested podcast. The Everand numeric ID has not been independently verified.',podIdentityConfirmNeeded:'Confirm the displayed candidate identity before queuing episodes.',podCandidateConfirmed:'User-confirmed directory candidate; Everand numeric ID not independently verified.'});
Object.assign(ar,{podIdentityPermission:'تعذّر الوصول إلى بيانات هويّة Everand. أؤكِّد أنَّ عنوان المُرشَّح والناشر وتاريخ الحلقة (إن ظهر) تطابق البودكاست المطلوب. لم يُتحقَّق بصورة مستقلّة من معرّف Everand الرقميّ.',podIdentityConfirmNeeded:'أكِّد هويّة المُرشَّح المعروض قبل إضافة الحلقات إلى الطابور.',podCandidateConfirmed:'مُرشَّح من دليل البودكاست أكّد المستخدم هويّته؛ لم يُتحقَّق بصورة مستقلّة من معرّف Everand الرقميّ.'});
Object.assign(en,{
podSearchLabel:'Find podcasts by name',podSearchPlaceholder:'Show or episode name…',podSearchKindLabel:'Search type',podSearchAll:'All',podSearchShows:'Shows',podSearchEpisodes:'Episodes',podSearchButton:'Search',podSearching:'Searching…',podSearchHint:'Search publicly available podcasts by name without entering an Everand or RSS URL. Everand catalogue status is shown for each result.',podSearchEverandLink:'Open public Everand catalogue search',podSearchResultsLabel:'Podcast search results',podSearchResultCount:'results',podSearchNoResults:'No matching public results. Try a different name or the show title.',podSearchDirectoryFallback:'No Everand listings were verified in these results; public directory candidates are shown.',podSearchPartial:'Some directory queries were unavailable; results may be incomplete.',podSearchInvalid:'Enter a podcast or episode name (2–200 characters), not a URL.',podSearchShow:'Show',podSearchEpisode:'Episode',podSearchPublisherHint:'Publisher hint from directory',podSearchPublisherUnknown:'Publisher not supplied',podSearchDateUnknown:'Date not supplied',podSearchProvider:'Directory',podSearchUnverified:'Everand listing not verified',podSearchVerified:'Public Everand listing observed',podSearchChoose:'Load episodes',podSearchChooseOne:'Load episode',podSearchChecking:'Checking RSS…',podSearchOpenSource:'Open directory record',podSearchBack:'Back to search results',podSearchIdentityPermission:'I confirm that the displayed candidate title, publisher and episode date (if shown) match the requested podcast. The public publisher feed is checked; Everand catalogue membership is not independently verified.',podSearchIdentityPermissionVerified:'I confirm that the displayed title, publisher and episode date (if shown) match the requested podcast. I have checked the public publisher feed shown below.',podSearchBadResponse:'Invalid podcast search response. Please try again.',podSearchBadPreview:'Invalid podcast preview response. Please try again.'
});
Object.assign(ar,{
podSearchLabel:'البحث بالاسم عن البودكاست',podSearchPlaceholder:'اسم البرنامج أو الحلقة…',podSearchKindLabel:'نوع البحث',podSearchAll:'الكلّ',podSearchShows:'البرامج',podSearchEpisodes:'الحلقات',podSearchButton:'بحث',podSearching:'جارٍ البحث…',podSearchHint:'ابحث بالاسم عن برامج البودكاست المتاحة علنًا دون إدخال رابط Everand أو RSS، وتظهر حالة الإدراج في فهرس Everand لكلّ نتيجة.',podSearchEverandLink:'فتح البحث في فهرس Everand العامّ',podSearchResultsLabel:'نتائج البحث عن البودكاست',podSearchResultCount:'نتيجة',podSearchNoResults:'لا توجد نتائج عامّة مطابقة. جرِّب اسمًا آخر أو عنوان البرنامج.',podSearchDirectoryFallback:'لم يُتحقَّق من أيّ إدراج في Everand ضمن هذه النتائج؛ تُعرَض مُرشَّحات من دليل البودكاست العامّ.',podSearchPartial:'تعذَّر إكمال بعض عمليات البحث في الدليل؛ قد تكون النتائج غير مكتملة.',podSearchInvalid:'أدخِل اسم برنامج أو حلقة (من حرفين إلى 200 حرف)، وليس رابطًا.',podSearchShow:'برنامج',podSearchEpisode:'حلقة',podSearchPublisherHint:'ناشر مرشَّح من الدليل',podSearchPublisherUnknown:'لم يُحدَّد الناشر',podSearchDateUnknown:'لم يُحدَّد التاريخ',podSearchProvider:'الدليل',podSearchUnverified:'لم يُتحقَّق من الإدراج في Everand',podSearchVerified:'رُصِد الإدراج العامّ في Everand',podSearchChoose:'تحميل الحلقات',podSearchChooseOne:'تحميل الحلقة',podSearchChecking:'جارٍ التحقُّق من RSS…',podSearchOpenSource:'فتح سجلّ الدليل',podSearchBack:'العودة إلى نتائج البحث',podSearchIdentityPermission:'أؤكِّد أنَّ عنوان المُرشَّح والناشر وتاريخ الحلقة (إن ظهر) تُطابق البودكاست المطلوب. يُفحَص موجز الناشر العامّ، ولم يُتحقَّق بصورة مستقلّة من الإدراج في فهرس Everand.',podSearchIdentityPermissionVerified:'أؤكِّد أنَّ العنوان والناشر وتاريخ الحلقة (إن ظهر) تُطابق البودكاست المطلوب، وأنّني راجعت موجز الناشر العامّ المعروض.',podSearchBadResponse:'استجابة البحث غير صالحة. أعِد المحاولة.',podSearchBadPreview:'استجابة معاينة البودكاست غير صالحة. أعِد المحاولة.'
});
Object.assign(en,{
podSearchSourceLabel:'Search source',podSearchSourceAuto:'Automatic (Everand + directory)',podSearchSourceEverand:'Everand catalogue only',podSearchSourceDirectory:'Public directory only',podSearchVisible:'Allow visible anonymous browser',podSearchVisibleHint:'A temporary signed-out browser window may open. Your own browser profile is not used.',
podSearchHint:'Search by name without entering a URL. Public catalogue listings do not confirm free downloads; select a result to check for eligible public publisher RSS audio.',
podSearchPage:'Page',podSearchPageResults:'results on this page',podSearchCatalogueTotal:'reported Everand catalogue results (availability unchecked)',podSearchNoResults:'No matching results on this page. Try a different name or show title.',
podSearchIncompleteEmpty:'No results returned; some sources were unavailable. Try again or choose another source.',podSearchUnavailable:'Everand public search could not be read. This does not establish that the catalogue has no matches.',podSearchDirectoryMode:'Independent public directory results; Everand membership is not verified.',podSearchDirectoryFallback:'Showing independent public directory candidates; Everand membership is not verified.',podSearchPartial:'Some sources were unavailable or limited; coverage is incomplete.',
podSearchCatalogueEmpty:'No matching catalogue listings were observed on this page.',podSearchCatalogueFound:'Public Everand catalogue listings observed.',podSearchCatalogueCount:'public Everand listings shown',podSearchCatalogueOtherKind:'The public catalogue page loaded; no listings of the selected type were shown.',podSearchDirectoryCount:'independent directory candidates shown',podSearchListingUnverified:'Everand listing not verified · RSS availability unchecked',podSearchListingObserved:'Public Everand listing observed · RSS availability unchecked',
podSearchProvider:'Source',podSearchOpenSource:'Open source record',podSearchChoose:'Check RSS / load episodes',podSearchChooseOne:'Check RSS / load episode',podRssAvailability:'Eligible public RSS audio found. Review the recordings and confirm permission before downloading.',
podSearchBrowserMissing:'No supported browser was found.',podSearchBrowserTimedOut:'The anonymous browser timed out.',podSearchBrowserBlocked:'The public browser page is blocked or requires interaction.',podSearchBrowserFailed:'The anonymous browser could not load public search.',
podSearchMaxPage:'Search is limited to 1,000 pages per query.',podSearchJump:'Go to page',podSearchGo:'Go',podSearchInvalidPage:'Enter a valid page number (1–1,000).'
});
Object.assign(ar,{
podSearchSourceLabel:'مصدر البحث',podSearchSourceAuto:'تلقائيّ (Everand والدليل)',podSearchSourceEverand:'فهرس Everand فقط',podSearchSourceDirectory:'الدليل العامّ فقط',podSearchVisible:'السماح بمتصفّح مرئيّ دون تسجيل دخول',podSearchVisibleHint:'قد تُفتح نافذة متصفّح مؤقّتة دون تسجيل دخول، ولا يُستخدَم ملفّ تعريف متصفّحك الشخصيّ.',
podSearchHint:'ابحث بالاسم دون إدخال رابط. لا يعني الإدراج في الفهرس العامّ إتاحة التنزيل مجّانًا؛ اختر نتيجةً للتحقّق من التسجيلات المؤهَّلة في موجز RSS العامّ للناشر.',
podSearchPage:'صفحة',podSearchPageResults:'نتيجة في هذه الصفحة',podSearchCatalogueTotal:'نتيجة في فهرس Everand بحسب العدد المُعلَن (لم تُفحَص إتاحة التنزيل)',podSearchNoResults:'لا توجد نتائج مطابقة في هذه الصفحة. جرِّب اسمًا آخر أو عنوان البرنامج.',
podSearchIncompleteEmpty:'لم تظهر نتائج، وتعذّر الوصول إلى بعض المصادر. أعِد المحاولة أو اختر مصدرًا آخر.',podSearchUnavailable:'تعذَّرت قراءة البحث العامّ في Everand، وهذا لا يعني عدم وجود نتائج مطابقة في الفهرس.',podSearchDirectoryMode:'نتائج من دليل عامّ مستقلّ؛ لم يُتحقَّق من إدراجها في Everand.',podSearchDirectoryFallback:'تُعرَض مُرشَّحات من دليل عامّ مستقلّ؛ لم يُتحقَّق من إدراجها في Everand.',podSearchPartial:'تعذَّر الوصول إلى بعض المصادر أو كانت محدودة؛ التغطية غير مكتملة.',
podSearchCatalogueEmpty:'لم يُرصَد إدراج مطابِق في الفهرس في هذه الصفحة.',podSearchCatalogueFound:'رُصِدت نتائج في فهرس Everand العامّ.',podSearchCatalogueCount:'إدراجًا عامًّا معروضًا من Everand',podSearchCatalogueOtherKind:'تَمّ تحميل صفحة الفهرس العامّة، ولم تظهر إدراجات من النوع المُحدَّد.',podSearchDirectoryCount:'مُرشَّحًا معروضًا من دليل مستقلّ',podSearchListingUnverified:'لم يُتحقَّق من الإدراج في Everand · لم تُفحَص إتاحة RSS',podSearchListingObserved:'رُصِد الإدراج العامّ في Everand · لم تُفحَص إتاحة RSS',
podSearchProvider:'المصدر',podSearchOpenSource:'فتح سجلّ المصدر',podSearchChoose:'التحقّق من RSS وتحميل الحلقات',podSearchChooseOne:'التحقّق من RSS وتحميل الحلقة',podRssAvailability:'عُثر على تسجيلات مؤهَّلة في موجز RSS العامّ. راجعها وأكِّد إذن التنزيل قبل البدء.',
podSearchBrowserMissing:'لم يُعثَر على متصفّح مدعوم.',podSearchBrowserTimedOut:'انتهت مهلة المتصفّح المؤقّت.',podSearchBrowserBlocked:'حُجبت صفحة البحث العامّة أو تتطلّب تفاعُلًا.',podSearchBrowserFailed:'تعذَّر على المتصفّح المؤقّت تحميل البحث العامّ.',
podSearchMaxPage:'يقتصر البحث على 1,000 صفحة لكلّ استعلام.',podSearchJump:'الانتقال إلى صفحة',podSearchGo:'انتقال',podSearchInvalidPage:'أدخِل رقم صفحة صالحًا (من 1 إلى 1,000).'
});
$$('[data-t]').forEach(el=>{if(!en[el.dataset.t])en[el.dataset.t]=el.textContent.trim()});
let state={jobs:[],settings:{language:'en',theme:'light',folder:'',globalPaused:false},samples:[],logs:[],speed:0},token='',lang='en',filter={kind:'status',value:'all'},selected=new Set(),tab='general',mode='url',lastState='',toastTimer,polling=false;
let queuePage=0;const QUEUE_PAGE_SIZE=200;
let podData=null,podSelection=new Set(),podPage=0,podGeneration=0,podLoading=false,podAdding=false,pickedImages=[],imageAdding=false;
Object.assign(en,{podSearchSourceBrowser:'Ordinary browser (extension)',podHandoffInstructions:'Install the bundled unpacked extension once using chrome://extensions or edge://extensions (Developer mode → Load unpacked). Open the search below in a signed-out ordinary browser, click the extension, paste the code and send the visible results. Only public titles/links are transferred; no account or private data. If Everand shows a challenge, stop.',podHandoffFolder:'Extension folder (Load unpacked)',podHandoffCode:'One-use pairing code (5 minutes)',podHandoffCopy:'Copy',podHandoffOpen:'Open public Everand search',podHandoffWaiting:'Waiting for the visible browser results…',podHandoffExpired:'Pairing expired. Start a new browser search.',podHandoffCopied:'Copied. Paste into the extension or folder picker.',podHandoffCopyManual:'Select and copy the field manually.',podHandoffSource:'User-transferred public Everand browser listing(s); independent RSS verification required.',podHandoffListing:'User-transferred public browser listing · RSS availability unchecked'});
Object.assign(ar,{podSearchSourceBrowser:'المتصفّح العاديّ (إضافة)',podHandoffInstructions:'ثبّت الإضافة المُرفقة مرّةً واحدةً عبر chrome://extensions أو edge://extensions (وضع المطوّر ← تحميل الإضافة غير المضغوطة). افتح البحث أدناه في متصفّح عاديّ دون تسجيل دخول، ثم اضغط الإضافة وألصق الرمز وأرسل النتائج الظاهرة. تُنقَل العناوين والروابط العامّة فقط، دون حساب أو بيانات خاصّة. إذا ظهر اختبار الوصول في Everand فتوقّف.',podHandoffFolder:'مجلّد الإضافة (تحميل غير مضغوط)',podHandoffCode:'رمز ربط للاستخدام مرّةً واحدةً (5 دقائق)',podHandoffCopy:'نسخ',podHandoffOpen:'فتح البحث العامّ في Everand',podHandoffWaiting:'بانتظار نتائج المتصفّح الظاهرة…',podHandoffExpired:'انتهت صلاحيّة رمز الربط. ابدأ بحثًا جديدًا بالمتصفّح.',podHandoffCopied:'تَمّ النسخ. ألصق النصّ في الإضافة أو مُنتقي المجلّد.',podHandoffCopyManual:'حدِّد النصّ وانسخه يدويًّا.',podHandoffSource:'نتائج Everand العامّة المنقولة من متصفّح المستخدم؛ يلزم التحقّق المستقلّ من RSS.',podHandoffListing:'إدراج عامّ من متصفّح المستخدم · لم تُفحَص إتاحة RSS'});
Object.assign(en,{addConsentHint:'Adding files confirms you have permission to download and convert them.',clipboardFound:'Public links detected on the clipboard. Review them before adding.',clipboardEmpty:'No valid HTTPS links found on the clipboard.',clipboardManual:'Use Ctrl+V to paste links manually.',editTransfer:'Edit transfer…',editDesc:'Change the queued transfer or its display information.',editSavedUnaffected:'Saved files are not renamed, moved or deleted.',editMetadataOnly:'Only the name and category can be changed because files have already been saved or the transfer is completed.',editPausedChanges:'Changing the source, save folder or formats resets this transfer to Paused. Resume it manually when ready.',editSourceLocked:'This source cannot be changed.',editPermission:'I have permission to download or convert using these updated settings.',editSave:'Save changes',editSaved:'Transfer updated.',editPausePrompt:'Pause this active transfer before editing it?',editWaitPaused:'Wait until the transfer has paused or stopped, then edit it.',editMissing:'This transfer no longer exists.',editActionMenu:'Transfer actions'});
Object.assign(ar,{addConsentHint:'بإضافة الملفّات، تُقرّ بأنّ لديك الإذن بتنزيلها وتحويلها.',clipboardFound:'عُثِر على روابط عامّة في الحافظة. راجعها قبل الإضافة.',clipboardEmpty:'لم يُعثَر على روابط HTTPS صالحة في الحافظة.',clipboardManual:'استخدم Ctrl+V للصق الروابط يدويًّا.',editTransfer:'تعديل التنزيل…',editDesc:'عدِّل بيانات التنزيل أو معلومات عرضه في الطابور.',editSavedUnaffected:'لن يُعاد تسمية الملفّات المحفوظة أو نقلها أو حذفها.',editMetadataOnly:'يمكن تعديل الاسم والتصنيف فقط؛ لأنّ التنزيل اكتمل أو توجد ملفّات محفوظة.',editPausedChanges:'عند تغيير المصدر أو مجلّد الحفظ أو الصِّيَغ، يُعاد التنزيل إلى حالة الإيقاف المؤقّت. استأنفه يدويًّا عند الجاهزيّة.',editSourceLocked:'لا يمكن تغيير هذا المصدر.',editPermission:'أؤكِّد أنّ لديّ الحقَّ في التنزيل أو التحويل وفق هذه الإعدادات المُحدَّثة.',editSave:'حفظ التغييرات',editSaved:'تمّ تعديل التنزيل.',editPausePrompt:'هل تريد إيقاف هذا التنزيل النشِط مؤقّتًا قبل تعديله؟',editWaitPaused:'انتظر توقّف التنزيل أو إيقافه مؤقّتًا، ثمّ عدِّله.',editMissing:'لم يعُد هذا التنزيل موجودًا.',editActionMenu:'إجراءات التنزيل'});
let addGeneration=0,addLinkRevision=0,clipboardManualBusy=false,editingJob=null,editingBusy=false,editingOpening=false,contextJobId=null;
let podHandoffToken=null;
let podSearchData=null,podSearchGeneration=0,podSearchLoading=false,podSearchSelectedIndex=null,podPreviewSource='',podPreviewEverandObserved=false;
const t=key=> (lang==='ar'?ar[key]:en[key])||key;
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ACTIVE=new Set(['Resolving','Downloading','Converting','Pausing','Cancelling']);const BAD=new Set(['Failed','Unavailable','Partial']);
const bytes=n=>!n?'0 B':n>=1048576?`${(n/1048576).toFixed(1)} MB`:n>=1024?`${(n/1024).toFixed(1)} KB`:`${n} B`;
const speed=n=>bytes(n)+'/s';const date=n=>n?new Date(n*1000).toLocaleString(lang==='ar'?'ar-SA':'en-GB',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}):'—';
const eta=j=>j.speed&&j.total&&j.bytes<j.total?Math.ceil((j.total-j.bytes)/j.speed)+' s':'—';
const labelCat=v=>v==='Uncategorized'?t('uncategorized'):v==='Local samples'?t('localSample'):v==='Podcasts'?t('podcasts'):v==='Image pages'?t('imagePages'):v==='Image snapshots'||v==='Local images'?t('localImages'):v;
const options=[['all','≡'],['active','↓'],['queued','◷'],['paused','Ⅱ'],['completed','✓'],['failed','!'],['cancelled','×']];
function byStatus(j,key){return key==='all'||(key==='active'?ACTIVE.has(j.status):key==='queued'?j.status==='Queued':key==='paused'?j.status==='Paused':key==='completed'?j.status==='Completed':key==='failed'?BAD.has(j.status):key==='cancelled'?j.status==='Cancelled':false)}
function toast(message){const el=$('#toast');el.textContent=message;el.classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>el.classList.remove('show'),4200)}
async function api(path,data,raw=false){const opts=data===undefined?{}:{method:'POST',headers:{'X-FSD-Token':token,...(raw?raw:{'Content-Type':'application/json'})},body:raw?data:JSON.stringify(data)};const r=await fetch(path,opts);const j=await r.json();if(!r.ok)throw Error(j.error||r.statusText);return j}
function applyLanguage(){const previousLang=lang;lang=state.settings.language||'en';document.documentElement.lang=lang;document.documentElement.dir=lang==='ar'?'rtl':'ltr';document.body.classList.toggle('dark',state.settings.theme==='dark');$$('[data-t]').forEach(el=>el.textContent=t(el.dataset.t));$$('.category-combo-toggle').forEach(el=>{el.setAttribute('aria-label',t('showCategories'));el.title=t('showCategories')});$$('.category-combo-options').forEach(el=>el.setAttribute('aria-label',t('categories')));$('#lang').textContent=lang==='ar'?'English':'عربي';$('#search').placeholder=t('search');$('#addTitle').textContent=t(mode==='url'?'add':'import');$('#podFilter').placeholder=t('podFilter');$('#podcastSearchQuery').placeholder=t('podSearchPlaceholder');$('#podcastSearchKind').setAttribute('aria-label',t('podSearchKindLabel'));$('#podcastSearchSource').setAttribute('aria-label',t('podSearchSourceLabel'));$('#podcastSearchResults').setAttribute('aria-label',t('podSearchResultsLabel'));if($('#podcastDialog').open)syncPodcastControls();$('#selectAll').setAttribute('aria-label',t('queueSelectionAll'));$('#selectAll').title=t('queueSelectionAll');$('#jobContextMenu').setAttribute('aria-label',t('editActionMenu'));if(previousLang!==lang){if($('#podcastDialog').open){renderPodcastSearchResults();renderPodEpisodes()}if($('#imageDialog').open)renderImages()}}
function nav(){let navItem=(kind,key,label,icon,count)=>`<button class="nav-item ${filter.kind===kind&&filter.value===key?'active':''}" data-kind="${kind}" data-key="${esc(key)}"><span class="nav-icon">${icon}</span><span>${esc(label)}</span><span class="count">${count}</span></button>`;$('#statusNav').innerHTML=options.map(([k,ic])=>navItem('status',k,t(k),ic,state.jobs.filter(j=>byStatus(j,k)).length)).join('');$('#formatNav').innerHTML=['pdf','docx','txt','mp3'].map(k=>navItem('format',k,k.toUpperCase(),'▤',state.jobs.filter(j=>j.formats.includes(k)).length)).join('');const cats=[...new Set(['Uncategorized',...state.jobs.map(x=>x.category)])];$('#categoryNav').innerHTML=cats.map(k=>navItem('category',k,labelCat(k),'▱',state.jobs.filter(j=>j.category===k).length)).join('')}
function visible(){const q=$('#search').value.trim().toLowerCase(), sort=$('#sort').value;let jobs=state.jobs.filter(j=>(filter.kind==='status'?byStatus(j,filter.value):filter.kind==='format'?j.formats.includes(filter.value):j.category===filter.value)&&(!q||[j.title,j.source,j.category,j.status].some(v=>String(v).toLowerCase().includes(q))));jobs.sort((a,b)=>sort==='name'?a.title.localeCompare(b.title):sort==='progress'?(b.progress||0)-(a.progress||0):sort==='size'?b.total-a.total:sort==='newest'?b.added-a.added:b.priority-a.priority||a.added-b.added);return jobs}
function render(){applyLanguage();const ids=new Set(state.jobs.map(j=>j.id));selected=new Set([...selected].filter(x=>ids.has(x)));nav();const jobs=visible(),queuePages=Math.max(1,Math.ceil(jobs.length/QUEUE_PAGE_SIZE));queuePage=Math.min(queuePage,queuePages-1);const queueSlice=jobs.slice(queuePage*QUEUE_PAGE_SIZE,(queuePage+1)*QUEUE_PAGE_SIZE);$('#queuePager').hidden=queuePages===1;$('#queuePageLabel').textContent=(queuePage+1)+' / '+queuePages;$('#queuePrev').disabled=queuePage===0;$('#queueNext').disabled=queuePage+1>=queuePages;$('#viewTitle').textContent=filter.kind==='status'?t(filter.value):filter.kind==='format'?filter.value.toUpperCase():labelCat(filter.value);$('#viewSub').textContent=`${jobs.length} ${t('items')}`;$('#activeMetric').textContent=state.jobs.filter(j=>ACTIVE.has(j.status)).length;$('#completeMetric').textContent=state.jobs.filter(j=>j.status==='Completed').length;$('#speedMetric').textContent=speed(state.speed);$('#footerSpeed').textContent=speed(state.speed);$('#footerCount').textContent=`${state.jobs.length} ${t('items')}`;$('#queueState').textContent=t(state.settings.globalPaused?'stopped':'running');$('#rows').innerHTML=queueSlice.map(j=>`<tr data-id="${j.id}" tabindex="0" class="${selected.has(j.id)?'selected':''}"><td><input class="rowcheck" type="checkbox" aria-label="Select ${esc(j.title)}" ${selected.has(j.id)?'checked':''}></td><td class="name-cell" title="${esc(j.title)}"><div class="doc-title"><span class="doc-mark">${esc(j.formats[0].toUpperCase())}</span><span dir="auto">${esc(j.title)}</span></div></td><td>${esc(j.formats.map(f=>f.toUpperCase()).join(' / '))}</td><td>${j.total?bytes(j.total):'—'}</td><td><div class="progress-cell"><div class="track ${j.status==='Completed'?'done':''} ${j.progress===null?'unknown':''}"><span style="width:${Math.max(0,Math.min(100,j.progress??35))}%"></span></div><small>${j.progress===null?'…':(j.progress||0)+'%'}</small></div></td><td title="${esc(j.message)}"><span class="status-badge ${esc(j.status)}">${esc(t(j.status))}</span></td><td>${j.speed?speed(j.speed):'—'}</td><td>${eta(j)}</td><td>${j.priority>0?'+'+j.priority:j.priority}</td><td title="${esc(j.category)}">${esc(labelCat(j.category))}</td><td>${date(j.added)}</td></tr>`).join('');$('#empty').hidden=jobs.length!==0;$('#empty strong').textContent=t(state.jobs.length?'nothing':'emptyTitle');$('#empty p').hidden=!!state.jobs.length;updateSelection(jobs)}
function updateSelection(jobs=visible()){for(const row of $$('#rows tr[data-id]')){const isSelected=selected.has(row.dataset.id);row.classList.toggle('selected',isSelected);row.querySelector('.rowcheck').checked=isSelected;row.setAttribute('aria-selected',String(isSelected))}$('#selectedCount').textContent=`${selected.size} ${t('selected')}`;$('#selectAll').checked=jobs.length>0&&jobs.every(j=>selected.has(j.id));$('#selectAll').indeterminate=jobs.some(j=>selected.has(j.id))&&!$('#selectAll').checked;$$('[data-action]').forEach(b=>b.disabled=!selected.size);renderDetails()}
function localizedMessage(message){if(lang!=='ar')return message;const messages={
'Enter a podcast or episode name (2–200 characters), not a URL.':ar.podSearchInvalid,
'Pause the transfer before editing and wait until it stops.':ar.editWaitPaused,
'Source, folder and formats cannot change after an output is saved.':ar.editMetadataOnly,
'This source link is read-only.':ar.editSourceLocked,
'Confirm permission to apply these transfer changes.':ar.editPermission,
'Transfer not found.':ar.editMissing,
'Enter a valid non-empty file title.':'أدخِل عنوانًا غير فارغٍ وصالحًا للملفّ.',
'Enter a category of up to 45 characters.':'أدخِل تصنيفًا لا يتجاوز 45 حرفًا.',
'Choose valid output formats.':ar.chooseFormat,
'Choose all, show, or episode search.':'اختر البحث عن الكلّ أو البرامج أو الحلقات.',
'Browser did not expose its isolated local page.':'لم يفتح المتصفّح صفحته المحليّة المعزولة.',
'Public search navigation did not load.':'تعذّر تحميل صفحة البحث العامّ.',
'Installed browser could not finish the public search.':'لم يستطع المتصفّح المُثبَّت إكمال البحث العامّ.',
'Public search browser is busy. Try again.':'متصفّح البحث العامّ مشغول. أعِد المحاولة.',
'No installed Chromium, Chrome or Edge browser was found.':'لم يُعثَر على متصفّح Chromium أو Chrome أو Edge مُثبَّت.',
'Public search browser could not be started before the time limit.':'تعذّر بدء متصفّح البحث العامّ خلال المهلة المحدَّدة.',
'Public page did not expose readable result cards before the time limit.':'لم تُظهِر الصفحة العامّة نتائج قابلة للقراءة خلال المهلة المحدَّدة.',

'No public podcast directory was available. Try again later.':'تعذّر الوصول إلى دليل البودكاست العامّ. أعِد المحاولة لاحقًا.',
'Podcast directory publisher does not match the selected feed.':'ناشر الدليل لا يطابق ناشر الموجز المُحدَّد.',
'The selected directory result does not match the publisher RSS title or publisher.':'نتيجة الدليل المُحدَّدة لا تطابق عنوان موجز RSS أو ناشره.',
'The selected episode does not match exactly one public RSS title and release date.':'لا تطابق الحلقة المُحدَّدة عنوانًا وتاريخ إصدار فريدَين في موجز RSS العامّ.',
'The selected episode is not an eligible public spoken-word MP3 enclosure.':'الحلقة المُحدَّدة ليست مرفق MP3 كلاميًّا عامًّا ومؤهَّلًا للتنزيل.',
'Podcast search expired. Search again.':'انتهت صلاحيّة نتائج البحث. أعِد البحث.',
'Invalid podcast search selection.':'اختيار نتيجة البحث غير صالح.',
'Public directory and publisher RSS title/publisher matched. Everand catalogue membership is not independently verified. Explicitly confirm the candidate identity before downloading.':'تطابق العنوان والناشر في الدليل العامّ وموجز RSS. لم يُتحقَّق بصورة مستقلّة من الإدراج في فهرس Everand. أكِّد هويّة المُرشَّح صراحةً قبل التنزيل.',
'Public directory and publisher RSS title/publisher and exact episode title/date matched. Everand catalogue membership is not independently verified. Explicitly confirm the candidate identity before downloading.':'تطابق العنوان والناشر وعنوان الحلقة وتاريخها في الدليل العامّ وموجز RSS. لم يُتحقَّق بصورة مستقلّة من الإدراج في فهرس Everand. أكِّد هويّة المُرشَّح صراحةً قبل التنزيل.',
'Confirm that these are authorized public spoken-word podcast downloads.':'أكِّد أنَّ هذه تنزيلات كلاميّة عامّة ومسموح بها.',
'Select 1–100 podcast episodes.':'حدِّد من حلقة واحدة إلى 100 حلقة.',
'Choose all episodes or selected episodes, not both.':'اختر جميع الحلقات أو الحلقات المُحدَّدة، وليس كليهما.',
'Invalid podcast identity confirmation.':'تأكيد هويّة البودكاست غير صالح.',
'Confirm the displayed podcast candidate identity before adding episodes.':'أكِّد هويّة مُرشَّح البودكاست المعروض قبل إضافة الحلقات.',
'Queue history capacity is 20,000; remove old records.':'سعة سجلّ الطابور 20,000 مهمّة؛ احذف بعض السجلّات القديمة.',
'Podcast feed exceeds the 10,000-episode limit.':'تجاوز موجز البودكاست الحدّ الأقصى البالغ 10,000 حلقة.',
'No eligible public spoken-word MP3 enclosures are available.':'لا توجد تسجيلات كلاميّة عامّة مؤهَّلة متاحة بصيغة MP3.',
'Episode is not eligible for public spoken-word downloads.':'الحلقة غير مؤهَّلة لتنزيل التسجيلات الكلاميّة العامّة.',
'RSS preview expired. Refresh it before adding episodes.':'انتهت صلاحيّة معاينة الموجز. أعِد تحميل الحلقات قبل إضافتها.',
'Invalid episode selection.':'تحديد الحلقات غير صالح.',
'No verified public publisher feed is mapped to this Everand link. Paste its official podcast RSS URL.':'لا يوجد موجز ناشر عامّ مُتحقَّق منه لهذا الرابط في Everand. ألصِق رابط RSS الرسميّ للبودكاست.',
'The source is not valid RSS.':'المصدر ليس موجز RSS صالحًا.',
'Use an official RSS 2.0 podcast feed.':'استخدم موجز RSS 2.0 رسميًّا للبودكاست.',
'No publicly declared MP3 enclosures are available in this feed.':'لا توجد ملفّات MP3 مرفقة ومتاحة علنًا في هذا الموجز.',
'The requested May 12, 2024 Sunday Pick is not identifiable in this public RSS feed. No substitute will be downloaded.':'لم يمكن تحديد الحلقة المطلوبة بتاريخ 12 مايو 2024 في موجز RSS العامّ. لن تُنزَّل حلقة بديلة.',
'Everand episode ID not independently verified; exact public title/date required.':'لم يُتحقَّق من معرّف حلقة Everand بصورة مستقلّة؛ يلزم تطابق العنوان العامّ والتاريخ.',
'Enclosure did not return a public MP3.':'لم يُرجِع المرفق ملفّ MP3 عامًّا.',
'Enclosure did not return a valid MP3.':'لم يُرجِع المرفق ملفّ MP3 صالحًا.',
'Confirm that you own or have permission to use these images.':'أكِّد ملكيّة هذه الصور أو الحقّ في استخدامها.',
'Select 1–50 PNG/JPEG images.':'حدِّد من صورة واحدة إلى 50 صورة PNG أو JPEG.',
'Image inputs exceed 50 MB.':'إجماليّ حجم الصور يتجاوز 50 MB.',
'Only PNG, JPG and JPEG images are supported.':'يُدعَم فقط PNG وJPG وJPEG.',
'Image pixel limit exceeded.':'تجاوزت الصور الحدّ الأقصى للأبعاد أو عدد وحدات البكسل.',
'Invalid, damaged or excessively large image.':'صورة غير صالحة، أو تالفة، أو كبيرة جدًّا.',
'Identifier from the link is unconfirmed. Review the official record before downloading.':'معرّف الرابط وحده غير مؤكَّد؛ راجع السجلّ الرسميّ قبل التنزيل.',
'Confirmed record title changed. No files saved.':'تغيّر عنوان السجلّ المُؤكَّد. لم تُحفَظ ملفّات.',
'Search completed; document identity not confirmed. No files saved.':'اكتمل البحث، لكن لم تثبت هويّة المستند. لم تُحفَظ ملفّات.',
'Search incomplete or identity not confirmed. No files saved.':'البحث غير مكتمل أو لم تثبت الهويّة. لم تُحفَظ ملفّات.',
'Insufficient document identity for automatic search. No files saved.':'بيانات المستند لا تكفي للبحث التلقائيّ. لم تُحفَظ ملفّات.',
'PDF identity check failed (identifier, title, or author).':'تعذّر التحقُّق من معرّف PDF أو عنوانه أو مؤلِّفه.',
'No verified official edition for this Scribd document. No files queued.':'لا توجد طبعة رسميّة مُتحقَّق منها لهذا المستند. لم تُضَف أيّ ملفّات.',
'Official edition changed or could not be verified. No new files saved.':'تغيّرت الطبعة الرسميّة أو تعذّر التحقُّق منها. لم تُحفَظ ملفّات جديدة.',
'Scribd shows a download control, but no direct anonymous file link. Open the source to use its official download option.':'تُظهر Scribd زرّ تنزيل، لكنّها لا تعرض رابط ملف مباشر دون حساب. افتح المصدر لاستخدام خيار التنزيل الرسميّ.',
'Scribd did not offer a public anonymous download link. Open the source or import a permitted file.':'لم تُقدّم Scribd رابط تنزيل عامًّا دون حساب. افتح المصدر أو استورد ملفًّا مسموحًا به.',
'Scribd offered a link, but it did not return a public downloadable file. Open the source or import a permitted file.':'قدّمت Scribd رابطًا، لكنّه لم يُرجع ملفًّا عامًا قابلًا للتنزيل. افتح المصدر أو استورد ملفًّا مسموحًا به.',
'Source redirected to a restricted or non-document destination. Open the official source.':'حوّل المصدر الطلب إلى صفحة مقيّدة أو غير مخصّصة للملفّ. افتح المصدر الرسميّ.'
};return messages[message]||message}
function kv(k,v,wide=false){return `<div class="kv ${wide?'wide':''}"><b>${esc(t(k))}</b><div dir="auto" title="${esc(v)}">${esc(v||'—')}</div></div>`}
function renderDetails(){const j=state.jobs.find(j=>selected.has(j.id)),body=$('#detailBody');$$('[data-tab]').forEach(b=>{b.classList.toggle('active',b.dataset.tab===tab);b.setAttribute('aria-selected',b.dataset.tab===tab)});if(tab==='speed'){body.innerHTML=`<div class="muted">${esc(t('speedHistory'))} · ${speed(state.speed)}</div><div class="chartwrap"><canvas id="speedCanvas" aria-label="${esc(t('speedHistory'))}"></canvas></div>`;drawChart();return}
if(tab==='log'){const list=(j?j.logs:state.logs).slice().reverse();body.innerHTML=list.length?list.map(l=>`<div class="log-row"><time>${new Date(l.time*1000).toLocaleTimeString()}</time><span>${esc(j?'':l.title+' · ')}${esc(l.message)}</span></div>`).join(''):`<p class="muted">${t('noLogs')}</p>`;return}
if(!j){body.innerHTML=`<p class="muted">${t('selectTransfer')}</p>`;return}
if(tab==='files'){body.innerHTML=(j.outputs.length?j.outputs.map((o,i)=>`<div class="file-row"><span class="doc-mark">${esc(o.format.toUpperCase())}</span><span class="file-name" dir="auto" title="${esc(o.path)}">${esc(o.path.split(/[\\/]/).at(-1))}</span><span class="muted">${bytes(o.bytes)}</span><button data-open="${i}">${t('openFile')}</button></div>`).join(''):`<p class="muted">${t('noFiles')}</p>`)+Object.entries(j.formatErrors||{}).map(([f,e])=>`<p class="error">${esc(f.toUpperCase()+': '+e)}</p>`).join('')+`<button data-open="folder">${t('openFolder')}</button>`;return}
body.innerHTML=`<div class="detail-grid">${kv('name',j.title,true)}${kv('source',j.source,true)}${selectedModeDetails(j)}${officialDetails(j)}${podcastDetails(j)}${imageDetails(j)}${j.viewerEvidence?kv('acquisitionMethod',t('legacyViewer'),true)+kv('imagePages',String(j.viewerEvidence.pages)): ''}${kv('destination',j.folder,true)}${kv('status',t(j.status))}${kv('format',j.formats.map(x=>x.toUpperCase()).join(', '))}${kv('saved',`${j.outputs.length}/${j.formats.length}`)}${kv('attempt',String(j.attempt))}${kv('message',localizedMessage(j.message),true)}</div><div class="detail-actions"><button type="button" data-edit-job="${esc(j.id)}">${t('editTransfer')}</button><button data-open="folder">${t('openFolder')}</button>${j.sourceType!=='local'&&j.sourceType!=='images'?`<button data-open="source">${t('openSource')}</button>`:''}${j.official?.url?`<button data-open="official">${t('openOfficial')}</button>`:''}${j.podcast?.feed?`<button data-open="feed">${t('openFeed')}</button>`:''}${j.official?.recordUrl?`<button data-open="record">${t('openRecord')}</button>`:''}</div>${searchCandidates(j)}`}
function drawChart(){const canvas=$('#speedCanvas');if(!canvas)return;const r=canvas.getBoundingClientRect(),dpr=window.devicePixelRatio||1;canvas.width=Math.max(1,r.width*dpr);canvas.height=Math.max(1,r.height*dpr);const ctx=canvas.getContext('2d');ctx.scale(dpr,dpr);const w=r.width,h=r.height,style=getComputedStyle(document.body),accent=style.getPropertyValue('--accent').trim(),line=style.getPropertyValue('--line').trim(),muted=style.getPropertyValue('--muted').trim();const vals=state.samples.map(s=>s.speed),max=Math.max(1024,...vals),left=65,bottom=20;ctx.font='10px Segoe UI';ctx.fillStyle=muted;ctx.textAlign='right';for(let i=0;i<=4;i++){const y=(h-bottom)*i/4;ctx.strokeStyle=line;ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(w,y);ctx.stroke();ctx.fillText(speed(max*(1-i/4)),left-6,y+10)}ctx.strokeStyle=accent;ctx.lineWidth=2;ctx.beginPath();vals.forEach((v,i)=>{const x=left+(w-left)*(60-vals.length+i)/59,y=h-bottom-v/max*(h-bottom);if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y)});ctx.stroke();ctx.fillStyle=muted;ctx.textAlign='left';ctx.fillText('−30 s',left,h-3);ctx.textAlign='right';ctx.fillText('0 s',w,h-3)}
let desktopLeaseEnabled=false,desktopLeaseController=null,desktopPageHidden=false;
async function maintainDesktopLease(){
  if(!desktopLeaseEnabled||!token||desktopLeaseController||desktopPageHidden)return;
  const controller=new AbortController();desktopLeaseController=controller;
  try{
    const response=await fetch('/api/desktop-lease',{method:'POST',headers:{'Content-Type':'application/json','X-FSD-Token':token},body:'{}',signal:controller.signal});
    if(!response.ok||!response.body)throw Error('Desktop connection unavailable');
    const reader=response.body.getReader();
    while(!(await reader.read()).done){}
  }catch(e){}finally{
    if(desktopLeaseController===controller){
      desktopLeaseController=null;
      if(!desktopPageHidden)setTimeout(maintainDesktopLease,500);
    }
  }
}
// pagehide, unlike a visibility change, means navigation or window close.
// A new page (including reload/back-forward cache restoration) claims a
// lease during the server's short grace period.
window.addEventListener('pagehide',()=>{desktopPageHidden=true;desktopLeaseController?.abort();desktopLeaseController=null});
window.addEventListener('pageshow',()=>{desktopPageHidden=false;maintainDesktopLease()});
async function refresh(){if(polling)return;polling=true;try{if(!token){const session=await api('/api/session');token=session.token;desktopLeaseEnabled=session.desktopLease===true;maintainDesktopLease()}const incoming=await api('/api/state');state=incoming;$('#connection').classList.remove('off');$('#connection span').textContent=t('online');$('#engineStatus').textContent=t('ready');const sig=JSON.stringify([state.jobs,state.settings,state.speed,state.logs.length]);if(sig!==lastState){lastState=sig;render()}else if(tab==='speed')renderDetails()}catch(e){$('#connection').classList.add('off');$('#connection span').textContent=t('offline');$('#engineStatus').textContent=t('offline')}finally{polling=false}}
async function refreshAfterMutation(){while(polling)await new Promise(resolve=>setTimeout(resolve,20));await refresh()}
function editionText(o){return t('officialDifferent')+' '+t('originalPages')+': '+(o.originalPages??t('unknownPages'))+' · '+t('officialPages')+': '+(o.pages??t('unknownPages'))}
function officialDetails(j){const o=j.official;if(!o)return '';if(!o.url)return kv('officialVerified',t('searchPending'),true);const basis=o.identityBasis?kv('identityBasis',t(({identifier_from_link:'linkIdentity',public_document_metadata:'metadataIdentity',public_title_author:'titleIdentity',user_confirmed_publication:'userIdentity'})[o.identityBasis]||'pendingVerification'),true):'';return kv('officialPublisher',o.publisher,true)+kv('officialUrl',o.url,true)+kv('officialEdition',editionText(o),true)+(o.identifier?kv('identifier',o.identifier,true):'')+basis+kv('officialVerified',t(j.identityVerified?(o.identityBasis?'discovered':'verified'):'pendingVerification'),true)}
function imageDetails(j){return (['imageurls','image_auto'].includes(j.sourceType)||['legacy-public-pages','public-image-ocr'].includes(j.acquisitionMethod))?(j.acquisitionMethod==='legacy-public-pages'?kv('acquisitionMethod',t('legacyPublicPages'),true):'')+(j.expectedPages?kv('imagePages',String(j.expectedPages)):'')+(j.imageCountVerified?kv('imageCountVerified',t('yes')):'')+(j.ocrLanguage?kv('ocrLanguage',j.ocrLanguage):'')+(j.ocrEvidence?kv('ocrRecognizedPages',String(j.ocrEvidence.recognizedPages)+' / '+String(j.ocrEvidence.pages)):''):''}
function podcastDetails(j){const p=j.podcast;if(!p)return '';const media=p.mediaUrl||p.media||p.url||p.enclosure||((j.source!==p.feed)?j.source:'');return (p.publisher!=null?kv('podcastPublisher',p.publisher,true):'')+(p.feed?kv('feedUrl',p.feed,true):'')+(media?kv('mediaUrl',media,true):'')+(p.duration?kv('duration',p.duration+' '+t('seconds')):'')+(p.mappingNote?kv('mappingNote',localizedMessage(p.mappingNote),true):'')+(p.identityConfirmed===true?kv('identityBasis',t('podCandidateConfirmed'),true):'')+(p.length>0?kv('podcastLength',bytes(Number(p.length))):'')}
function searchCandidates(j){if(!j.candidates?.length)return '';return '<div class="candidate-list"><p class="muted">'+esc(t('candidateHeading'))+'</p>'+j.candidates.map((c,i)=>'<div class="file-row"><div class="file-name" dir="auto">'+esc(c.title)+' · '+esc(c.author||'')+' · '+esc(c.publisher||c.provider)+'</div><button data-open="candidate-'+i+'">'+esc(t('candidateLink'))+'</button>'+(c.canConfirm?'<button data-open="confirm-'+i+'">'+esc(t('confirmCandidate'))+'</button>':'')+'</div>').join('')+'</div>'}
function officialPreview(){const el=$('#officialPreview');el.hidden=!$('#useOfficial').checked;if(el.hidden)return;const list=state.officialSources||[], urls=$('#links').value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);const matches=urls.map(raw=>{try{const u=new URL(raw);const match=u.pathname.match(/^\/(?:doc|document|presentation)\/([0-9]+)(?:\/|$)/i);return u.protocol==='https:'&&/^(?:www\.|[a-z]{2}(?:-[a-z]{2})?\.)?scribd\.com$/i.test(u.hostname)&&match?list.find(o=>o.id===match[1]):null}catch{return null}});const show=urls.length?matches.filter(Boolean):list;el.replaceChildren();if(urls.length&&matches.some(o=>!o)){const p=document.createElement('p');p.textContent=t('officialMissing');el.append(p)}else if(!urls.length){const p=document.createElement('p');p.textContent=t('officialSelect');el.append(p)}for(const o of show){const p=document.createElement('p');p.dir='auto';const a=document.createElement('a');a.href=o.url;a.target='_blank';a.rel='noopener noreferrer';a.textContent=o.title+' — '+o.publisher;p.append(a,document.createTextNode(' · '+editionText(o)));el.append(p)}}
Object.assign(en,{acquisitionMethod:'Acquisition method',legacyPublicPages:'0.5-style public page export (generated PDF)',autoImageOcr:'Auto-discover downloadable page images + OCR',ocrLanguage:'OCR language',ocrBoth:'Arabic + English',ocrEnglish:'English',ocrArabic:'Arabic',autoImageHint:'Submit a public Scribd or SlideShare link, or a publisher HTML page index. Only explicitly offered downloadable images numbered 1 through the declared total are accepted. No restricted viewer pages.',remoteOcr:'Recognize text (OCR)',imageCountVerified:'Declared page count verified',ocrRecognizedPages:'Pages with recognized text',yes:'Yes'});
Object.assign(ar,{acquisitionMethod:'آليّة الحصول على المستند',legacyPublicPages:'تجميع الصفحات العامّة بأسلوب 0.5 (PDF مُنشأ)',autoImageOcr:'اكتشاف صور الصفحات القابلة للتنزيل تلقائيًّا + OCR',ocrLanguage:'لغة التعرّف الضوئيّ',ocrBoth:'العربيّة والإنجليزيّة',ocrEnglish:'الإنجليزيّة',ocrArabic:'العربيّة',autoImageHint:'أضِف رابط Scribd أو SlideShare العامّ، أو فهرس صفحات HTML من الناشر. تُقبَل الصور المُعلَنة للتنزيل فقط، والمُرقّمة من 1 إلى العدد المُعلَن. لا تُستخدم صفحات العرض المُقيَّدة.',remoteOcr:'التعرّف الضوئيّ على النصّ (OCR)',imageCountVerified:'العدد المُعلَن للصفحات مؤكَّد',ocrRecognizedPages:'صفحات تعرَّف OCR على نصّها',yes:'نعم'});
function imageAutoControls(){const enabled=$('#autoImageOcr').checked;$('#autoImageOptions').hidden=!enabled;$('#autoOcrLanguage').disabled=!enabled}
$('#autoImageOcr').onchange=imageAutoControls;
$('#useOfficial').onchange=officialPreview;
$('#legacyViewer').onchange=()=>{};
$('#links').addEventListener('input',officialPreview);
function clipboardLinks(values){if(!Array.isArray(values))return [];const links=[];for(const raw of values.slice(0,100)){if(typeof raw!=='string'||raw.length>2048||/[^\S\r\n]|[\r\n\\\x00-\x20]/.test(raw))continue;try{const url=new URL(raw);if(url.protocol!=='https:'||url.username||url.password||url.port||!url.hostname.includes('.')||url.hostname.endsWith('.')||/^\d+(?:\.\d+){3}$/.test(url.hostname))continue;url.hash='';if(!links.includes(url.href))links.push(url.href)}catch{}}return links}
function clipboardTextLinks(text){return clipboardLinks(typeof text==='string'?Array.from(text.slice(0,262144).matchAll(/https:\/\/[^\s<>"']+/gi),m=>m[0].replace(/[.,;!?\])}]+$/g,'')):[])}
function showClipboardNote(key){const note=$('#clipboardNote');note.hidden=!key;note.textContent=key?t(key):''}
async function detectClipboard(generation,revision){try{const result=await api('/api/clipboard-links',{});const links=clipboardLinks(result.links);if(!links.length||generation!==addGeneration||revision!==addLinkRevision||!$('#addDialog').open||mode!=='url'||$('#links').value.trim())return;$('#links').value=links.join('\n');clipboardPending=clipboardPending.filter(item=>item.kind!=='document'||!links.includes(item.url));showClipboardNote('clipboardFound');officialPreview()}catch{/* Native clipboard is optional; no permission prompt is opened automatically. */}}
async function manualClipboard(){if(clipboardManualBusy)return;const generation=addGeneration,revision=++addLinkRevision;clipboardManualBusy=true;try{let links=[];try{links=clipboardLinks((await api('/api/clipboard-links',{})).links)}catch{}if(generation!==addGeneration||revision!==addLinkRevision||!$('#addDialog').open||mode!=='url')return;if(!links.length&&navigator.clipboard?.readText){try{links=clipboardTextLinks(await navigator.clipboard.readText())}catch{if(generation===addGeneration&&$('#addDialog').open)toast(t('clipboardManual'));return}}if(generation!==addGeneration||revision!==addLinkRevision||!$('#addDialog').open||mode!=='url')return;if(!links.length){showClipboardNote('clipboardEmpty');return}$('#links').value=links.join('\n');clipboardPending=clipboardPending.filter(item=>item.kind!=='document'||!links.includes(item.url));showClipboardNote('clipboardFound');officialPreview()}finally{clipboardManualBusy=false}}
function showAdd(which='url',automatic=false){if($('#addDialog').open)return;const generation=++addGeneration;addLinkRevision=0;mode=which;$('#urlArea').hidden=which!=='url';$('#importArea').hidden=which!=='local';$('#addTitle').textContent=t(which==='url'?'add':'import');$('#jobFolder').value=state.settings.folder;$('#addError').textContent='';$('#useOfficial').checked=false;$('#autoImageOcr').checked=false;$('#legacyViewer').checked=false;imageAutoControls();$('#officialChoice').hidden=which!=='url';showClipboardNote('');officialPreview();$('#addPaused').checked=false;$('#addDialog').showModal();if(which==='url'){$('#links').focus();if(!automatic&&!$('#links').value.trim())detectClipboard(generation,addLinkRevision)}}



Object.assign(en,{clipboardMonitor:'Automatically open Add when supported links are copied',clipboardMonitorHint:'Windows only; while the application window is open. No download starts until you confirm.',clipboardAutoFound:'Copied links detected automatically. Review before adding.'});
Object.assign(ar,{clipboardMonitor:'فتح نافذة الإضافة تلقائيًّا عند نسخ روابط مدعومة',clipboardMonitorHint:'في ويندوز ما دامت نافذة البرنامج مفتوحة. لا يبدأ التنزيل دون تأكيدك.',clipboardAutoFound:'اكتُشفت روابط منسوخة تلقائيًّا. راجعها قبل الإضافة.'});
let clipboardCursor=null,clipboardPending=[],clipboardSignature='',clipboardAutoDraft='',clipboardWatchRunning=false,clipboardEpoch=0;
function processClipboardPending(){
  if(!state.settings.clipboardMonitor||!clipboardPending.length||$('dialog[open]')||editingOpening||editingBusy||$('#submitAdd').disabled)return;
  closeJobMenu();
  // Preserve a closed manually edited draft. Replace only an untouched
  // automatic draft; otherwise append without losing any manually typed line.
  const first=clipboardPending[0];
  if(first.kind==='document'){
    let draft=$('#links').value;
    if(draft===clipboardAutoDraft)draft='';
    const lines=draft.split(/\r?\n/).filter(line=>line.trim());
    const present=new Set(lines.map(line=>line.trim()));
    const additions=[];
    while(clipboardPending[0]?.kind==='document'){
      const item=clipboardPending[0];
      if(!present.has(item.url)&&lines.length+additions.length>=100)break;
      clipboardPending.shift();
      if(!present.has(item.url)){additions.push(item.url);present.add(item.url)}
    }
    if(!additions.length&&clipboardPending[0]===first)return;
    if(!additions.length&&!lines.length)return;
    const merged=[...lines,...additions].join('\n');
    $('#links').value=merged;
    clipboardAutoDraft=draft?'':merged;
    showAdd('url',true);showClipboardNote('clipboardAutoFound');officialPreview();
  }else if(first.kind==='image'){
    const links=[];while(clipboardPending[0]?.kind==='image'&&links.length<500)links.push(clipboardPending.shift().url);showImages(links);
  }else{
    clipboardPending.shift();showPodcast();$('#podcastUrl').value=first.url;$('#podcastUrl').focus();
  }
  // Native desktop restoration is best-effort under Windows foreground
  // policies. A normal browser can always show the dialog in its own tab.
  window.focus();api('/api/clipboard-focus',{}).catch(()=>{});
}
function acceptClipboardEntries(entries){
  if(!Array.isArray(entries))return;
  const normalized=[];
  for(const item of entries.slice(0,100)){
    const url=clipboardLinks([item?.url])[0];
    if(!url||!['document','podcast','image'].includes(item.kind))continue;
    if(!normalized.some(x=>x.kind===item.kind&&x.url===url))normalized.push({kind:item.kind,url});
  }
  const signature=JSON.stringify(normalized);
  if(signature===clipboardSignature)return;
  clipboardSignature=signature;
  for(const item of normalized){
    // Do not re-open a dialog for a link already being reviewed.
    if(item.kind==='document'&&$('#addDialog').open&&mode==='url'&&$('#links').value.split(/\r?\n/).some(x=>x.trim()===item.url))continue;
    if(item.kind==='image'&&$('#imageDialog').open&&$('#imageMode').value==='remote'&&remoteImageLines().includes(item.url))continue;
    if(item.kind==='podcast'&&$('#podcastDialog').open&&$('#podcastUrl').value.trim()===item.url)continue;
    if(!clipboardPending.some(x=>x.kind===item.kind&&x.url===item.url)&&clipboardPending.length<100)clipboardPending.push(item);
  }
  processClipboardPending();
}
async function watchClipboard(){
  if(clipboardWatchRunning)return;
  clipboardWatchRunning=true;
  try{
    if(!token||state.settings.clipboardMonitor!==true){clipboardCursor=null;clipboardPending=[];clipboardSignature='';return}
    const previous=clipboardCursor,epoch=clipboardEpoch;
    const result=await api('/api/clipboard-watch',{cursor:previous});
    if(epoch!==clipboardEpoch||state.settings.clipboardMonitor!==true){clipboardCursor=null;clipboardPending=[];clipboardSignature='';return}
    if(!result.supported){clipboardCursor=null;return}
    clipboardCursor=result.cursor;
    if(previous!==null&&result.cursor!==null&&result.cursor!==previous)acceptClipboardEntries(result.entries);
    processClipboardPending();
  }catch{/* Clipboard access is optional; do not show permission prompts. */}
  finally{clipboardWatchRunning=false;setTimeout(watchClipboard,clipboardCursor===null?500:50)}
}
$$('dialog').forEach(dialog=>dialog.addEventListener('close',()=>setTimeout(processClipboardPending,0)));

// Podcast selection stays separate from the normal document form. Previewing
// only lists publisher-offered items; add sends the server's opaque ticket.
const POD_PAGE_SIZE=25, POD_SELECT_MAX=100, IMAGE_LIMIT=50, IMAGE_BYTES_MAX=50*1024*1024;
// Search hits are display-only. Only the opaque server search ticket and
// result index cross into RSS preview; raw client URLs/identity are not used.
const POD_SEARCH_MAX_PAGE=1000;
function catalogueObserved(hit){return hit.everandListed===true||hit.catalogueStatus==='public-listing-observed'||hit.everandVerified===true}
function catalogueDiagnostic(status){
  const diagnostic=String(status||'').toLowerCase().replaceAll('_','-');
  if(['no-browser','browser-unavailable','browser-not-found','missing-browser'].includes(diagnostic))return t('podSearchBrowserMissing');
  if(['timeout','timed-out','browser-timeout','render-timeout'].includes(diagnostic))return t('podSearchBrowserTimedOut');
  if(['blocked','challenge','access-blocked','login-required','interaction-required','access-denied'].includes(diagnostic))return t('podSearchBrowserBlocked');
  if(['error','browser-error','render-failed','navigation-error','failed'].includes(diagnostic))return t('podSearchBrowserFailed');
  return '';
}
function syncPodcastControls(){
  const busy=podAdding||podLoading||podSearchLoading;
  $('#podcastSearchBtn').disabled=busy;
  $('#podcastSearchBtn').textContent=t(podSearchLoading?'podSearching':'podSearchButton');
  $('#podcastSearchQuery').disabled=busy;
  $('#podcastSearchKind').disabled=busy;
  $('#podcastSearchSource').disabled=busy;
  const directoryOnly=['directory','browser'].includes($('#podcastSearchSource').value);
  $('#podcastSearchVisibleOption').hidden=directoryOnly;
  $('#podcastSearchVisible').disabled=busy||directoryOnly;
  $('#podcastSearchVisibleHint').hidden=directoryOnly||!$('#podcastSearchVisible').checked;
  $('#podcastUrl').disabled=busy;
  $('#podcastPreviewBtn').disabled=busy;
  $('#podcastPreviewBtn').textContent=t(podLoading&&podSearchSelectedIndex===null?'loadingEpisodes':'podcastPreview');
  $('#podcastSearchBack').disabled=busy;
  for(const button of $$('[data-pod-result]')){
    button.disabled=busy;
    button.textContent=t(podLoading&&Number(button.dataset.podResult)===podSearchSelectedIndex?'podSearchChecking':button.dataset.kind==='episode'?'podSearchChooseOne':'podSearchChoose');
  }
  const status=$('#podcastSearchStatus'),data=podSearchData;
  status.hidden=!podSearchLoading&&!data;
  status.title=data?.everandSearchStatus==='unavailable'&&typeof data.catalogueDetail==='string'?localizedMessage(data.catalogueDetail.slice(0,300)):'';

  const hasResults=!!data?.results.length, unavailable=data?.everandSearchStatus==='unavailable';
  const onlyDirectory=data?.source==='directory',browserHandoff=data?.everandSearchStatus==='browser-handoff';
  const observed=data?.results.filter(catalogueObserved).length??0, independent=(data?.results.length??0)-observed;
  const sourceNote=browserHandoff?t('podHandoffSource'):onlyDirectory?t('podSearchDirectoryMode'):data?.everandSearchStatus==='public-listings-observed'?(observed?observed+' '+t('podSearchCatalogueCount'):t('podSearchCatalogueOtherKind')):data?.everandSearchStatus==='empty'?t('podSearchCatalogueEmpty'):unavailable?t('podSearchUnavailable'):'';
  const noResultsKey=unavailable||data?.partial===true?'podSearchIncompleteEmpty':'podSearchNoResults';
  const catalogueTotal=Number.isSafeInteger(data?.catalogueTotal)&&data.catalogueTotal>=0?data.catalogueTotal:null;
  status.textContent=podSearchLoading?t(podHandoffToken?'podHandoffWaiting':'podSearching'):data?[
    hasResults?data.results.length+' '+t('podSearchPageResults'):t(noResultsKey),
    sourceNote,
    unavailable?catalogueDiagnostic(data.catalogueStatus):'',
    independent&&!onlyDirectory&&!browserHandoff?independent+' '+t('podSearchDirectoryCount')+'. '+t('podSearchDirectoryFallback'):'',
    catalogueTotal!==null?catalogueTotal+' '+t('podSearchCatalogueTotal'):'',
    data.partial===true?t('podSearchPartial'):''
  ].filter(Boolean).join(' · '):'';
  const page=data?.page??1,pages=Number.isSafeInteger(data?.cataloguePages)&&data.cataloguePages>0?data.cataloguePages:null;
  const pager=$('#podcastSearchPager');
  pager.hidden=!data;
  $('#podcastSearchPageLabel').textContent=data?t('podSearchPage')+' '+page+(pages?' / '+pages:''):'';
  $('#podcastSearchPrev').disabled=busy||page<=1||data?.hasPrevious!==true;
  $('#podcastSearchNext').disabled=busy||page>=POD_SEARCH_MAX_PAGE||data?.hasNext!==true;
  $('#podcastSearchNext').title=page>=POD_SEARCH_MAX_PAGE?t('podSearchMaxPage'):'';
  const jump=$('#podcastSearchJump');
  if(jump.dataset.currentPage!==String(page)){jump.value=String(page);jump.dataset.currentPage=String(page)}
  jump.disabled=busy||!data||podPreviewSource==='search';
  $('#podcastSearchGo').disabled=busy||!data;

}
function clearPodcastPreview(){
  podGeneration++;podData=null;podLoading=false;podPreviewSource='';podPreviewEverandObserved=false;podSearchSelectedIndex=null;podSelection.clear();podPage=0;
  $('#podFilter').value='';$('#podcastResults').hidden=true;$('#podcastSearchBack').hidden=true;$('#podcastError').textContent='';
  $('#podcastSubmit').disabled=true;$('#podcastSubmitAll').disabled=true;
  $('#podIdentityConfirmation').hidden=true;$('#podcastIdentityConfirmed').checked=false;$('#podcastIdentityConfirmed').required=false;
  $('#podcastAuthorized').checked=false;
  renderPodcastSearchResults();
}
function dismissPodcastHandoff(){
  const token=podHandoffToken;podHandoffToken=null;
  $('#podcastHandoffPanel').hidden=true;$('#podcastHandoffCode').value='';$('#podcastHandoffFolder').value='';$('#podcastHandoffOpen').removeAttribute('href');$('#podcastHandoffStatus').textContent='';
  if(token)api('/api/browser-handoff-cancel',{token}).catch(()=>{});
}
function clearPodcastSearch(){
  dismissPodcastHandoff();
  podSearchGeneration++;podSearchData=null;podSearchLoading=false;$('#podcastSearchJump').value='1';delete $('#podcastSearchJump').dataset.currentPage;
  $('#podcastSearchList').replaceChildren();$('#podcastSearchResults').hidden=true;$('#podcastEverandSearchLink').hidden=true;$('#podcastEverandSearchLink').removeAttribute('href');
  syncPodcastControls();
}
function resetPodcast(){
  clearPodcastSearch();clearPodcastPreview();
}
function showPodcast(){
  resetPodcast();$('#podcastUrl').value='';$('#podcastSearchQuery').value='';$('#podcastSearchKind').value='all';$('#podcastSearchSource').value='auto';$('#podcastSearchVisible').checked=false;syncPodcastControls();
  $('#podcastFolder').value=state.settings.folder;$('#podcastPaused').checked=false;
  $('#podcastDialog').showModal();$('#podcastSearchQuery').focus();
}
function setSafePublicLink(link,value){
  link.removeAttribute('href');
  try{const url=new URL(value);if(url.protocol==='https:'&&!url.username&&!url.password){link.href=url.href;return true}}catch(e){}
  return false;
}
function renderPodcastSearchResults(){
  const list=$('#podcastSearchList'),section=$('#podcastSearchResults');list.replaceChildren();
  const catalogueLink=$('#podcastEverandSearchLink');
  catalogueLink.hidden=true;catalogueLink.removeAttribute('href');
  try{
    const catalogueURL=new URL(podSearchData?.everandSearchUrl);
    if(['www.everand.com','everand.com'].includes(catalogueURL.hostname)&&catalogueURL.pathname==='/search'&&setSafePublicLink(catalogueLink,catalogueURL.href))catalogueLink.hidden=false;
  }catch(e){}
  section.hidden=!podSearchData||podPreviewSource==='search';
  list.hidden=!podSearchData?.results.length;
  if(!section.hidden)for(const hit of podSearchData.results){
    const row=document.createElement('li');row.className='pod-result';
    const body=document.createElement('div');body.className='episode-info';
    const title=document.createElement('strong');title.dir='auto';title.textContent=hit.title;
    const metadata=document.createElement('small');metadata.className='muted';metadata.dir='auto';
    const resultKind=hit.kind==='episode'?'podSearchEpisode':'podSearchShow';
    let published='';
    if(hit.kind==='episode'){const d=new Date(hit.date||'');published=Number.isNaN(d.getTime())?t('podSearchDateUnknown'):d.toLocaleDateString(lang==='ar'?'ar-SA-u-ca-gregory':'en-GB',{timeZone:'UTC'})}
    metadata.textContent=[t(resultKind),hit.kind==='episode'&&hit.show!==hit.title?hit.show:'',hit.publisher?(hit.directoryMatchStatus==='title-only-hint'?t('podSearchPublisherHint'):t('podcastPublisher'))+': '+hit.publisher:t('podSearchPublisherUnknown'),published].filter(Boolean).join(' · ');
    const provenance=document.createElement('small');provenance.className='muted';provenance.dir='auto';
    provenance.textContent=[hit.provider?t('podSearchProvider')+': '+hit.provider:'',t(hit.catalogueStatus==='user-browser-observed'?'podHandoffListing':catalogueObserved(hit)?'podSearchListingObserved':'podSearchListingUnverified')].filter(Boolean).join(' · ');
    body.append(title,metadata,provenance);
    const source=document.createElement('a');source.className='result-source';source.target='_blank';source.rel='noopener noreferrer';source.textContent=t('podSearchOpenSource');
    if(setSafePublicLink(source,hit.sourceUrl))body.append(source);
    const button=document.createElement('button');button.type='button';button.dataset.podResult=String(hit.index);button.dataset.kind=hit.kind;button.setAttribute('aria-label',t(hit.kind==='episode'?'podSearchChooseOne':'podSearchChoose')+': '+hit.title);
    button.onclick=()=>previewPodcastSearchResult(hit.index);
    row.append(body,button);list.append(row);
  }
  syncPodcastControls();
}
async function searchPodcasts(page=1){
  if(podAdding||podLoading||podSearchLoading||!Number.isSafeInteger(page)||page<1||page>POD_SEARCH_MAX_PAGE)return;
  const query=$('#podcastSearchQuery').value.trim(),kind=$('#podcastSearchKind').value,source=$('#podcastSearchSource').value;
  const visible=!['directory','browser'].includes(source)&&$('#podcastSearchVisible').checked;
  if(podSearchData&&podSearchData.query===query&&podSearchData.kind===kind&&podSearchData.source===source&&podSearchData.visible===visible&&page!==podSearchData.page){podSearchGeneration++;clearPodcastPreview()}
  else resetPodcast();
  $('#podcastUrl').value='';
  if(query.length<2||query.length>200||/https?:\/\/|www\./i.test(query)){$('#podcastError').textContent=t('podSearchInvalid');return}
  const generation=podSearchGeneration;podSearchLoading=true;syncPodcastControls();
  try{
    let r;
    if(source==='browser'){
      const handoff=await api('/api/browser-handoff-start',{query,kind,page});
      if(generation!==podSearchGeneration||!$('#podcastDialog').open){if(handoff.token)api('/api/browser-handoff-cancel',{token:handoff.token}).catch(()=>{});return}
      if(typeof handoff.token!=='string'||typeof handoff.code!=='string'||typeof handoff.extensionFolder!=='string'||!setSafePublicLink($('#podcastHandoffOpen'),handoff.pageUrl))throw Error(t('podSearchBadResponse'));
      podHandoffToken=handoff.token;$('#podcastHandoffCode').value=handoff.code;$('#podcastHandoffFolder').value=handoff.extensionFolder;
      $('#podcastHandoffPanel').hidden=false;$('#podcastHandoffStatus').textContent=t('podHandoffWaiting');syncPodcastControls();
      while(generation===podSearchGeneration&&$('#podcastDialog').open){
        await new Promise(resolve=>setTimeout(resolve,1000));
        if(generation!==podSearchGeneration||!$('#podcastDialog').open)return;
        const status=await api('/api/browser-handoff-status',{token:handoff.token});
        if(status.status==='ready'){r=status.result;break}
        if(status.status!=='pending')throw Error(t('podHandoffExpired'));
      }
      if(!r)return;
    }else r=await api('/api/podcast-search',{query,kind,page,source,visible});
    if(generation!==podSearchGeneration||!$('#podcastDialog').open)return;
    if(typeof r.ticket!=='string'||!r.ticket||!Array.isArray(r.results))throw Error(t('podSearchBadResponse'));
    const seen=new Set();
    const returnedPage=r.page??page;
    if(returnedPage!==page)throw Error(t('podSearchBadResponse'));
    podSearchData={...r,query,kind,page,source,visible,results:r.results.filter(hit=>{
      if(!hit||!Number.isSafeInteger(hit.index)||hit.index<0||seen.has(hit.index)||!['show','episode'].includes(hit.kind)||typeof hit.title!=='string'||!hit.title.trim())return false;
      seen.add(hit.index);return true;
    })};
    renderPodcastSearchResults();
  }catch(e){if(generation===podSearchGeneration)$('#podcastError').textContent=localizedMessage(e.message)}
  finally{if(generation===podSearchGeneration){dismissPodcastHandoff();podSearchLoading=false;syncPodcastControls()}}
}
async function previewPodcastSearchResult(index){
  if(podAdding||podLoading||podSearchLoading||!podSearchData?.ticket)return;
  const hit=podSearchData.results.find(r=>r.index===index);
  if(!hit)return;
  const ticket=podSearchData.ticket;$('#podcastUrl').value='';
  await loadPodcastPreview('/api/podcast-search-preview',{ticket,index},'search',hit);
}
function podcastMatches(){const q=$('#podFilter').value.trim().toLocaleLowerCase();return (podData?.episodes||[]).filter(ep=>!q||[ep.title,ep.date].some(v=>String(v??'').toLocaleLowerCase().includes(q)))}
function podBulkSummary(){if(!podData)return '';const count=Number(podData.bulkTotal??podData.total??podData.episodes.length),known=Number(podData.knownBytes??0),unknown=Number(podData.unknownSizes??0);const size=known>=1073741824?(known/1073741824).toFixed(2)+' GiB':bytes(known);return t('podAllScope')+': '+count+' · '+t('podKnownSize')+': '+size+' · '+unknown+' '+t('podUnknownSize')}
function podcastDate(value){if(!value)return '';const d=new Date(value);return Number.isNaN(d.getTime())?String(value):d.toLocaleDateString(lang==='ar'?'ar-SA':'en-GB')}
function renderPodEpisodes(){if(!podData)return;const matches=podcastMatches(),pages=Math.max(1,Math.ceil(matches.length/POD_PAGE_SIZE));podPage=Math.min(podPage,pages-1);const slice=matches.slice(podPage*POD_PAGE_SIZE,(podPage+1)*POD_PAGE_SIZE), list=$('#podEpisodeList');list.replaceChildren();if(!slice.length){const p=document.createElement('p');p.className='muted list-empty';p.textContent=t('noEpisodes');list.append(p)}for(const ep of slice){const row=document.createElement('label');row.className='episode-row';const input=document.createElement('input');input.type='checkbox';input.dataset.episode=String(ep.index);input.checked=podSelection.has(ep.index);input.disabled=podAdding||(!input.checked&&podSelection.size>=POD_SELECT_MAX);input.onchange=()=>{if(input.checked){if(podSelection.size>=POD_SELECT_MAX){input.checked=false;$('#podcastError').textContent=t('maxEpisodes');return}podSelection.add(ep.index)}else podSelection.delete(ep.index);$('#podcastError').textContent='';renderPodEpisodes();list.querySelector('[data-episode="'+input.dataset.episode+'"]')?.focus()};const body=document.createElement('span');body.className='episode-info';const title=document.createElement('strong');title.dir='auto';title.textContent=String(ep.title||'');const sub=document.createElement('small');sub.className='muted';sub.dir='auto';const length=Number(ep.length);sub.textContent=[podcastDate(ep.date),Number.isFinite(length)&&length>0?bytes(length):''].filter(Boolean).join(' · ');body.append(title,sub);row.append(input,body);list.append(row)}
$('#podPageLabel').textContent=(podPage+1)+' / '+pages;$('#podPrev').disabled=podAdding||!podPage;$('#podNext').disabled=podAdding||podPage+1>=pages;$('#podSelectPage').disabled=podAdding||!slice.length||podSelection.size>=POD_SELECT_MAX;$('#podClear').disabled=podAdding||!podSelection.size;$('#podSelected').textContent=podSelection.size+' / '+POD_SELECT_MAX+' '+t('selected');syncPodcastControls();const identityRequired=podData.identityConfirmationRequired===true;$('#podIdentityConfirmation').hidden=!identityRequired;$('#podcastIdentityConfirmed').required=identityRequired;const identityKey=podPreviewSource==='search'?(podPreviewEverandObserved?'podSearchIdentityPermissionVerified':'podSearchIdentityPermission'):'podIdentityPermission';$('#podIdentityPermissionText').dataset.t=identityKey;$('#podIdentityPermissionText').textContent=t(identityKey);const identityMissing=identityRequired&&!$('#podcastIdentityConfirmed').checked;$('#podcastSubmit').disabled=podAdding||podLoading||identityMissing||!podSelection.size;$('#podcastSubmitAll').disabled=podAdding||podLoading||identityMissing||!(podData.bulkTotal??podData.total);$('#podAllSummary').textContent=podBulkSummary();$('#podMusicNotice').hidden=!podData.excludedMusic&&!podData.feedTruncated;$('#podMusicNotice').textContent=[podData.excludedMusic?t('podMusicOmitted')+': '+podData.excludedMusic:'',podData.feedTruncated?t('feedTruncatedNote'):''].filter(Boolean).join(' · ');$('#podMappingNote').hidden=!podData.mappingNote;$('#podMappingNote').textContent=localizedMessage(podData.mappingNote||'');$('#podTotal').textContent=t('podcastTotal')+': '+String(podData.total??podData.episodes.length)+(podData.total>podData.episodes.length?' ('+podData.episodes.length+' '+t('items')+')':'')}
async function loadPodcastPreview(path,payload,source,hit=null){
  clearPodcastPreview();
  const generation=podGeneration;podLoading=true;podSearchSelectedIndex=hit?.index??null;syncPodcastControls();
  try{
    const r=await api(path,payload);
    if(podGeneration!==generation||!$('#podcastDialog').open)return;
    if(typeof r.ticket!=='string'||!r.ticket||!Array.isArray(r.episodes))throw Error(t('podSearchBadPreview'));
    podData={...r,episodes:r.episodes.filter(ep=>ep&&Number.isSafeInteger(ep.index)&&ep.index>=0)};
    podPreviewSource=source;podPreviewEverandObserved=!!hit&&catalogueObserved(hit);
    $('#podFeedTitle').textContent=String(r.title??'');
    $('#podPublisher').textContent=r.publisher?t('podcastPublisher')+': '+String(r.publisher):'';
    const link=$('#podFeedLink');link.textContent=String(r.feed??'');setSafePublicLink(link,r.feed);
    $('#podcastResults').hidden=false;$('#podcastSearchBack').hidden=source!=='search';$('#podcastError').textContent='';
    if(hit?.kind==='episode'&&podData.episodes.length===1)podSelection.add(podData.episodes[0].index);
    renderPodcastSearchResults();renderPodEpisodes();
  }catch(e){if(podGeneration===generation)$('#podcastError').textContent=localizedMessage(e.message)}
  finally{if(podGeneration===generation){
    podLoading=false;podSearchSelectedIndex=null;syncPodcastControls();
    if(podData){renderPodEpisodes();if(source==='search')$('#podcastSearchBack').focus()}else if(hit)$('#podcastSearchList [data-pod-result="'+String(hit.index)+'"]')?.focus();
  }}
}
async function previewPodcast(){
  const input=$('#podcastUrl');if(podAdding||podLoading||podSearchLoading)return;
  if(!input.reportValidity())return;
  let url;try{url=new URL(input.value.trim());if(url.protocol!=='https:'||url.username||url.password)throw Error('HTTPS')}
  catch(e){$('#podcastError').textContent=t('publicHttps');return}
  clearPodcastSearch();await loadPodcastPreview('/api/podcast-preview',{url:url.href},'url');
}
$('#podcast').onclick=showPodcast;
$('#menuPodcasts').onclick=showPodcast;
$('#podcastPreviewBtn').onclick=previewPodcast;
async function copyHandoffField(id){
  const input=$(id);try{await navigator.clipboard.writeText(input.value);$('#podcastHandoffStatus').textContent=t('podHandoffCopied')}
  catch(e){input.focus();input.select();$('#podcastHandoffStatus').textContent=t('podHandoffCopyManual')}
}
$('#podcastHandoffCopy').onclick=()=>copyHandoffField('#podcastHandoffCode');
$('#podcastHandoffCopyFolder').onclick=()=>copyHandoffField('#podcastHandoffFolder');
$('#podcastHandoffCancel').onclick=()=>clearPodcastSearch();
$('#podcastSearchBtn').onclick=()=>searchPodcasts();
$('#podcastSearchPrev').onclick=()=>{if(podSearchData?.hasPrevious===true)searchPodcasts(podSearchData.page-1)};
$('#podcastSearchNext').onclick=()=>{if(podSearchData?.hasNext===true)searchPodcasts(podSearchData.page+1)};
function jumpPodcastSearch(){
  if(!podSearchData||podAdding||podLoading||podSearchLoading)return;
  const target=$('#podcastSearchJump').valueAsNumber;
  if(!Number.isSafeInteger(target)||target<1||target>POD_SEARCH_MAX_PAGE){$('#podcastError').textContent=t('podSearchInvalidPage');return}
  if(target!==podSearchData.page)searchPodcasts(target);
}
$('#podcastSearchGo').onclick=jumpPodcastSearch;
$('#podcastSearchJump').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();jumpPodcastSearch()}};

$('#podcastSearchQuery').oninput=()=>{$('#podcastUrl').value='';resetPodcast()};
$('#podcastSearchKind').onchange=()=>{$('#podcastUrl').value='';resetPodcast()};
$('#podcastSearchSource').onchange=()=>{$('#podcastUrl').value='';if(['directory','browser'].includes($('#podcastSearchSource').value))$('#podcastSearchVisible').checked=false;resetPodcast()};
$('#podcastSearchVisible').onchange=()=>{$('#podcastUrl').value='';resetPodcast()};
$('#podcastUrl').oninput=resetPodcast;
$('#podcastSearchQuery').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();searchPodcasts()}};
$('#podcastUrl').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();previewPodcast()}};
$('#podcastSearchBack').onclick=()=>{clearPodcastPreview();$('#podcastSearchList [data-pod-result]')?.focus()};
$('#podFilter').oninput=()=>{podPage=0;renderPodEpisodes()};
$('#podPrev').onclick=()=>{podPage--;renderPodEpisodes()};
$('#podNext').onclick=()=>{podPage++;renderPodEpisodes()};
$('#podSelectPage').onclick=()=>{const slice=podcastMatches().slice(podPage*POD_PAGE_SIZE,(podPage+1)*POD_PAGE_SIZE);for(const ep of slice){if(podSelection.size>=POD_SELECT_MAX)break;podSelection.add(ep.index)}renderPodEpisodes()};
$('#podClear').onclick=()=>{podSelection.clear();renderPodEpisodes()};
$('#podcastIdentityConfirmed').onchange=renderPodEpisodes;
$('#podcastDialog').addEventListener('close',resetPodcast);
function setMediaBusy(dialog,busy){
  dialog.querySelectorAll('[data-close],input,button[data-pick]').forEach(el=>el.disabled=busy);
  if(dialog.id==='podcastDialog')syncPodcastControls();
  if(dialog.id==='imageDialog')dialog.querySelectorAll('select,textarea').forEach(el=>el.disabled=busy);
}
function resultToast(r){return t('addedResult')+': '+r.ids.length+(r.duplicates?' · '+r.duplicates+' '+t('duplicates'):'')}
$('#podcastForm').onsubmit=async e=>{e.preventDefault();if(podAdding)return;const all=e.submitter?.id==='podcastSubmitAll';if(!podData?.ticket||(all?!(podData.bulkTotal??podData.total):!podSelection.size)){$('#podcastError').textContent=t('needPreview');return}if(!$('#podcastAuthorized').checked)return;if(podData.identityConfirmationRequired===true&&!$('#podcastIdentityConfirmed').checked){$('#podcastError').textContent=t('podIdentityConfirmNeeded');return}if(all&&!confirm(t('podBulkConfirm')+'\n\n'+podBulkSummary()))return;const payload={ticket:podData.ticket,...(all?{all:true}:{indices:podData.episodes.filter(ep=>podSelection.has(ep.index)).map(ep=>ep.index)}),folder:$('#podcastFolder').value,authorized:true,identityConfirmed:podData.identityConfirmationRequired===true&&$('#podcastIdentityConfirmed').checked,paused:$('#podcastPaused').checked};podAdding=true;setMediaBusy($('#podcastDialog'),true);renderPodEpisodes();$('#podcastError').textContent='';try{const r=await api('/api/podcast-add',payload);if(r.ids.length){state.settings.folder=payload.folder;await refreshAfterMutation()}$('#podcastDialog').close();filter={kind:'status',value:'all'};queuePage=0;toast(resultToast(r));await refresh();render()}catch(e){$('#podcastError').textContent=localizedMessage(e.message)}finally{podAdding=false;setMediaBusy($('#podcastDialog'),false);if(podData)renderPodEpisodes()}};
$('#podcastDialog').addEventListener('cancel',e=>{if(podAdding)e.preventDefault()});

// Local snapshots are read from File objects only, preserving explicit page
// order. Remote mode accepts only authorized direct image URLs; no browser capture or OCR.
Object.assign(en,{imageDialogTitle:'Combine images into a PDF',imageDesc:'Download authorized direct PNG/JPEG files or import your own local images. No restricted viewer capture.',imageMode:'Image source',imageModeLocal:'Local images',imageModeRemote:'Public image links',remoteImageLinks:'Direct image links in page order',remoteExpected:'Expected page count (optional)',remoteImageHint:'Use authorized publisher PNG/JPEG links, one per line, in exact page order. Up to 500 pages; 200 MB input and 50 MB output. No PDF is saved if any requested page fails; original page count is not inferred.',imagePermission:'I own or have permission to download and combine these images.',remoteImageError:'Use 1–500 unique direct public PNG/JPEG links in page order. Expected count, if supplied, must match.',imagePages:'Image pages'});
Object.assign(ar,{imageDialogTitle:'تجميع الصور في ملفّ PDF',imageDesc:'نزِّل صور PNG أو JPEG المصرَّح بها، أو استورِد صورك المحليّة. دون التقاط صفحات العرض المُقيَّدة.',imageMode:'مصدر الصور',imageModeLocal:'صور محليّة',imageModeRemote:'روابط صور عامّة',remoteImageLinks:'روابط الصور المباشرة بترتيب الصفحات',remoteExpected:'عدد الصفحات المتوقّع (اختياريّ)',remoteImageHint:'روابط PNG أو JPEG المصرَّح بها من الناشر، رابط لكلّ سطر بالترتيب. حتى 500 صفحة، ومدخلات 200 ميغابايت وملفّ PDF حتى 50 ميغابايت. لا يُحفَظ ملفّ إذا فشل تنزيل أيّ صفحة مُدرَجة؛ ولا يُستنتَج عدد صفحات الأصل تلقائيًّا.',imagePermission:'أُؤكِّد أنّ لديّ الحقَّ في تنزيل هذه الصور وتجميعها.',remoteImageError:'أدخِل من رابط واحد إلى 500 رابط صور عامّة غير مُكرَّرة بالترتيب. يجب مطابقة عدد الصفحات المتوقّع إن حُدِّد.',imagePages:'صفحات مصوّرة'});
function remoteImageLines(){return $('#remoteImageLinks').value.split(/\r?\n/).map(line=>line.trim()).filter(Boolean)}
function validRemoteImages(urls){
  const expected=$('#remoteExpected').value;
  if(!urls.length||urls.length>500||new Set(urls).size!==urls.length||(expected&&Number(expected)!==urls.length))return false;
  return urls.every(value=>{try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password&&!u.port&&!u.search&&/\.(png|jpe?g)$/i.test(u.pathname)&&!/(scribd|slideshare|sscdn|everand)/i.test(u.hostname)&&u.hostname.includes('.')&&!/^[\d.]+$/.test(u.hostname)}catch{return false}});
}
function imageInputValid(files){return files.length>=1&&files.length<=IMAGE_LIMIT&&files.every(f=>f.size>0&&/\.(png|jpg|jpeg)$/i.test(f.name))&&files.reduce((n,f)=>n+f.size,0)<=IMAGE_BYTES_MAX}
function showImages(autoLinks){pickedImages=[];$('#imageFiles').value='';$('#imageMode').value=Array.isArray(autoLinks)?'remote':'local';$('#remoteImageLinks').value=Array.isArray(autoLinks)?autoLinks.join('\n'):'';$('#remoteExpected').value='';$('#remoteOcr').checked=false;$('#remoteOcrLanguage').value='eng+ara';$$('input[name=remoteOcrFmt]').forEach(el=>el.checked=el.value==='pdf');$('#imageTitle').value=t('imageDefault');$('#imageFolder').value=state.settings.folder;$('#imageAuthorized').checked=false;$('#imagePaused').checked=false;$('#imageError').textContent='';renderImages();$('#imageDialog').showModal()}
function renderImages(){const remote=$('#imageMode').value==='remote';$('#remoteOcrOptions').hidden=!$('#remoteOcr').checked;$('#remoteImageArea').hidden=!remote;$('#localImageArea').hidden=remote;if(remote){const urls=remoteImageLines();$('#imageSummary').textContent=urls.length+' / 500 '+t('imagePages');$('#imageSubmit').disabled=imageAdding||!validRemoteImages(urls)||($('#remoteOcr').checked&&!$$('input[name=remoteOcrFmt]:checked').length);return}const list=$('#imageList');list.replaceChildren();const total=pickedImages.reduce((n,f)=>n+f.size,0);$('#imageSummary').textContent=pickedImages.length+' / '+IMAGE_LIMIT+' '+t('imageCount')+' · '+bytes(total);if(!pickedImages.length){const p=document.createElement('p');p.className='muted list-empty';p.textContent=t('imageEmpty');list.append(p)}pickedImages.forEach((f,i)=>{const row=document.createElement('div');row.className='episode-row image-row';const idx=document.createElement('span');idx.textContent=String(i+1);idx.className='image-order';const info=document.createElement('span');info.className='episode-info';const label=document.createElement('strong');label.dir='auto';label.textContent=f.name;const sub=document.createElement('small');sub.className='muted';sub.textContent=bytes(f.size);info.append(label,sub);const actions=document.createElement('div');actions.className='image-actions';for(const [char,key,delta] of [['↑','imageMoveUp',-1],['↓','imageMoveDown',1],['×','imageRemove',0]]){const button=document.createElement('button');button.type='button';button.textContent=char;button.title=t(key);button.setAttribute('aria-label',t(key)+' '+f.name);button.disabled=imageAdding||(delta<0&&i===0)||(delta>0&&i+1>=pickedImages.length);button.onclick=()=>{if(delta===0)pickedImages.splice(i,1);else [pickedImages[i],pickedImages[i+delta]]=[pickedImages[i+delta],pickedImages[i]];$('#imageError').textContent='';renderImages()};actions.append(button)}row.append(idx,info,actions);list.append(row)});$('#imageSubmit').disabled=imageAdding||!imageInputValid(pickedImages)}
function readImageBase64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onerror=()=>reject(Error(t('imageReadError')));reader.onabort=reader.onerror;reader.onload=()=>{const data=String(reader.result??'');const i=data.indexOf(',');if(i<0)reject(Error(t('imageReadError')));else resolve(data.slice(i+1))};reader.readAsDataURL(file)})}
$('#remoteOcr').onchange=renderImages;$$('input[name=remoteOcrFmt]').forEach(el=>el.onchange=renderImages);$('#images').onclick=showImages;$('#menuImages').onclick=showImages;$('#imageMode').onchange=()=>{$('#imageError').textContent='';renderImages()};$('#remoteImageLinks').oninput=$('#remoteExpected').oninput=()=>{$('#imageError').textContent='';renderImages()};$('#imageFiles').onchange=()=>{if(imageAdding)return;const files=[...$('#imageFiles').files];$('#imageFiles').value='';if(!files.length)return;if(!imageInputValid(files)){pickedImages=[];$('#imageError').textContent=t('imageLimit');renderImages();return}pickedImages=files;$('#imageError').textContent='';renderImages()};
$('#imageForm').onsubmit=async e=>{e.preventDefault();if(imageAdding)return;const remote=$('#imageMode').value==='remote',urls=remoteImageLines(),expected=$('#remoteExpected').value;if(remote?!validRemoteImages(urls):!imageInputValid(pickedImages)){$('#imageError').textContent=t(remote?'remoteImageError':'imageLimit');return}if(!$('#imageAuthorized').checked)return;const options={title:$('#imageTitle').value.trim(),folder:$('#imageFolder').value,authorized:true,paused:$('#imagePaused').checked};const selectedFiles=pickedImages.slice();imageAdding=true;setMediaBusy($('#imageDialog'),true);renderImages();$('#imageError').textContent='';try{let r;if(remote){r=await api('/api/image-urls',{...options,urls,expectedPages:expected?Number(expected):null,ocr:$('#remoteOcr').checked?$('#remoteOcrLanguage').value:null,formats:$('#remoteOcr').checked?$$('input[name=remoteOcrFmt]:checked').map(el=>el.value):['pdf']})}else{const files=[];for(const file of selectedFiles)files.push({name:file.name,data:await readImageBase64(file)});r=await api('/api/import-images',{...options,files})}if(r.ids.length){state.settings.folder=options.folder;await refreshAfterMutation()}pickedImages=[];$('#imageDialog').close();filter={kind:'status',value:'all'};queuePage=0;toast(resultToast(r));await refresh();render()}catch(e){$('#imageError').textContent=localizedMessage(e.message)}finally{imageAdding=false;setMediaBusy($('#imageDialog'),false);renderImages()}};
$('#imageDialog').addEventListener('cancel',e=>{if(imageAdding)e.preventDefault()});

function closeJobMenu(restoreFocus=false){const id=contextJobId;contextJobId=null;$('#jobContextMenu').hidden=true;if(restoreFocus&&id){const row=Array.from($$('#rows tr[data-id]')).find(r=>r.dataset.id===id);row?.focus({preventScroll:true})}}
function showJobMenu(id,x,y){if($('dialog[open]')||!state.jobs.some(j=>j.id===id))return;contextJobId=id;const menu=$('#jobContextMenu');menu.hidden=false;const bounds=menu.getBoundingClientRect();menu.style.left=Math.max(4,Math.min(x,window.innerWidth-bounds.width-4))+'px';menu.style.top=Math.max(4,Math.min(y,window.innerHeight-bounds.height-4))+'px';$('#contextEdit').focus({preventScroll:true})}
$('#contextEdit').onclick=()=>{const id=contextJobId;closeJobMenu();if(id)showEdit(id)};
$('#jobContextMenu').onkeydown=e=>{if(e.key==='Escape'){e.preventDefault();closeJobMenu(true)}else if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){e.preventDefault();$('#contextEdit').focus()}};
document.addEventListener('pointerdown',e=>{if(contextJobId&&!e.target.closest('#jobContextMenu'))closeJobMenu()});window.addEventListener('resize',()=>closeJobMenu());window.addEventListener('scroll',()=>closeJobMenu(),true);
Object.assign(en,{acquisitionChoices:'Download methods',multiModeHint:'Select one or more: viewer, public page images, then verified official edition. The next method is tried only when a method is not publicly offered; access restrictions stop the transfer. None selected = normal download.',editMethodsPaused:'Changing download methods, source, save folder or formats pauses the transfer. Resume it manually.',selectedMethods:'Selected methods',methodDirect:'Normal download'});
Object.assign(ar,{acquisitionChoices:'طرق التنزيل',multiModeHint:'اختر طريقةً أو أكثر: العارض، ثم صور الصفحات العامّة، ثم النسخة الرسميّة المُتحقَّق منها. تُجرَّب الطريقة التالية عند عدم إتاحة السابقة علنًا فقط؛ وتتوقّف المهمّة عند قيود الوصول. دون تحديد خيارات = تنزيل عاديّ.',editMethodsPaused:'يؤدّي تغيير طرق التنزيل أو المصدر أو مجلّد الحفظ أو الصيَغ إلى إيقاف المهمّة مؤقّتًا. استأنفها يدويًّا.',selectedMethods:'طرق التنزيل المُختارة',methodDirect:'التنزيل العاديّ'});
const acquisitionTypes=['legacy_viewer','image_auto','official'];
const editableDocumentTypes=['url',...acquisitionTypes,'multi'];
const acquisitionLabel={legacy_viewer:'legacyViewer',image_auto:'autoImageOcr',official:'officialCopy'};
function jobModes(job){return Array.isArray(job.acquisitionModes)?job.acquisitionModes:acquisitionTypes.includes(job.sourceType)?[job.sourceType]:[]}
function editModeValues(){return [$('#editLegacyViewer').checked?'legacy_viewer':null,$('#editAutoImageOcr').checked?'image_auto':null,$('#editUseOfficial').checked?'official':null].filter(Boolean)}
function editImageLanguage(){return $('#editAutoImageOcr').checked?$('#editAutoOcrLanguage').value:null}
function syncEditModes(){const show=$('#editAutoImageOcr').checked;$('#editAutoImageOptions').hidden=!show;$('#editAutoOcrLanguage').disabled=!show||$('#editAutoImageOcr').disabled}
$('#editAutoImageOcr').onchange=syncEditModes;
function selectedModeDetails(j){if(!editableDocumentTypes.includes(j.sourceType))return '';const modes=jobModes(j);return kv('selectedMethods',modes.length?modes.map(m=>t(acquisitionLabel[m])).join(' · '):t('methodDirect'),true)}
function editFormatValues(){const checked=$$('input[name=editFmt]:checked').map(el=>el.value);return editingJob&&checked.length===editingJob.formats.length&&editingJob.formats.every(f=>checked.includes(f))?[...editingJob.formats]:checked}
function editDataChanged(){return editingJob&&($('#editSource').value.trim()!==editingJob.source||$('#editFolder').value.trim()!==editingJob.folder||JSON.stringify(editFormatValues())!==JSON.stringify(editingJob.formats)||(editingJob.documentModes&&(JSON.stringify(editModeValues())!==JSON.stringify(editingJob.modes)||editImageLanguage()!==editingJob.ocr)))}
function syncEditAuthorization(){const require=!!editDataChanged();$('#editAuthorizationLine').hidden=!require;$('#editAuthorized').required=require;if(!require)$('#editAuthorized').checked=false}
async function showEdit(id){
  closeJobMenu();if($('#editDialog').open||$('dialog[open]')||editingBusy||editingOpening)return;
  editingOpening=true;
  try{
  // The worker can finish between periodic polls. Use current state before locking fields.
  await refreshAfterMutation();if($('dialog[open]'))return;
  let job=state.jobs.find(j=>j.id===id);if(!job){toast(t('editMissing'));return}
  if(ACTIVE.has(job.status)){
    if(['Pausing','Cancelling'].includes(job.status)){toast(t('editWaitPaused'));return}
    if(!confirm(t('editPausePrompt')))return;
    try{await api('/api/action',{action:'pause',ids:[id]});await refreshAfterMutation()}catch(e){toast(localizedMessage(e.message));return}
    job=state.jobs.find(j=>j.id===id);if(!job){toast(t('editMissing'));return}
    if(ACTIVE.has(job.status)){toast(t('editWaitPaused'));return}
  }
  if($('dialog[open]'))return;
  editingJob={id:job.id,title:job.title,category:job.category,source:job.source,folder:job.folder,formats:[...job.formats],documentModes:editableDocumentTypes.includes(job.sourceType),modes:jobModes(job),ocr:jobModes(job).includes('image_auto')?(job.requestedOcrLanguage||job.ocrLanguage||'eng+ara'):null};
  const metadataOnly=job.status==='Completed'||job.outputs.length>0,sourceEditable=!metadataOnly&&editableDocumentTypes.includes(job.sourceType),podcast=job.sourceType==='podcast',remoteImage=job.sourceType==='imageurls'&&!job.ocrLanguage;
  $('#editTitle').value=job.title;$('#editCategory').value=job.category;$('#editSource').value=job.source;$('#editFolder').value=job.folder;
  $('#editSource').readOnly=!sourceEditable;$('#editFolder').readOnly=metadataOnly;$('#editDialog [data-pick=editFolder]').disabled=metadataOnly;
  for(const label of $$('[data-edit-format]')){const checkbox=label.querySelector('input'),fmt=checkbox.value;label.hidden=podcast?fmt!=='mp3':fmt==='mp3';checkbox.checked=job.formats.includes(fmt);checkbox.disabled=metadataOnly||podcast||remoteImage||fmt==='mp3'}
  $('#editAcquisitionChoices').hidden=!editingJob.documentModes;
  for(const [id,mode] of [['editLegacyViewer','legacy_viewer'],['editAutoImageOcr','image_auto'],['editUseOfficial','official']]){const el=$('#'+id);el.checked=editingJob.modes.includes(mode);el.disabled=metadataOnly||!editingJob.documentModes}
  $('#editAutoOcrLanguage').value=editingJob.ocr||'eng+ara';syncEditModes();
  $('#editModeNote').textContent=metadataOnly?t('editMetadataOnly'):t(editingJob.documentModes?'editMethodsPaused':'editPausedChanges')+(!sourceEditable?' '+t('editSourceLocked'):'');
  $('#editAuthorized').checked=false;syncEditAuthorization();$('#editError').textContent='';$('#editSubmit').disabled=false;
  $('#editDialog').showModal();$('#editTitle').focus();
  }finally{editingOpening=false}
}
$('#editForm').addEventListener('input',syncEditAuthorization);$('#editForm').addEventListener('change',syncEditAuthorization);
$('#editDialog').addEventListener('close',()=>{if(!$('#editDialog').open)editingJob=null});
$('#editDialog').addEventListener('cancel',e=>{if(editingBusy)e.preventDefault()});
$('#editForm').onsubmit=async e=>{e.preventDefault();if(!editingJob||editingBusy)return;const current=state.jobs.find(j=>j.id===editingJob.id);if(!current){$('#editError').textContent=t('editMissing');return}if(ACTIVE.has(current.status)){$('#editError').textContent=t('editWaitPaused');return}
  const formats=editFormatValues();if(!formats.length){$('#editError').textContent=t('chooseFormat');return}if(editDataChanged()&&!$('#editAuthorized').checked)return;
  const prior=editingJob,payload={id:prior.id,title:$('#editTitle').value.trim(),category:$('#editCategory').value.trim(),source:$('#editSource').value.trim(),folder:$('#editFolder').value.trim(),formats,authorized:$('#editAuthorized').checked,...(prior.documentModes?{acquisitionModes:editModeValues(),imageOcr:editImageLanguage()}:{})};
  editingBusy=true;$('#editSubmit').disabled=true;$('#editDialog').querySelectorAll('[data-close]').forEach(b=>b.disabled=true);$('#editError').textContent='';
  try{const result=await api('/api/edit-job',payload);if(result.job&&payload.folder!==prior.folder){state.settings.folder=result.job.folder;await refreshAfterMutation()}$('#editDialog').close();toast(t('editSaved'));await refresh()}
  catch(e){$('#editError').textContent=localizedMessage(e.message);await refresh()}
  finally{editingBusy=false;$('#editSubmit').disabled=false;$('#editDialog').querySelectorAll('[data-close]').forEach(b=>b.disabled=false)}
};

Object.assign(en,{showCategories:'Show categories',setCat:'Change category',categorySaved:'Category updated.'});
Object.assign(ar,{showCategories:'عرض التصنيفات',setCat:'تغيير التصنيف',categorySaved:'تمّ تحديث التصنيف.'});
function categoryChoices(){
  const previous=Array.isArray(state.settings.categoryHistory)?state.settings.categoryHistory:[];
  const names=new Set(['Uncategorized',...previous,...state.jobs.map(job=>job.category)]);
  return ['Uncategorized',...[...names].filter(name=>typeof name==='string'&&name.trim()&&name!=='Uncategorized').sort((a,b)=>labelCat(a).localeCompare(labelCat(b),lang))];
}
function initializeCategoryCombo(root){
  const input=root.querySelector('input'),toggle=root.querySelector('button'),list=root.querySelector('[role=listbox]');
  let choices=[],active=-1,choosing=false;
  function highlight(index){
    active=index;
    [...list.children].forEach((option,i)=>option.setAttribute('aria-selected',String(i===active)));
    if(active>=0){input.setAttribute('aria-activedescendant',list.children[active].id);list.children[active].scrollIntoView({block:'nearest'})}
    else input.removeAttribute('aria-activedescendant');
  }
  function close(){
    list.hidden=true;input.setAttribute('aria-expanded','false');toggle.setAttribute('aria-expanded','false');input.removeAttribute('aria-activedescendant');active=-1;
  }
  function open(filter=false){
    const query=filter?input.value.trim().toLocaleLowerCase():'';
    choices=categoryChoices().filter(value=>!query||value.toLocaleLowerCase().includes(query)||labelCat(value).toLocaleLowerCase().includes(query));
    list.replaceChildren();
    if(!choices.length){close();return}
    choices.forEach((value,i)=>{
      const option=document.createElement('div');
      option.id=list.id+'-'+i;option.className='category-combo-option';option.setAttribute('role','option');option.setAttribute('aria-selected','false');option.dir='auto';option.textContent=labelCat(value);option.dataset.category=value;
      option.addEventListener('pointerdown',e=>e.preventDefault());
      option.addEventListener('click',()=>choose(i));list.append(option);
    });
    list.hidden=false;input.setAttribute('aria-expanded','true');toggle.setAttribute('aria-expanded','true');
    highlight(choices.indexOf(input.value));
  }
  function choose(index){
    if(index<0||index>=choices.length)return;
    choosing=true;input.value=choices[index];close();
    input.dispatchEvent(new Event('input',{bubbles:true}));input.dispatchEvent(new Event('change',{bubbles:true}));
    choosing=false;input.focus({preventScroll:true});
  }
  toggle.addEventListener('click',()=>{if(list.hidden){open();input.focus({preventScroll:true})}else close()});
  input.addEventListener('input',()=>{if(!choosing)open(true)});
  input.addEventListener('keydown',event=>{
    if(event.isComposing)return;
    if(event.key==='ArrowDown'||event.key==='ArrowUp'){
      event.preventDefault();if(list.hidden)open();if(list.hidden)return;
      highlight(active<0?(event.key==='ArrowDown'?0:choices.length-1):Math.max(0,Math.min(choices.length-1,active+(event.key==='ArrowDown'?1:-1))));
    }else if(event.key==='Enter'&&!list.hidden&&active>=0){event.preventDefault();choose(active)}
    else if(event.key==='Escape'&&!list.hidden){event.preventDefault();event.stopPropagation();close()}
    else if(event.key==='Tab')close();
  });
  root.addEventListener('focusout',event=>{if(!root.contains(event.relatedTarget))close()});
  document.addEventListener('pointerdown',event=>{if(!root.contains(event.target))close()});
  root.closest('dialog').addEventListener('close',close);
}
$$('[data-category-combo]').forEach(initializeCategoryCombo);
let bulkCategoryIds=[],bulkCategoryBusy=false;
function showCategoryDialog(){
  if(!selected.size)return toast(t('noSelection'));
  if($('dialog[open]'))return;
  closeJobMenu();bulkCategoryIds=[...selected];const cats=[...new Set(state.jobs.filter(j=>bulkCategoryIds.includes(j.id)).map(j=>j.category))];
  $('#bulkCategory').value=cats.length===1?cats[0]:'';
  $('#bulkCategoryCount').textContent=bulkCategoryIds.length+' '+t('selected');
  $('#bulkCategoryError').textContent='';$('#bulkCategoryDialog').showModal();$('#bulkCategory').focus();
}
$('#bulkCategoryForm').onsubmit=async event=>{
  event.preventDefault();if(bulkCategoryBusy||!bulkCategoryIds.length)return;
  bulkCategoryBusy=true;$('#bulkCategorySubmit').disabled=true;
  try{await api('/api/action',{action:'category',ids:bulkCategoryIds,value:$('#bulkCategory').value});$('#bulkCategoryDialog').close();await refreshAfterMutation();toast(t('categorySaved'))}
  catch(e){$('#bulkCategoryError').textContent=localizedMessage(e.message)}
  finally{bulkCategoryBusy=false;$('#bulkCategorySubmit').disabled=false}
};

function showSettings(){$('#clipboardMonitor').checked=state.settings.clipboardMonitor===true;$('#settingFolder').value=state.settings.folder;$('#workers').value=state.settings.workers;$('#rate').value=state.settings.rate;$('#retries').value=state.settings.retries;$('#officeNote').textContent=t(state.office?'officeYes':state.officeRuntimeMode==='bundled'?'officeMissingBundled':'officeNo');$('#settingsError').textContent='';$('#settingsDialog').showModal()}
async function action(act,value){if(!selected.size&&!['pauseAll','resumeAll'].includes(act))return toast(t('noSelection'));if(act==='remove'&&!confirm(t('removeConfirm')))return;try{await api('/api/action',{action:act,ids:[...selected],value});await refresh()}catch(e){toast(e.message)}}
['add','emptyAdd','menuAdd'].forEach(id=>$('#'+id).onclick=()=>showAdd());['import','menuImport'].forEach(id=>$('#'+id).onclick=()=>showAdd('local'));$('#settings').onclick=showSettings;$('#paste').onclick=manualClipboard;$('#loadList').onclick=()=>$('#listFile').click();$('#listFile').onchange=async e=>{const f=e.target.files[0],generation=addGeneration,revision=++addLinkRevision;e.target.value='';if(f){const value=await f.text();if(generation===addGeneration&&revision===addLinkRevision&&$('#addDialog').open){$('#links').value=value;showClipboardNote('');officialPreview()}}};$('#addDialog').addEventListener('close',()=>{if(!$('#addDialog').open){addGeneration++;addLinkRevision++}});$('#links').addEventListener('input',()=>{addLinkRevision++;showClipboardNote('')});

Object.assign(en,{legacyViewer:'0.5 authorized Scribd viewer print in visible Chrome',legacyViewerHint:'Requires a freely downloadable original PDF; verifies printed pages against that original.',contentSearch:'Search sites',contentSearchDesc:'Find public catalogue records by title or keywords. Download access is checked separately.',contentAll:'All three sites',contentFind:'Search',contentVisibleChrome:'Use visible Google Chrome (temporary signed-out window)',contentIndex:'Use public web index if no official results (sends search phrase to Bing or DuckDuckGo).',contentAdd:'Add selected documents',contentSearching:'Searching public catalogues…',contentNoResults:'No confirmed matching public records returned.',contentSearchError:'Search could not complete.',contentUnverified:'Download availability unverified',contentOfficial:'Official catalogue',contentIndexProvider:'Public web index',contentOfficialLink:'Open official search',contentExternalIndex:'Open public web index',contentBrowserUnavailable:'Browser could not start',contentVisibleChromeStatus:'Visible Google Chrome (requested)',contentChromeWindow:'Native visible window observed',contentNavigationUnavailable:'Official search unavailable',contentResults:'Public records',contentPartial:'Coverage may be incomplete.',contentStatusResults:'Results',contentStatusNone:'No public cards returned',contentStatusUnavailable:'Unavailable',contentStatusDisabled:'Not used',contentOpen:'Open source',contentPodcast:'Open podcast options',contentKindDocument:'Document',contentKindPresentation:'Presentation',contentKindEbook:'E-book',contentKindAudiobook:'Audiobook',contentKindShow:'Podcast show',contentKindEpisode:'Podcast episode'});
Object.assign(ar,{legacyViewer:'طباعة عارض Scribd المصرّح بها في Chrome المرئيّ (0.5)',legacyViewerHint:'يتطلّب ملفّ PDF أصليًّا مجانيّ التنزيل، وتُطابق الصفحات المطبوعة معه.',contentSearch:'البحث في المواقع',contentSearchDesc:'ابحث بالعنوان أو الكلمات المفتاحيّة في السجلّات العامّة. يُتحقّق من إتاحة التنزيل بشكل منفصل.',contentAll:'المواقع الثلاثة',contentFind:'بحث',contentVisibleChrome:'استخدام Google Chrome المرئيّ (نافذة مؤقّتة دون تسجيل دخول)',contentIndex:'استخدام فهرس الويب العامّ عند غياب النتائج الرسميّة (يُرسل عبارة البحث إلى Bing أو DuckDuckGo).',contentAdd:'إضافة المستندات المحدّدة',contentSearching:'جارٍ البحث في الفهارس العامّة…',contentNoResults:'لم تُستردّ نتائج عامّة مطابقة مؤكّدة.',contentSearchError:'تعذّر إكمال البحث.',contentUnverified:'إتاحة التنزيل غير مُتحقَّق منها',contentOfficial:'الكتالوج الرسميّ',contentIndexProvider:'فهرس الويب العامّ',contentOfficialLink:'فتح البحث الرسميّ',contentExternalIndex:'فتح فهرس الويب العامّ',contentBrowserUnavailable:'تعذّر تشغيل المتصفّح',contentVisibleChromeStatus:'Google Chrome المرئيّ (مطلوب)',contentChromeWindow:'تمّ رصد نافذة متصفّح مرئيّة',contentNavigationUnavailable:'البحث الرسميّ غير متاح',contentResults:'السجلّات العامّة',contentPartial:'قد تكون التغطية غير مكتملة.',contentStatusResults:'نتائج',contentStatusNone:'لم تظهر نتائج عامّة',contentStatusUnavailable:'غير متاح',contentStatusDisabled:'لم يُستخدم',contentOpen:'فتح المصدر',contentPodcast:'خيارات البودكاست',contentKindDocument:'مستند',contentKindPresentation:'عرض تقديميّ',contentKindEbook:'كتاب إلكترونيّ',contentKindAudiobook:'كتاب صوتيّ',contentKindShow:'برنامج بودكاست',contentKindEpisode:'حلقة بودكاست'});
let contentGeneration=0,contentBusy=false,contentRecords=null,contentSelected=new Set();
Object.assign(en,{contentQaExport:'Export QA report',contentQaHint:'QA: search one site at a time, visible Chrome on, public web index off. Research Process on Scribd and SlideShare; TED Talks Daily on Everand. Export after all three.'});
Object.assign(ar,{contentQaExport:'تصدير تقرير الاختبار',contentQaHint:'للاختبار: اختر موقعًا واحدًا في كلّ مرّة، فعّل Chrome المرئيّ وألغِ فهرس الويب العامّ. ابحث عن Research Process في Scribd وSlideShare، وعن TED Talks Daily في Everand. صدّر التقرير بعد الاختبارات الثلاثة.'});
// Candidate-only diagnostic: record only the three fixed public test cases.
// No personal queries, queue state, cookies, profile data or document bytes.
const qaQueries={scribd:'Research Process',slideshare:'Research Process',everand:'TED Talks Daily'};
const qaObservations=new Map();
function saveQaObservation(request,data){
  if(!Object.hasOwn(qaQueries,request.platform)||request.query.trim()!==qaQueries[request.platform]||request.visibleChrome!==true||request.index!==false)return;
  const result=data.platforms?.find(x=>x.platform===request.platform);
  if(!result)return;
  const cards=$$('#contentSearchResults .content-result');
  const rendered=cards.map(el=>({title:el.querySelector('.content-result-body strong')?.textContent||'',url:el.querySelector('a[href]')?.getAttribute('href')||''}));
  const rows=result.results.map(r=>({id:r.id,title:r.title,url:r.url,provider:r.provider,availability:r.availability}));
  const b=result.browserEvidence||{};
  qaObservations.set(request.platform,{platform:request.platform,query:request.query,at:new Date().toISOString(),count:rows.length,officialStatus:result.officialStatus,browserStatus:result.browserStatus,browserMode:result.browserMode,browserEvidence:{chrome:typeof b.chrome==='boolean'?b.chrome:null,headless:typeof b.headless==='boolean'?b.headless:null,visibleWindowObserved:typeof b.visibleWindowObserved==='boolean'?b.visibleWindowObserved:null,navigationStarted:typeof b.navigationStarted==='boolean'?b.navigationStarted:null},indexStatus:result.indexStatus,indexAttemptCount:result.indexAttempts?.length??null,warnings:result.warnings||[],renderedExactMetadata:cards.length===rows.length&&rows.every((row,i)=>row.title===rendered[i].title&&row.url===rendered[i].url),records:rows});
  $('#contentQaExport').disabled=false;
}
$('#contentQaExport').onclick=async()=>{
  try{
    const health=await api('/api/health');
    const report={version:health.version,kind:'user-operated-independent-qa',at:new Date().toISOString(),uiPlatform:navigator.platform,search:[...qaObservations.values()],releaseApproval:false,platformCaptureVerified:false};
    const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
    const a=document.createElement('a');a.href=url;a.download='Free-Scribd-Downloader-0.6.16-Independent-QA.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }catch(error){toast(t('contentSearchError')+' '+error.message)}
};

const contentNames={scribd:'Scribd',slideshare:'SlideShare',everand:'Everand'};
const contentKinds={document:'contentKindDocument',presentation:'contentKindPresentation',ebook:'contentKindEbook',audiobook:'contentKindAudiobook',show:'contentKindShow',episode:'contentKindEpisode'};
const contentStatuses={results:'contentStatusResults','no-public-cards':'contentStatusNone','no-results':'contentStatusNone',unavailable:'contentStatusUnavailable',disabled:'contentStatusDisabled'};
function contentSync(){ $('#contentSearchSubmit').disabled=contentBusy;$('#contentAddSelected').disabled=contentBusy||!contentSelected.size; }
function contentEl(tag,value,klass){const el=document.createElement(tag);if(value!==undefined)el.textContent=value;if(klass)el.className=klass;return el}
function contentLink(url,label){const a=contentEl('a',label);a.target='_blank';a.rel='noopener noreferrer';if(!setSafePublicLink(a,url))a.removeAttribute('href');return a}
function renderContentSearch(){
  const box=$('#contentSearchResults');box.replaceChildren();
  if(!contentRecords)return;
  $('#contentSearchStatus').textContent=contentRecords.total+' '+t('contentResults')+(contentRecords.partial?' · '+t('contentPartial'):'');
  for(const result of contentRecords.platforms){
    const section=contentEl('section',undefined,'content-site');const head=contentEl('div',undefined,'content-site-head');
    head.append(contentEl('strong',contentNames[result.platform]||result.platform), contentLink(result.officialUrl,t('contentOfficialLink')));
    if(result.indexUrl)head.append(contentLink(result.indexUrl,t('contentExternalIndex')));
    section.append(head,contentEl('p',t('contentOfficial')+': '+t(contentStatuses[result.officialStatus]||'contentStatusUnavailable')+' · '+t('contentIndexProvider')+': '+t(contentStatuses[result.indexStatus]||'contentStatusDisabled')+(result.indexSource?' ('+result.indexSource+')':''),'muted'));
    if(result.browserMode==='visible-chrome')section.append(contentEl('p',t('contentVisibleChromeStatus')+(result.browserEvidence?.visibleWindowObserved===true?' · '+t('contentChromeWindow'):''),'muted'));
    if(result.browserStatus==='startup-unavailable'||result.browserStatus==='navigation-unavailable')section.append(contentEl('p',t(result.browserStatus==='startup-unavailable'?'contentBrowserUnavailable':'contentNavigationUnavailable'),'muted'));
    if(!result.results.length)section.append(contentEl('p',t('contentNoResults'),'muted'));
    for(const record of result.results){
      const row=contentEl('div',undefined,'content-result');
      if(record.action==='document'){
        const check=contentEl('input');check.type='checkbox';check.checked=contentSelected.has(record.url);check.setAttribute('aria-label',record.title);
        check.onchange=()=>{if(check.checked)contentSelected.add(record.url);else contentSelected.delete(record.url);contentSync()};row.append(check);
      }else row.append(contentEl('span',''));
      const body=contentEl('div',undefined,'content-result-body');
      body.append(contentEl('strong',record.title),contentEl('small',t(contentKinds[record.kind]||'contentKindDocument')+' · '+t(record.provider==='official'?'contentOfficial':'contentIndexProvider')+(record.indexSource?' ('+record.indexSource+')':'')+' · '+t('contentUnverified'),'muted'));
      row.append(body,contentLink(record.url,t('contentOpen')));
      if(record.action==='podcast'){
        const button=contentEl('button',t('contentPodcast'));button.type='button';
        button.onclick=()=>{$('#contentSearchDialog').close();showPodcast();$('#podcastUrl').value=record.url;$('#podcastUrl').focus()};row.append(button);
      }
      section.append(row);
    }
    box.append(section);
  }
  contentSync();
}
function openContentSearch(){if($('#contentSearchDialog').open)return;$('#contentSearchDialog').showModal();$('#contentQuery').focus()}
$('#contentSearch').onclick=openContentSearch;$('#menuContentSearch').onclick=openContentSearch;
$('#contentSearchForm').onsubmit=async event=>{
  event.preventDefault();if(contentBusy)return;
  const generation=++contentGeneration;contentBusy=true;contentRecords=null;contentSelected.clear();$('#contentSearchResults').replaceChildren();$('#contentSearchStatus').textContent=t('contentSearching');contentSync();
  try{const request={query:$('#contentQuery').value,platform:$('#contentPlatform').value,index:$('#contentIndex').checked,visibleChrome:$('#contentVisibleChrome').checked};const data=await api('/api/content-search',request);if(generation!==contentGeneration)return;contentRecords=data;renderContentSearch();saveQaObservation(request,data)}
  catch(error){if(generation===contentGeneration)$('#contentSearchStatus').textContent=t('contentSearchError')+' '+error.message}
  finally{if(generation===contentGeneration){contentBusy=false;contentSync()}}
};
$('#contentSearchDialog').addEventListener('close',()=>{if(contentBusy){contentGeneration++;contentBusy=false;$('#contentSearchStatus').textContent='';contentSync()}});
$('#contentAddSelected').onclick=()=>{
  if(!contentSelected.size)return;const urls=[...contentSelected];$('#contentSearchDialog').close();showAdd('url',true);
  $('#links').value=urls.join('\n');$('#links').dispatchEvent(new Event('input'));$('#links').focus();
};
$$('[data-close]').forEach(b=>b.onclick=()=>$('#'+b.dataset.close).close());$$('[data-action]').forEach(b=>b.onclick=()=>action(b.dataset.action,b.dataset.value));$('#pauseAll').onclick=()=>action('pauseAll');$('#resumeAll').onclick=()=>action('resumeAll');$('#category').onclick=showCategoryDialog;
$('#addForm').onsubmit=async e=>{e.preventDefault();addLinkRevision++;let formats=$$('input[name=fmt]:checked').map(el=>el.value);if(!formats.length){$('#addError').textContent=t('chooseFormat');return}const common={formats,category:$('#jobCategory').value,folder:$('#jobFolder').value,authorized:true,official:mode==='url'&&$('#useOfficial').checked,legacyViewer:mode==='url'&&$('#legacyViewer').checked,imageOcr:mode==='url'&&$('#autoImageOcr').checked?$('#autoOcrLanguage').value:null,paused:$('#addPaused').checked};$('#submitAdd').disabled=true;$('#addError').textContent='';let count=0,duplicates=0;try{if(mode==='url'){const r=await api('/api/add',{...common,urls:$('#links').value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)});count=r.ids.length;duplicates=r.duplicates;$('#links').value=''}else{const files=[...$('#importFile').files];if(!files.length)throw Error(t('selectImport'));for(const f of files){const q=new URLSearchParams({category:common.category,folder:common.folder,authorized:String(common.authorized),paused:String(common.paused)});formats.forEach(fmt=>q.append('format',fmt));const r=await api('/api/import?'+q,f,{'X-Filename':encodeURIComponent(f.name),'Content-Type':'application/octet-stream'});count+=r.ids.length}$('#importFile').value=''}if(count>0){state.settings.folder=common.folder;await refreshAfterMutation()}$('#addDialog').close();filter={kind:'status',value:'all'};queuePage=0;toast(`${t('addedResult')}: ${count}${duplicates?' · '+duplicates+' '+t('duplicates'):''}`);await refresh();render()}catch(e){if(count>0)state.settings.folder=common.folder;$('#addError').textContent=(count?`${count} ${t('addedResult')}. `:'')+localizedMessage(e.message);await refresh()}finally{$('#submitAdd').disabled=false}};
$('#settingsForm').onsubmit=async e=>{e.preventDefault();try{await api('/api/settings',{folder:$('#settingFolder').value,workers:Number($('#workers').value),rate:Number($('#rate').value),retries:Number($('#retries').value),clipboardMonitor:$('#clipboardMonitor').checked}).then(settings=>{if(state.settings.clipboardMonitor!==settings.clipboardMonitor){clipboardEpoch++;clipboardCursor=null;clipboardPending=[];clipboardSignature=''}state.settings=settings});$('#settingsDialog').close();toast(t('savedSettings'));await refresh()}catch(e){$('#settingsError').textContent=e.message}};
$$('[data-pick]').forEach(b=>b.onclick=async()=>{try{const r=await api('/api/pick-folder',{});if(r.folder){const field=$('#'+b.dataset.pick);field.value=r.folder;field.dispatchEvent(new Event('input',{bubbles:true}))}}catch(e){toast(e.message)}});$('#lang').onclick=async()=>{try{await api('/api/settings',{language:lang==='ar'?'en':'ar'});await refresh()}catch(e){toast(e.message)}};$('#theme').onclick=async()=>{try{await api('/api/settings',{theme:state.settings.theme==='dark'?'light':'dark'});await refresh()}catch(e){toast(e.message)}};
for(const id of ['menuDemo','emptyDemo'])$('#'+id).onclick=async()=>{try{await api('/api/demo',{});filter={kind:'status',value:'all'};await refresh();toast(t('addedResult'));render()}catch(e){toast(e.message)}};
$('#menuExport').onclick=()=>{const blob=new Blob([JSON.stringify(state.jobs,null,2)],{type:'application/json'}),link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download='Free-Scribd-Downloader-Queue.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),500)};
$('#menuExit').onclick=async()=>{if(confirm(t('exitConfirm'))){try{await api('/api/shutdown',{});toast(t('stopped'))}catch(e){toast(e.message)}}};
$('.sidebar').onclick=e=>{const b=e.target.closest('[data-kind]');if(b){filter={kind:b.dataset.kind,value:b.dataset.key};queuePage=0;selected.clear();render()}};
$('#rows').onclick=e=>{const tr=e.target.closest('tr[data-id]');if(!tr)return;const id=tr.dataset.id;if(e.target.matches('.rowcheck')||e.ctrlKey||e.metaKey){if(selected.has(id))selected.delete(id);else selected.add(id)}else{selected.clear();selected.add(id)}updateSelection()};
$('#rows').ondblclick=e=>{const tr=e.target.closest('tr[data-id]');if(tr&&!e.target.matches('.rowcheck'))showEdit(tr.dataset.id)};
$('#rows').oncontextmenu=e=>{const tr=e.target.closest('tr[data-id]');if(tr){e.preventDefault();showJobMenu(tr.dataset.id,e.clientX,e.clientY)}};
$('#rows').onkeydown=e=>{const tr=e.target.closest('tr[data-id]');if(!tr||e.target.matches('input,button'))return;if(e.key==='F2'||e.key==='Enter'){e.preventDefault();showEdit(tr.dataset.id)}else if(e.key==='ContextMenu'||(e.shiftKey&&e.key==='F10')){e.preventDefault();const rect=tr.getBoundingClientRect();showJobMenu(tr.dataset.id,lang==='ar'?rect.right-165:rect.left,rect.bottom)}};

$('#selectAll').onchange=e=>{visible().forEach(j=>e.target.checked?selected.add(j.id):selected.delete(j.id));render()};$('#search').oninput=()=>{queuePage=0;render()};$('#sort').onchange=()=>{queuePage=0;render()};$('#queuePrev').onclick=()=>{queuePage=Math.max(0,queuePage-1);render()};$('#queueNext').onclick=()=>{queuePage++;render()};
$('.detail-tabs').onclick=e=>{const b=e.target.closest('[data-tab]');if(b){tab=b.dataset.tab;renderDetails()}};
$('#detailBody').onclick=async e=>{const editing=e.target.closest('[data-edit-job]');if(editing){showEdit(editing.dataset.editJob);return}const b=e.target.closest('[data-open]');if(!b)return;const j=state.jobs.find(j=>selected.has(j.id));if(!j)return;try{if(b.dataset.open.startsWith('confirm-')){if(confirm(t('confirmPrompt'))){await api('/api/action',{action:'confirmOfficial',ids:[j.id],value:Number(b.dataset.open.slice(8))});await refresh()}return}if(['source','official','record','feed'].includes(b.dataset.open)||b.dataset.open.startsWith('candidate-')){const raw=b.dataset.open==='source'?j.source:b.dataset.open==='official'?j.official.url:b.dataset.open==='record'?j.official.recordUrl:b.dataset.open==='feed'?j.podcast.feed:j.candidates[Number(b.dataset.open.slice(10))].url;const u=new URL(raw);if(u.protocol==='https:')window.open(u.href,'_blank','noopener,noreferrer')}else await api('/api/open',{id:j.id,...(b.dataset.open==='folder'?{}:{index:Number(b.dataset.open)})})}catch(e){toast(e.message)}};
window.addEventListener('keydown',e=>{if(contextJobId&&e.key==='Escape')closeJobMenu(true);if(e.ctrlKey&&e.key.toLowerCase()==='n'){e.preventDefault();if(!$('dialog[open]'))showAdd()}});window.addEventListener('resize',()=>{if(tab==='speed')drawChart()});async function poll(){await refresh();setTimeout(poll,state.jobs.length>500?2500:700)}poll();watchClipboard();

