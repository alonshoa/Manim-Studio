# תוכנית השלמה למימוש המשותף של #41 ו־#43

תאריך: 15.12.2026. סטטוס מעודכן: שלבי הקוד מומשו מקומית, ובדיקות ההשלמה עברו; הפיילוט בשלב 7 ממתין לשיחה החדשה. תוצאות הרגרסיה וכשלי הבסיס מופיעים ב־[דוח הקבלה](../workflows/workflow-v2-41-43-acceptance-he.md). תיאור נקודת המוצא להלן נשמר כתיעוד הבסיס שלפני ההשלמה.

מסמך זה משלים את [הדיזיין המשותף](workflow-v2-41-43-revisions-research-he.md) ואת [מדריך ההפעלה המקומי](../workflows/workflow-v2-revisions-research.md). הוא מפרט את העבודה שנותרה בקוד, את סדרה ואת הראיות הנדרשות לסגירת שני ה־issues. אין צורך לכתוב מחדש את הבקר או להחליף את תשתית המחקר הקיימת.

## נקודת המוצא

המימוש המקומי כולל cases, ניתוב מפורש, תוכניות השפעה, editions, שימוש חוזר, rollback, delivery guards, חיבור מחקר, archive, usage, CLI/RPC וייצוא v2. אלה נמצאים עדיין ב־working tree; שני הקומיטים האחרונים בבראנץ׳ הם קומיטי תכנון, לא קומיטי מימוש.

בסקירה האחרונה הורצו 22 בדיקות אינטגרציה חדשות: **20 עברו ו־2 נכשלו**, במסלול המחקר. התקבל `workflow_observation_conflict` בארכוב נכס משותף לכמה מהדורות; בדיקת איכות/זמן נעצרה לפני שהגיעה לאימות הייצוא. לכן אין עדיין הוכחה עדכנית שהמסלול הזה שלם. קומפילציה, בניית docs ו־diff check עברו. הרגרסיה הרחבה הקודמת הסתיימה ב־409 passed, ‏3 failed, ‏1 skipped; אינה אישור למצב הקוד לאחר כל השינויים האחרונים.

הפערים העיקריים בקוד שנבדק:

- זהות `edition-asset:<sha>` משותפת לתוכן זהה, אך fingerprint כולל `edition_id` משתנה. אותו דפוס עלול להשפיע גם על source או preview זהים שמקושרים ל־ref/build חדש.
- `expected_count` מחושב מתצפיות usage שהגיעו, בלי universe עצמאי של הריצות הצפויות. גם רשימת תצפיות ריקה מחזירה כרגע `coverage: observed`.
- רשימת pending של הבקר אינה חלק מחוזה הכיסוי המקובע בייצוא. תקינות ZIP לבדה אינה מוכיחה שכל ראיות הניסוי נשמרו.
- גרף ההשפעה שמרני ברמת scene/shared payload; selectors, רמות ודאות וחוזה consumption מפורט עדיין אינם ממומשים במלואם.
- מנגנוני recovery קיימים, אך נדרשות בדיקות משותפות נוספות לקריסות, גבולות איסוף, rollback וקישור לארכיון.

## סדר הביצוע וה־checkpoints

| שלב | תוצאה | תלות | תנאי מעבר |
| --- | --- | --- | --- |
| 0 | בסיס השוואה ומפת קבלה | אין | כל כשל נוכחי משויך לתרחיש ולגרסת קוד |
| 1 | ארכוב חוזר ללא התנגשות ואובדן קשרים | 0 | שתי הבדיקות הנכשלות חוזרות לעבור, ובדיקות זהות חדשות עוברות |
| 2 | חשבונאות וכיסוי מול ריצות צפויות | 1 | ריצה חסרה לחלוטין אינה נעלמת מהמכנה או מסומנת ככיסוי תקין |
| 3 | snapshot מחקרי עמיד עם גבולות איסוף | 2 | export מתאר במדויק pending, gaps ו־watermarks גם אחרי קריסה/pause |
| 4 | גרף consumption ושימוש חוזר לפי הדיזיין | 1 | תוכן שלא הושפע נשמר על סמך ראיות; unknown אינו עובר אוטומטית |
| 5 | חיבור מלא של revision/rollback/delivery לארכיון | 3, 4 | תרחישי קצה עוברים בלי עקיפת אישור, דריסת שינוי חיצוני או replay |
| 6 | רגרסיה וחבילת מסירה לקוד | 5 | אין כשל חדש בלתי מוסבר; מפת הקבלה והתיעוד מעודכנים |
| 7 | פיילוט אמיתי וקבלה משותפת | 6 | ראיות שימוש, תוכן, משאבים וסקירת משתמש באותו ניסוי |

שלבים 1–3 הם תנאי למוכנות ניסוי שמסתמך על שמירת תוכן. פיילוט לסגירה המשותפת של #41 ו־#43 מחייב גם את שלבים 4–6. אין לקדם פיילוט חסר כתחליף להשלמת הקוד.

## 0. לקבע בסיס ולמפות את החסר

נשמור את כל השינויים המקומיים ואת מחיקת מסמך #43 הישן. נרשום hash/diff של בסיס העבודה ותוצאות בדיקה טרם התיקונים, בלי להציג את ה־working tree הקיים כקומיט מאומת.

ניצור מפת קבלה לפי סעיפי שני ה־issues: דרישה, קוד נוגע, בדיקה, תוצאה, ראיה אוטומטית או ידנית וחסם. בדיקה שלא הגיעה ל־assertion שלה בגלל כשל קודם תסומן blocked, לא passed. שלושת כשלי הרגרסיה הקודמים ייבדקו בנפרד מהכשלים החדשים; אין לשנות ציפיית בדיקה רק כדי להסתיר regression.

קבצים עיקריים: `tests/test_workflow_revisions_research.py`, בדיקות `workflow_v2`/`research`, ודוח קבלה חדש לצד מדריך ההפעלה.

## 1. להפריד תוכן משותף ממופע השימוש בו

נגדיר שתי זהויות נפרדות:

| זהות | משמעות |
| --- | --- |
| Content hash | bytes בלתי משתנים; עותק פיזי אחד בארכיון הקיים לכל SHA |
| Evidence association | הקשר של אותם bytes ל־binding/edition/ref/task/run/build/path/role מסוימים |

מזהה association ייגזר מההקשר המלא והיציב של המופע. fingerprint של association קיים חייב להישאר זהה ב־retry. אותו תוכן במהדורה או build אחרים ייצור association נוסף שמצביע לאותו blob. שימוש בשם הקובץ או ב־SHA בלבד כמזהה אירוע אינו מספיק כשיש metadata משתנה.

נבצע audit לכל namespaces ב־`telemetry.sync`, ‏`RunObserver` ו־`observe_delivery`, ובפרט `edition-asset`, ‏`source`, ‏`preview`, ‏`request` ו־`run-content`. לא נסתפק בהוספת edition ID בנקודה אחת. תיקון association לא ישכתב אירוע היסטורי ולא יחזיר תוכן שנמחק במפורש באמצעות purge. נתונים ישנים ייקראו כגרסה מזוהה; קישור שלא ניתן לשחזר יישאר unknown.

קבצים: `workflow_v2/telemetry.py`, ‏`research_workflow.py`, ובמידת הצורך projections/schema/export.

**בדיקות קבלה:** נכס זהה בשלוש מהדורות; אותם bytes בשני paths; source זהה בשני refs; preview זהה בשני builds; sync חוזר ו־restart. מספר הקשרים יהיה נכון, ה־blob לא ישוכפל, ולא ייווצר conflict. אותו association עם bytes אחרים עדיין יידחה. בדיקות quota/repair/purge יוודאו שלא הוחלשה מדיניות השימור.

## 2. לבנות את המכנה לפני סיכום המדדים

נוסיף manifest של attempts/requests צפויים, הנשען על יומן הבקר ועל runner registration, בנפרד מתצפיות usage. הוא יישמר במסגרת האיסוף המורשה ויקובע בחבילת המחקר. לפני dispatch קיים request ID; run/thread/turn עשויים להתגלות מאוחר יותר ולהתקשר אליו בלי להיספר מחדש.

נבחין בין prepared שלא נשלח, dispatch שהתרחש או שתוצאתו עמומה, run רשום, invocation שנצפתה ותוצאה terminal. ביטול מוכח לפני dispatch אינו צריכת מודל; סיום עמום אינו אפס tokens. נשמור counts נפרדים במקום להכריח את כל המצבים למספר יחיד.

reconciliation יחבר את רשימת הצפויים לתצפיות שנקלטו, ויחזיר לכל מקור/שדה: expected, observed, missing, conflict, known sum והסיבה לחסר. resumed invocation ו־retry נשארים attempts נפרדים; מקורות חלופיים לאותה invocation אינם מצטרפים לסכום. cached/uncached/output/reasoning/quota ישמרו את סמנטיקת #35 ואת provenance שלהם.

כיסוי המחקר יהיה רב־ממדי: אירועים תפעוליים, שיחת מפעיל, streams, תוכן, שימוש ורינדורים. זמן ואיכות מדווחים יסומנו כמידע אופציונלי חסר כשלא נמסרו. סיכום כולל לא יעלים dimension חסר. `not_started` מותר רק כשיש manifest אמין שמוכיח שאין ריצות צפויות; בלי ראיה כזו המצב הוא unknown, ולא כיסוי תקין.

קבצים: `research_workflow.py`, ‏`workflow_v2/controller.py`, ‏`workflow_v2/telemetry.py`, runner observer ו־export/integrity.

**בדיקות קבלה:** run רשום ללא usage event; worker שמת לפני סיום; lost handle; בקשה שבוטלה לפני dispatch; terminal failure; resume עם baseline חסר; duplicate sources; counter reset; conflict; רשומה ריקה עם/בלי expected manifest; מקור מפעיל שאינו מאומת למרות usage מלא. ה־CSV וה־JSON יתנו אותם מכנים ואותם חוסרים.

## 3. להשלים גבול שימור וייצוא עמיד

נגדיר חוזה מפורש ל־sealed evidence, ל־outbox ול־ack. הרשאה שניתנה בתחילת run אינה הרשאה לתוכן עתידי לא ידוע. מסירה מאוחרת תותר רק עבור payload ו־bytes שקובעו והורשו לפני סגירת epoch; קריאת קובץ חי לאחר pause אינה מסירה חוזרת של ראיה קודמת.

נשמור generation/event sequence של הבקר, last durable sequence לכל מקור, ack watermark, expected manifest ו־pending/gap descriptors. יצירת export תבצע reconciliation מורשה ללא מודל/render, ואז תקבע snapshot עם גבולות אלה. אם workflow משתנה בזמן הקיבוע, נבצע retry מוגבל או נסמן boundary לא מאומת; אין הבטחת transaction משותף לקובץ state ול־SQLite.

חבילת מחקר חלקית עדיין ניתנת לייצוא, אך `coverage.json`, הסיכומים ודוח integrity יתארו אותה באופן עקבי. אין לקבוע completeness מתוך usage בלבד. status/export יקראו את מצב ה־artifact העדכני, כולל purge, ולא יסתמכו על `retained` היסטורי שכבר אינו נכון. readiness תחסום עבודה תלויה רק כשנבחר איסוף נדרש ובהתאם למדיניות; היא לא תפעיל מחדש פעולה כדי לתקן ארכיון.

נבדוק גם recovery של binding שנשאר prepared, תחילת איסוף באמצע workflow, החלפת epoch וטעויות אחסון. schema/projection/export/aggregation versions יעודכנו לפי השינוי בפועל, עם migration מגובה ותאימות קריאה ל־v1/v2; אין להקצות גרסה חדשה רק בשם המסמך.

קבצים: `workflow_v2/store.py`, ‏`telemetry.py`, ‏`research_workflow.py`, ‏`research_schema.py`, ‏`research_integrity.py`, ‏`research_jobs.py`, ‏`research_export.py` ו־`agents/worker.py`.

**בדיקות קבלה:** crash לפני/אחרי state commit, ledger commit ו־ack; double delivery; pause בין commit ל־sync; סיום מחקר עם spool תלוי; resume ללא backfill; DB locked/disk full; purge בזמן export עם pins; export בזמן pending; וקריאת full export בסביבה נקייה ללא stores מקוריים. ספירת invocations/effects תוכיח שאין replay.

## 4. להשלים את גרף ה־consumption

נוסיף חוזים ממוספרים ל־DependencyNode/Edge, ‏DesignAssembly, ‏consumed selectors ו־ReuseAttestation. nodes ייצגו objectives, shared narrative/style, נכסים, scene specs, continuity ומקורות קוד. edges יכילו סוג תלות ו־confidence מסוג declared/verified/unknown.

selectors יהיו IDs ושדות schema מורשים, לא JSONPath חופשי. ה־ContextBuilder יפיק projection ו־manifest של התוכן שנמסר בפועל. אי אפשר להכריז ששדה לא נצרך כאשר כל המסמך הכולל אותו עדיין הוזרק למודל. provenance של artifact ישן נשמר; תקפות במהדורה חדשה תיבדק מול consumption fingerprints ו־attestation נפרד.

נחבר את selectors ל־prospective impact plan ול־actual diff. שינוי Shared יפגע בצרכנים שלו; שינוי Intent יחייב Design impact review. unknown יישאר review-required, ו־shared file/helper יישאר coupled עד שיש ראיות לעצמאות. נגדיר schemas גם לישויות case/plan/edition, במקום להסתפק באובייקטים חופשיים בתוך state.

migration של workflow קיים תשמר refs ואישורים היסטוריים, אך לא תייצר בדיעבד selectors או ראיות consumption שלא נאספו. בשלב המעבר יישמר fallback שמרני; הוא לא יתואר כשימוש חוזר ממוקד מאומת.

קבצים: `workflow_v2/contracts.py`, ‏`dependencies.py`, ‏`artifacts.py`, ‏`context.py`, ‏`revisions.py`, ‏`controller.py`, ‏`store.py` ו־role adapters.

**בדיקות קבלה:** שינוי beat ב־A משמר B בלתי תלויה; שינוי objective משפיע על הצרכנים המתאימים; שינוי style/asset משותף; שינוי order/continuity; helper לא ידוע; selector לא מורשה; declaration שאינו תואם packet; actual diff שחורג מה־plan; ומניעת שימוש באישור או attestation ישנים. במקרי reuse תקינים ייבדקו refs, קוד, מדיה ומספר קריאות מודל/render בפועל.

## 5. להשלים תרחישי revision, rollback ו־delivery משותפים

נבדוק את כל ההגנות על קוד, נכסים ו־config באופן אחיד: שינוי חיצוני לפני הכנת plan, בין plan לאישור ובין אישור להחלה. שינוי חיצוני אינו הופך ל־rollback base מורשה בלי החלטה וסקירה מפורשות. rollback חלקי חייב closure עקבי, ומהדורה קודמת אינה מוכיחה שהקוד בפרויקט כבר הוחזר.

נשלים מקרים של הסלמת Creator, feedback היסטורי, שני cases חופפים ותיקון ששינה את היקפו בפועל. במקרה של apply רב־קבצי או asset restore שנקטע, נשמור progress והבחנה בין approved, applied ו־uncertain. delivery לא ירוץ מתוך בחירה חלקית או stale; build שהסתיים בכשל ידווח ככשל גם ב־CLI/RPC.

נגדיר recovery שימושי ל־delivery שהתחיל לפני קריסה: חיפוש רק באמצעות effect/build IDs וראיותיהם, אימות source/output hashes ואישור התוצאה הידועה. ללא ראיה מספקת נשארים uncertain ומבקשים החלטה מפורשת; אין rerender עיוור. כל החלטה, rollback ו־final rerender ייקשרו ל־case/edition ולארכיון המחקר באותם מזהים.

קבצים: `revisions.py`, ‏`controller.py`, ‏`production.py`, ‏`delivery.py`, ‏`builds.py`, CLI/RPC והאיסוף.

**בדיקות קבלה:** rollback של code בלבד, asset/config בלבד וקבוצה coupled; external edits בשלוש נקודות הזמן; תוכן restore חסר; קריסה בין כתיבות; overlap של cases; stale approval; שינוי catalog שמפנה לקוד אחר; preview שהוחלף; final build שנכשל; ו־restart אחרי final render בלי render נוסף. מחקר כבוי ומסלול legacy על יעדים לא מנוהלים ממשיכים לעבוד.

## 6. בדיקות מסירה, תיעוד וקומיטים

נריץ את בדיקות המימוש המשותף ואת suites הרלוונטיים של runner, workflow, research lifecycle/capture/artifacts/time/integrity/export, staged edits, render/build/export, CLI/RPC ו־authoring/MCP. לאחר שינויי הקוד האחרונים נריץ רגרסיה מלאה, compile, docs strict ו־diff check.

הכשלים הקודמים — השוואת CRLF/LF ב־Creator, הרשאת symlink ב־Windows ו־Git configuration בבדיקת research time — יתועדו עם ראיות בסיס/סביבה. הם אינם פטור מבדיקת regression חדש. בדיקות metadata יוודאו שאין דליפת טקסט חופשי, ו־full export ייבדק מול מקור מקובע וב־restore עצמאי.

נעדכן את המדריך לתחביר CLI/RPC שבאמת מומש, גרסאות המיגרציה, תהליך repair ותוצאות הקבלה. נחלק לקומיטים reviewable לפי השלבים לאחר הבדיקות המתאימות, ונשמור את העבודה בבראנץ׳ הנוכחי בלי לכלול נתוני runtime או ניסויים. דחיפה ופתיחת PR אינן חלק מתוכנית זו ללא הוראה נוספת.

**תוצר השלב:** דוח קבלה של שני ה־issues עם passed/blocked וראיות, קומיטי מימוש ותיעוד תואם. כל סעיף שלא הוכח נשאר פתוח; מספר בדיקות שעברו אינו תחליף למיפוי הדרישות.

## 7. פיילוט בשיחה החדשה וסגירה משותפת

לפי בחירת המשתמש, הפיילוט יהיה **Flexible עם איסוף מחקר**. ההפעלה הידנית הועברה לשיחה חדשה. יש לאמת את מקור השיחה החדשה בפועל; אין להשתמש ב־thread ID של השיחה הישנה או לטעון ש־hooks פעילים על סמך הגדרה קיימת. אין צורך לשאול מחדש את העדפת המצב או את ההסכמה שכבר ניתנו לאותו פיילוט; יש לאמת את היקף ה־binding ואת readiness לפני ההרצה.

נשתמש בשלד דו־סצנתי של `scripts/workflow_v2_pilot.py --joint`, עם model מפורש ותקציב invocations/זמן מוגדר. נעבור Intent → Design → Production, תיקון טכני מקומי, שינוי Design, Intent impact review, עמימות, restart ו־rollback. נבדוק שסצנה בלתי מושפעת נשארה ללא קריאות נוספות. מקור shared/continuity ייבחן במפורש.

המשתמש יספק את אישורי התוכן, הסיום והייצוא הנדרשים. נאמת רינדור עברית RTL ומתמטיקה, delivery ממהדורה תקפה, ו־full research export שניתן לסקירה עצמאית. דוח הפיילוט יקשר case/edition/run/thread/build IDs, לפני/אחרי, תוכן, מדדים וחוסרים, ויכלול משוב משתמש על השימושיות.

**סגירת #41 ו־#43 יחד** תתבצע רק לאחר ששלבי הקוד עברו, הפיילוט סיפק את הראיות והמשתמש סקר את התוצאה. עד אז הסטטוס הוא מימוש בפיתוח/בדיקה, גם אם חלק מהמסלולים כבר עובדים.
