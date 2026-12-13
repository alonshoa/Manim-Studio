# דיזיין #43: שמירת ניסויי Workflow v2 ומדידת משאבים

תאריך: 13.12.2026. סטטוס: הצעת תכנון לסקירה לפני מימוש. אין במסמך טענה שהאיסוף פעיל או שהפיילוט בוצע.

Issue: [#43](https://github.com/alonshoa/Manim-Studio/issues/43), הורה [#34](https://github.com/alonshoa/Manim-Studio/issues/34). תלויות: [#35](workflow-v2-35-agent-runner-he.md), [#37](workflow-v2-37-controller-he.md), [#41](https://github.com/alonshoa/Manim-Studio/issues/41).

## ההחלטה והצורך

נרחיב את מחקר ה־SQLite הקיים כך שניסוי אחד יוכל לכלול את שיחת המפעיל ואת כל ריצות Director, Designer ו־Creator של workflow מוגדר. נשמור את רצף ההחלטות, החוזים שהועברו, התיקונים, הרינדורים והשימוש המדווח, ונייצא חבילת ראיות עצמאית ודוח לפי שלב וסצנה. הדוח יענה: מה ביקשנו לבדוק, מה השתנה, מה אושר, כמה עבודה חוזרת התבצעה, אילו משאבים נצפו ומה חסר כדי להשוות.

הבקר נשאר מקור האמת התפעולי; המחקר הוא projection אופציונלי עם הסכמה נפרדת. אין החלפת runner, הפעלת hooks אצל הסוכנים, backend מדידה שני או UI חדש במסגרת #43. כשל מחקר אינו מפעיל מודל מחדש ואינו משנה אישור תוכן. הוא מופיע כחוסר איסוף שניתן לבדוק.

## בסיס שנבדק בבראנץ׳

הבסיס הוא `77965c7`, בענף `codex/workflow-v2-contracts-controller`. נבדקו קוד הבקר, ה־runner, המחקר והייצוא, וכן פקודות העזרה של `studio`, ‏`studio research` ו־`studio workflow`.

| רכיב קיים | המשמעות למימוש |
| --- | --- |
| `research_schema.py`, גרסה 7 | ledger משותף, אירועים, blobs, sessions, artifacts, החלטות, timers ו־jobs; מרחיבים באמצעות migration עם גיבוי |
| `research_sources.session_id UNIQUE` ו־`ResearchSessions._attach_source` | מחקר מוגבל למקור שיחה אחד; צריך להסיר גם את האילוץ וגם את ההגבלה בקוד ולבדוק את כל מסלולי lifecycle |
| `capture_threads` ו־`capture_receipts` | מצב ו־dedup כבר נפרדים לפי thread; נשתמש בהם לשיחת המפעיל, ללא איחוד transcripts מלאכותי |
| `research_lifecycle.start` | readiness נשען על ספירות מחקר מצטברות; דרוש אימות לפי מקור ו־epoch, במיוחד ל־thread המפעיל המבוקש |
| `agents/usage.py` ו־`agents/audit.py` | נרמול usage קיים, בדיקת scope מול rollout של הריצה המדויקת, baseline ל־resume, null עבור סמנטיקה לא ידועה |
| `agents/codex_cli.py` | hooks כבויים ו־research env מסונן בכוונה; הסוכנים לא יופיעו כמקורות hook. נחבר ראיות דרך adapter בצד Python |
| `workflow_v2/controller.py` | attempts, request/run/thread, approvals, refs, effects ו־generation קיימים; אין journal מחקרי של כל מעבר או חיבור מחקר פעיל |
| `workflow_v2/production.py` | preview משתמש ב־draft; ראיות build נשמרות בהצלחה. דרוש תיעוד start/failure לכל ניסיון וגם חיבור לרינדור סופי בכלי הקיים |
| `research_integrity.py`, `research_jobs.py`, `research_export.py` | snapshot מקובע, pinning, שימור תוכן, ZIP, verifier ו־metadata allowlist קיימים; כולם חייבים להכיר את ההרחבה |

תיעוד #37 מציין פיילוט ממתין לאימות capture. אין להסיק מאותו תיעוד מהו מצב המחקר בשיחה הנוכחית. לצורך כתיבת הדיזיין לא הופעל מחקר ולא נקראו שיחות אחרות.

## מה אפשר לבצע לפני #41

נממש קודם חיבור מחקר, רישום אירועים, שימוש, רינדורים וייצוא על ממשקי #35–#37. feedback הקיים יישמר כמות שהוא עם target מדויק וסיבת התיקון שנמסרה. עד שיש routing מ־#41, שדות `origin_stage`, ‏`impact_scope` ו־`rework_kind` עשויים להיות `unknown`; לא ננחש אותם מהטקסט או מזהות התפקיד.

#41 יוסיף אירועי ניתוב וגרף פגיעה לאותו חוזה telemetry. אפשר לבדוק תשתית ולייצא פיילוט חלקי קודם, אך קבלה מלאה של #43 כוללת הוכחת תיקון ממוקד והשוואת גרסאות מאושרות לאחר חיבור #41. כך #43 עוזר לבחון את הניסוי הנוכחי בלי לטעון שהתלות הושלמה.

## חוזה הניסוי ויחידות ההשוואה

לכל מחקר נרשום `experiment_id` ורוויזיית הגדרה: שאלת/השערת המשתמש, `comparison_group`, ‏`condition`, fixture/קלט ו־hash שלהם, קריטריוני קבלה ומדדי איכות רצויים. אלה נתוני משתמש; אין סיווג אוטומטי של ניסוי או טענה לסיבתיות. ניתן להפעיל איסוף בלי למלא שאלון, ואז הדוח מסמן שהגדרת ההשוואה חסרה.

נשמור mode, policy/model/effort, code revision ו־dirty, role skill hashes, adapter/schema versions ו־packet hashes. טקסטים, קוד ומדיה כפופים למדיניות השימור הקיימת. revision של תנאי ניסוי אינו משנה בדיעבד תנאי שכבר נרשם לריצה.

יחידת חישוב המשאבים היא invocation אחת של runner (`run_id`), יחידת משימת תוכן היא `task_id` עם epoch, ויחידת תוצר היא ref מדויק עם revision ו־hash. resume יוצר invocation חדשה באותו thread; retry עשוי ליצור thread חדש. artifact משותף למספר סצנות אינו הופך את ריצת יצירתו למספר ריצות.

## זהויות ומודל נתונים

נוסיף migration לגרסה 8 עם גיבוי וטרנזקציה בדפוס הקיים. נבנה מחדש את `research_sources` ללא UNIQUE על `session_id`, תוך שימור השורות, ה־UNIQUE על `thread_id` והשיוכים. thread נשאר שייך למחקר אחד; העברתו ההיסטורית למחקר אחר אינה חלק מהפיצ׳ר. מחקרים ישנים ממשיכים לעבוד עם מקור אחד.

האירועים ב־`events` הם היסטוריה append-only; הטבלאות הבאות הן projections שניתן לאמת ולבנות מחדש. כל רשומה נושאת `session_id`, ‏schema version ו־event מקור.

| תוספת | שדות וחוזה עיקריים |
| --- | --- |
| `workflow_research_bindings` | project ID של המחקר, workflow project ID, root מזוהה, workflow ID, store identity, experiment/condition revision, binding ID, consent receipt, capture epoch, first/last generation ומצב. אין זיהוי לפי נתיב בלבד |
| `workflow_research_sources` | source ID, סוג `operator_hook` או `runner`, role, thread ID אם ידוע, request/run/turn IDs, binding וגבול כיסוי. מקור runner יכול להתקיים לפני קבלת thread ID |
| `workflow_research_events` | event ID, binding, kind, workflow generation, local sequence, actor kind, stage/task/scene/epoch, attempt/request/run/thread/turn, command/effect/build IDs, before/after refs, dependencies, evidence refs. אינדקס ייחודי לזהות האירוע |
| `workflow_usage_observations` | observation ID, canonical invocation key, source hash/offset, scope, baseline ref, usage fields, missing reasons, provenance, adapter version ומצב selected/duplicate/conflict/superseded |
| `workflow_quality_reports` | user report ID/revision, scale ID וגרסה, value, scope/ref מדויק, הערה אופציונלית וקישור ל־timing report/interval קיים. תיקון הוא revision חדש |

`workflow_research_events` היא אינדקס/מבט על אירוע ledger, לא העתק תוכן שני. `actor_kind` הוא `agent`, ‏`user` או `orchestrator`; במעטפת ledger ממפים משתמש ל־`human` ומערכת ל־`system` בהתאם לחוזה הקיים. מודל אינו יכול לכתוב approval או user report. קלט controller למודל מתועד כ־`agent.input`, גם אם dialect ה־rollout מכנה אותו הודעת user; הוא אינו prompt אנושי חדש.

binding תקף רק לאחר התאמת project ID/root/store/workflow. מזהים זהים בשני stores אינם מתאחדים. workflow יכול להשתתף במקטעי איסוף עוקבים, אך לא בשני מחקרים פעילים חופפים. שינוי מחקר מחייב binding חדש וגבול גלוי. איסוף שמתחיל באמצע workflow מתעד manifest של refs נוכחיים כ־`baseline_at_bind`; אין להמציא היסטוריה קודמת.

bind הוא handshake עמיד: רשומת `prepared` במחקר עם expected generation, שמירת binding תואם ב־workflow ב־CAS, ואז activation ב־SQLite רק אם session revision/epoch עדיין תקפים. אותו request ID משמש בכל הצעדים. עד activation אין permits או איסוף. crash מאפשר reconcile לקריאת שני הצדדים; צד חסר/סתירה נותנים `binding_pending` או conflict ללא הפעלת איסוף. unbind סוגר permits קודם ורק אחר כך מעדכן את ה־workflow. session שהושהה במהלך handshake אינו מופעל מחדש על ידי retry.

נבדוק גם הנחות של מקור יחיד שאינן אילוץ SQL: למשל fallback reconciliation ב־`research_capture._transcript_item` מחפש כיום תגובה לפי session/turn/text. יש לכלול source/thread/epoch בכל התאמה כדי ששני threads עם turn IDs או טקסט זהים לא יבלעו זה את זה. איסוף שיחת המפעיל ממשיך לדרוש מקור hook מהימן; מקור runner נרשם רק מתוך request/run מאומתים.

## הסכמה, lifecycle וכיסוי

בקשת מימוש #43 אינה הסכמה להפעיל capture. חיבור בפועל משתמש בהסכמה וב־session מנוהל מהתהליך הקיים, ובפקודת bind מפורשת. ההסכמה מציינת שיחת מפעיל, metadata/ראיות ריצות של workflow מסוים, ואפשרות צירוף threads עתידיים שלו. אם scope זה אושר, אין שאלה חוזרת לכל thread. workflow אחר או מקור לא מזוהה אינם מצורפים אוטומטית.

status מחזיר בנפרד consent, session state, binding state, מקור המפעיל המבוקש וכל מקור runner. לכל מקור: `registered`, ‏`observing`, ‏`partial`, ‏`verified_evidence` או `unavailable`, epoch וגבול כיסוי. הסיכום כולל expected/observed runs וחוסרים. ראיית runner מאומתת אינה מאמתת capture של שיחת המפעיל; counts ישנים אינם מאמתים מקור חדש. אפשר להפיק מחקר חלקי ללא מקור מפעיל מאומת, עם האזהרה המתאימה.

| פעולה | התנהגות |
| --- | --- |
| מחקר כבוי או ללא binding | workflow ממשיך עם מצב תפעולי רגיל; אין יצירת ledger, העתקת ראיות או outbox מחקרי |
| bind מפורש | CAS לפי generation של workflow ו־revision של session, רישום consent וגבול קדימה; baseline רק במסגרת ההסכמה |
| pause/finish/disable מחקר | גבול איסוף סמכותי ב־SQLite; כל מקורות המחקר נעצרים לאיסוף, גם runner שעדיין עובד. לא מבטלים את העבודה |
| resume מחקר | epoch חדש וגבולות חדשים לכל מקור; מדלגים על טקסט ואירועים מתקופת ההפסקה |
| pause/cancel workflow | אירוע תפעולי אם האיסוף מורשה; אינו pause/finish של מחקר |
| finish workflow | אינו מסיים מחקר ואינו מייצא; completion/export נשארים מפורשים |
| detach | סגירת binding קדימה; ראיות שכבר נאספו נשארות לפי מדיניות השימור |

אירוע מחקר נכתב רק עם capture permit שנוצר תחת בדיקת lifecycle/epoch באותה טרנזקציית SQLite. אין להסתמך על flag ישן ב־state של הבקר. אין להעביר permit ל־prompt או לתהליך המודל. pause חוסם permits חדשים; אירועים שכבר קיבלו permit לפני הגבול יכולים להימסר באיחור, מסומנים בזמן ההרשאה המקורי ואינם עוברים ל־epoch החדש. ייצוא מציג permits פתוחים/תלויים ולא ממתין להם בלי גבול.

permit הוא הרשאה לאירוע מסוים עם identity וסוג payload מוגדרים, ולא לכל חיי הריצה. הרשאת `run.started` אינה מתירה איסוף תשובה או usage עתידיים; עבורם נדרשת הרשאה חדשה אחרי בדיקת גבולות הריצה. אירוע שכבר הותר לא יכול להתרחב בתוכן בזמן מסירה חוזרת; hash שונה באותה זהות הוא conflict.

ריצה שחוצה pause/finish מסומנת `crosses_collection_boundary`: אין לייבא את הפלט המאוחר או את כלל usage שלה למחקר כמדידה של המקטע המותר. שומרים רק תצפיות חלקיות שכבר הותרו ומסמנים חסר. counter baseline שנלקח בעת resume מחקר משמש רק לתחימת delta עתידי; שימוש מתקופת pause אינו הופך לנתון מחקר. אותו כלל חל על גבולות בתמליל המפעיל ועל פלט שנכתב לפני שנקרא. אין backfill אוטומטי לאחר consent מאוחר.

## רישום עמיד וחיבור לבקר

נוסיף `ResearchTelemetry` בצד Python. בבקר נרשום מעבר יחד עם outbox באותו snapshot אטומי של workflow; לפני רישום מחקרי נדרש permit. במצב כבוי נשתמש ב־no-op adapter. outbox כולל binding/permit/epoch, מזהה אירוע דטרמיניסטי ו־payload מצומצם. ללא permit או אם בקשת permit נכשלת, הפעולה התפעולית יכולה להמשיך, אך לא נוצר עותק מחקרי של תוכן; status מציג `telemetry_degraded` וגבול חסר.

מפתח האירוע הוא `(binding_id, workflow_id, generation, local_sequence, kind)`; עבור ראיות worker גם `(binding_id, run_id, observation_id)`. drain מעביר ל־ledger בטרנזקציה עם UNIQUE/receipt, ומאשר outbox רק אחרי commit. crash אחרי commit ולפני ack גורר מסירה חוזרת ללא כפל. crash אחרי permit ולפני snapshot משאיר permit ללא אירוע; reconcile מסמן missing/unused ולא ממציא transition. הסדר נקבע לפי generation/sequence ו־source sequence, ולא לפי זמן ההגעה בלבד.

אין טרנזקציה משותפת בין SQLite לקובץ workflow ואין הבטחת איסוף מלא בזמן כשל אחסון. מציגים pending count, oldest pending, last error ו־generation watermark; אין חיווי “נשמר” לפני ack. drain/reconcile אינם מפעילים `advance`, מודל או render/apply. נעילות קצרות: בדיקת permit ב־SQLite ושחרור, snapshot תחת workflow lock ושחרור, drain ל־SQLite. אין החזקת שני locks יחד ואין daemon חדש; משתמשים בפקודות וב־jobs הקיימים.

נרחיב את runner עם observer בצד ההורה/worker עבור request/start, ‏thread discovery, terminal usage ופרסום ראיות. זהו שינוי תצפיתי ללא שינוי ב־`ExecutionPolicy` וב־no-tools. preregistration של request לפני dispatch מקשר thread שמתגלה לאחריו; restart מוצא run דרך `lookup(request_id)`. כשל לפני thread ID נשמר כ־attempt עם thread חסר. מקור runner אינו תלוי ב־hooks ב־workspace המבודד.

| נקודת רישום | ראיות |
| --- | --- |
| task/attempt נוצר, dispatch, resume/retry, needs-context, terminal | dependencies, epoch, packet/skill/schema hashes, request/run/thread, error/status; גם failed או superseded נספרים כצריכה |
| artifact proposed/imported/approved | ref+hash ו־actor, dependencies, approval command, preview hash; approval ו־apply outcome הם שני אירועים |
| feedback/revise/reject, invalidation/rollback | exact target, before/after approved refs, feedback ID, requested stage, מקור הסיווג, supersedes/caused-by; unknown נשאר גלוי |
| render start/finish/failure | invocation/build ID, source/candidate checksum, target, profile/settings, reason `preview/final/retry`, status, artifacts וזמן נצפה |
| apply/recover/abandon | effect ID, expected/result checksum, status/uncertainty והראיות שנבדקו; אישור אינו מוכיח הצלחה |
| החלטת משתמש/איכות/זמן | actor מפורש, refs שנבדקו, report/interval revision; אין מאמץ אנושי מתוך פערי timestamps |

כדי לכלול rerender סופי, פקודות render/build/export הקיימות יקבלו context אופציונלי ומאומת של binding/workflow/task/ref. מסלול authoring רגיל נשאר ללא שינוי. פעולה בלי context לא תשויך לפי שם סצנה בלבד; הדוח מציג final render לא מקושר/לא נצפה. אין שיוך בדיעבד אוטומטי. wrapper של build אינו render נוסף: ילדיו הם ניסיונות הרינדור, וההורה מספק wall span בלבד. לכל ניסיון חדש ID לפני ההפעלה, גם כשלא נוצר build תקין.

## חשבונאות שימוש ומניעת כפל

נשתמש ב־`account_usage` הקיים ונרחיב את ראיותיו לשמירת source hashes וגבולות turn. אין חישוב tokens מגודל packet; actual usage ו־context budget נפרדים. אין המרה לעלות כספית בלי מקור מחיר והחלטה נפרדים.

1. מחברים observation ל־invocation לפי request/run ובמידת האפשר thread+turn מאומתים. ללא זהות משותפת לא מאחדים לפי timestamp/טקסט; שומרים unresolved ומחריגים מהסכום המאוחד.
2. `usage.json` הוא תוצאת נרמול; `turn.completed` ו־rollout שלו הם ראיות לאותה צריכה, לא צריכות נוספות. hook/MCP שמתאר פעולה זו הוא alias. משאבי שיחת המפעיל מוצגים בנפרד מהסוכנים, עם usage חסר אם אין מתאם מאומת עבורה.
3. counter מצטבר נותן delta רק כש־scope, baseline והסדר הוכחו באותו thread ובגבול מותר. missing baseline, reset, turn עמום או סתירה נותנים null+reason. sample זהה הוא duplicate; samples מתפתחים בסדרה מזוהה הם superseded; סתירה ללא סדר סמכותי היא conflict. אין בחירת max שמסתירה בעיה.
4. לכל invocation נבחרת תצפית חשבונאית אחת לפי adapter ממוספר: נרמול runner עם ראיית scope מאומתת, או מקור חלופי לאחר reconciliation מוכח. חלופות נשמרות עם decision/provenance. אין סכימת מקורות חלופיים או ערבוב שדות לא תואמים.
5. ריצות nested בעתיד צריכות parent run ו־usage scope של inclusive/exclusive. ב־#35 nested agents כבויים; אם מופיעים נרשום `unexpected_nested_usage` ולא נסכום הורה וילד חופפים. ‏MCP/tool action אינו קריאת מודל נוספת ללא ראיית invocation נפרדת שאינה כלולה בהורה.

| מדד | כלל |
| --- | --- |
| input / cached input | מונים מדווחים והסמנטיקה המאומתת שלהם; אפס רק אם נמדד אפס |
| uncached input | input פחות cached רק כששניהם ידועים, cached הוא subset לפי חוזה adapter, וההפרש תקין; אחרת null |
| output / reasoning | בנפרד עם `reasoning_is_output_subset` כ־true/false/null מהמקור; אין להוסיף reasoning ל־output כולל |
| quota observation | יתרה/מגבלה/חלון ו־timestamp רק אם נחשפו במקור מורשה. תצפית מצב, לא מדד מצטבר ולא חיסור שמיוחס לריצה; כרגע #35 מחזיר null |
| aggregate | `known_sum`, ‏`known_count`, ‏`expected_count`, ‏`missing_count`, conflict count ו־coverage לכל שדה; total מלא רק אם כל הריצות בהיקף פתורות |

דוגמת acceptance: invocation ראשונה מדווחת cumulative input=100, cached=20, output=30; resume באותו thread מדווח cumulative input=160, cached=35, output=50, עם baseline מאומת. השנייה תורמת 60/15/20 והסכום 160/35/50, עם uncached=125. replay של hook/MCP אינו משנה אותו. reasoning=5 בשנייה, אם הוא subset מאומת, אינו הופך את output שלה ל־25. baseline חסר משנה את התרומה ל־null, לא ל־160 או ל־0.

## זמן, תיקונים ואיכות

נציג בנפרד זמן invocation מונוטוני של runner, queue wait אם נצפה, זמן render, span קלנדרי של שלב וזמן משתמש מאושר. סכום זמני ריצות אינו wall time כאשר יש חפיפה. בלי מונוטוני משותף לאחר restart נציג זמן חלקי/לא ידוע או wall estimate מזוהה, בלי לטעון למדידה מדויקת.

נשתמש ב־`research_time` ל־active time: interval/report עם scope מפורש, lease ו־correction. זמן ללא שלב נשאר unallocated; אין לחלקו לפי tokens. retrospective report אינו מתווסף לטיימר חופף ללא reconciliation הקיים. authoring, classification ו־waiting נפרדים.

כל תיקון מקושר ל־feedback ול־revisions ששינה. `rework_kind` הוא `semantic`, ‏`technical`, ‏`mixed` או `unknown`; מקורו user או routing מאושר מ־#41, לצד observation טכני כגון `render_failed`. אין להסיק סיבה סמנטית מכשל רינדור או כשל איכות משינוי Intent. retry תשתיתי נרשם בנפרד מתיקון תוכן; rerender ללא שינוי ref אינו revision חדש.

attempts מקבלים `caused_by_feedback_id` או `retry_of_attempt_id`. ריבוי גורמים נשמר כרשימה ואינו משכפל tokens. “מספר תיקונים” הוא מספר feedback cycles ייחודיים; revision count ו־attempt count נפרדים. איכות היא דיווח משתמש עם rubric/scale מזוהה ו־ref שנבדק, למשל דיוק, בהירות ועקביות חזותית; אין ציון מלאכותי מהצלחה טכנית. scope משותף למספר סצנות מופיע כ־shared ללא שכפול עלותו בכל סצנה.

## ייצוא והשוואה

נרחיב snapshot/jobs/pinning/integrity הקיימים, כולל projections החדשים. לפני snapshot נאפשר reconcile/drain מפורש; pending או source unavailable אינם חוסמים ייצוא חלקי עם finding. snapshot קושר `snapshot_seq` ל־workflow generation watermark ולמצב outbox שנצפה. שינויים מאוחרים מסומנים stale ואינם נכנסים לחבילה קיימת.

חבילת workflow חדשה תהיה `export_version=2`, עם `workflow_schema_version=1` ו־`aggregation_version=2`; verifier/restore חדשים יתמכו גם ב־v1 וגם ב־v2. ייצוא legacy ללא נתוני workflow נשאר v1 עם מבנה והתנהגות קיימים. קורא v1 ישן ידחה v2 כגרסה לא נתמכת. אין שינוי של JSONL legacy שאינו scoped.

| קובץ חדש | תוכן |
| --- | --- |
| `workflow/manifest.json` | ניסוי/תנאים, bindings, scope/epochs, watermarks, versions ומגבלות |
| `workflow/events.jsonl` | refs, handoffs מאושרים, החלטות, feedback, effects ורינדורים; קישורים לאירועי ledger |
| `workflow/runs.jsonl` | run/thread/turn, status, usage שנבחר, raw observation refs ו־dedup/conflict decisions |
| `workflow/coverage.json` | expected/observed, permits/outbox חסרים, גבולות pause, missing reasons ותוכן omitted/purged |
| `summaries/workflow.json` | נתונים לפי workflow, stage, scene ו־shared scope, עם baseline/final refs |
| `summaries/workflow.csv` | השוואה שטוחה עם coverage ו־denominators לצד known sums; null כתא ריק עם reason נלווה |

כל member נכלל ב־manifest checksums. full export שומר evidence slices מצומצמים לריצה/turn, artifacts וחוזים תחת מדיניות השימור. אין העתקה גורפת של auth home או transcript של thread משותף. הראיות כוללות source format/version, offsets/hash וגבול מדידה ל־reconciliation עצמאי. bytes מחוץ ל־scope/epoch לא מצורפים. מקור משתנה או חסר נותן finding; גרסה חדשה אינה תחליף לראיה הישנה.

metadata export משתמש ב־allowlist ייעודי ובבדיקות השחרה: מזהים, מונים, קודים ו־hashes בלבד; בלי prompts, תשובות, feedback text, קוד, נתיבים אישיים ותוכן rubric חופשי. CSV אינו כולל טקסט משתמש חופשי; גם condition יוצג במזהה בטוח. החבילה ניתנת לאימות מבני אך לא לבדיקת raw text שלא נכלל. חוסרים אינם מוצגים כפגם checksum.

בכל scope הדוח מציג תנאי ניסוי וגרסאות, approved baseline/final, invocations והצלחות/כשלים, תיקונים לפי סוג, renders לפי profile/reason, known token sums עם כיסוי, זמני מערכת, active time ואיכות מדווחת. intent/design/style משותפים מופיעים בשורות shared; סכימת scene rows לבדן אינה עלות workflow. אין אחוז “חיסכון” כשהתנאים/הכיסוי אינם בני השוואה. אפשר להשוות ידנית חבילות לפי חוזה ממוספר בלי קריאות מודל.

## ממשקים מוצעים ומפת מימוש

זהו תחביר מוצע, שאינו CLI זמין כיום: `studio workflow research bind/status/sync/unbind`, עם workflow ID ו־store מפורשים. mutations דורשות command/request ID, generation ו־session revision צפויים לפי החוזה שלהן. `bind` מקבל session ID, consent scope, operator thread ID אם כלול והגדרת ניסוי אופציונלית. `status` קורא בלבד; `sync` מוסר ראיות מורשות ומבצע reconciliation ללא dispatch. הגדרת ניסוי ודיווח איכות יהיו פעולות research RPC עם revisions ו־idempotency. pause/resume/finish/export נשארים בשירות המחקר הקיים, עם הרחבת סטטוס כל המקורות.

| שלב | קבצים ותוצר |
| --- | --- |
| 1: contracts/migration | `research_schema.py`, ‏`research_sessions.py`, ‏`research_lifecycle.py`, ‏`research_capture.py`: ריבוי מקורות, binding/permits, source readiness וגבולות epochs |
| 2: telemetry | מודול חדש `workflow_v2/telemetry.py`, הרחבת `store.py`/`controller.py`, observer ב־`agents/worker.py`: outbox, transition/terminal evidence ו־recovery |
| 3: accounting/effects | `agents/usage.py`/`audit.py`, ‏`workflow_v2/production.py` ושירותי render/build/export: source slices, dedup, ניסיונות כושלים וסופיים |
| 4: analysis/export | מודול חדש `research_workflow.py`, הרחבת `research_integrity.py`, ‏`research_jobs.py`, ‏`research_export.py`: projections/snapshots, v1/v2 verification, summaries ו־metadata filters |
| 5: operator flow | CLI/RPC, דוגמת ניסוי ב־`scripts/workflow_v2_pilot.py`, חיבור לאירועי #41, walkthrough ודוח פיילוט |

state של workflow קיים דורש migration ממוספר וברירות מחדל כבויות ל־telemetry; workflows ישנים לא הופכים לנאספים. policy/adapter versions ננעלים לכל epoch. שינוי סכמת usage מחייב גרסה ו־projection חדש מהראיות המקוריות ללא שכתוב היסטוריה. קודי שגיאה עיקריים: `research_binding_conflict`, ‏`research_scope_mismatch`, ‏`research_epoch_closed`, ‏`telemetry_pending`, ‏`source_unverified`, ‏`usage_conflict`, ‏`usage_scope_unknown`.

## קבלה והוכחת שימושיות

| דרישת #43 | בדיקות וראיות נדרשות |
| --- | --- |
| ריבוי threads ו־reconciliation | מפעיל ושלושת התפקידים, resume ו־retry; זהות run מול מקור, duplicate hook/MCP/runner, replay אחרי restart, nested overlap וסירוב למקור זר |
| usage וחוסרים | דוגמת המונים, scope לא ידוע, baseline חסר, reset, inconsistent cache, reasoning subset לא ידוע, quota חסר ו־failed/cancelled run; missing אינו אפס |
| consent/lifecycle | מחקר כבוי, scope מוגבל, bind באמצע, pause במהלך run/render, השלמה מאוחרת, resume/finish, מקור חדש ו־thread מפעיל שונה למרות ספירות עבר; אין backfill |
| עמידות | crash לפני/אחרי permit, snapshot ו־ledger commit, DB locked/disk full, lost handle, concurrent sync וייצוא בזמן pending; ספירת runner/render calls מוכיחה שאין replay |
| revisions/decisions/renders | approvals מדויקים, invalidation, last approved נשמר, apply failure/recovery, draft failure, final rerender ו־wrapper/child dedup; #41 מוכיח סצנה לא מושפעת ללא rework |
| זמן ואיכות | חפיפות, restart ללא clock continuity, timer/report correction, זמן לא משויך ואיכות חסרה/corrected; אין המתנה כ־active time |
| export/compatibility | v7→v8 שומר מזהים וקישורים וגיבוי, v1 עדיין verify/restore, v2 עצמאי ללא DB/runner, corruption/missing evidence/metadata redaction; אותו snapshot נותן אותו summary |

נריץ suites של runner, workflow, research sessions/capture/lifecycle/artifacts/time/integrity/export ובניית docs. בדיקות דטרמיניסטיות אינן פיילוט אמיתי. זהו תכנון תשתית תוכנה; פיילוט יצירת תוכן ידרוש בחירת Guided/Flexible מפורשת לפי Creator, הסכמה נפרדת למחקר ואישורי תוכן/סיום/ייצוא.

הפיילוט יהיה workflow קטן עם שתי סצנות, לבדיקת תיקון מקומי מול עבודה שלא הושפעה. נרשום מראש שאלה ותנאי ניסוי, mode/model/fixture וקריטריונים, נאמת שיחת מפעיל ו־binding, ונריץ Intent → Design → Production. נכלול feedback סמנטי ותיקון טכני ממוקד עם מקור סיווג מפורש, resume, restart של המפעיל ו־preview/final rerender. pause/resume מחקר יתועד כגבול מדידה עם חוסר מכוון שאינו נבלע בסכומים. תקציב invocations/זמן יוגדר לפני ההפעלה; אין יצירת כשל יקר כדי למלא checklist.

אחרי אישורי המשתמש לסיום ולייצוא נאמת את ה־ZIP בכלי העצמאי ונשמור דוח עם experiment/workflow/session IDs, refs, run/thread/turn/build IDs, usage מול source evidence, חוסרים ודוגמת השוואה לפי שלב וסצנה. אם מקור המפעיל אינו מאומת או #41 חסר, זהו פיילוט חלקי והקריטריון נשאר פתוח. פיילוט יחיד מוכיח שימושיות ו־tracing, לא שיפור איכות או חיסכון.

**Go למימוש:** סקירת חוזי הזהות, ההסכמה, האיסוף והייצוא במסמך זה לפני שינוי runtime. **סגירת #43:** בדיקות ו־pilot אמיתי מראים שניתן להסביר כל תרומה לסכום, לעקוב מהחלטת משתמש לגרסה ולרינדור, ולהצביע על כל נתון חסר; הכיסוי והתאימות מאומתים. אין לסגור על סמך counters בדויים, binding בלבד או ZIP שעבר checksum בלי reconciliation.
