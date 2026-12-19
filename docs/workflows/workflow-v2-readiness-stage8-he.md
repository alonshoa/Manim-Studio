# שלב 8 — רגרסיה משולבת וחבילת מוכנות

היקף: בדיקת התשתית שהושלמה בשלבים 2–7 והכנת ראיות לפני פיילוט. אין כאן אישור איכות הוראה, ריצה של מודל אמיתי, הפעלת מחקר על שיחת המשתמש, יצירת מצגת או אישור ייצוא תוצר. Director מבוסס במפורש על skill v0.1 שסוכם; Workflow נשאר V2.

## תוצאה והמלצת מעבר

שלב 8 הושלם עם פערים מתועדים. הרגרסיה המלאה: **520 passed / 2 failed / 2 skipped**, 524 מקרים, 489.40 שניות. לא זוהתה רגרסיה חדשה במימוש ההתמחות, אך הסוויטה המלאה אינה ירוקה. שני הכשלים שוחזרו מול HEAD המקורי בתנאים המתאימים; הם אינם מושתקים או מוחלפים ב־skip. חבילת הראיות משמרת `automated_tests_passed: false`.

ההמלצה היא מוכנות מותנית לפיילוט מצומצם בסביבת Windows הרגילה: המימוש החדש והחיבור למחקר עברו, והפערים הקיימים מזוהים. לפני טענה לרגרסיה מלאה ירוקה יש לסגור את מגבלות ה־symlink וה־Git environment להלן. לפני הפיילוט נדרשות בנפרד החלטות המשתמש ובדיקות המודל/החזות; שלב 9 לא התחיל.

| בדיקה | תוצאה | ראיה |
| --- | --- | --- |
| כל `tests` | 520 עברו, 2 נכשלו, 2 דולגו | `stage8-full.xml` |
| אינטגרציית specialization + research החדשה | עברה בנפרד וגם ברגרסיה | `stage8-focus.xml` ו־full |
| Git metadata מבודד | עבר פעמיים, כולל אותו TMP/TEMP | `stage8-git-focus.xml`, `stage8-git-same-env.xml` |
| השוואת HEAD | symlink נכשל; Git עבר בתהליך טרי ונכשל לאחר environment restore | `stage8-head-cases.xml`, `stage8-head-env.xml` |
| הרחבת VS Code | compile וכל 11 קובצי הבדיקות עברו | `npm test`, תוצאת tool מתועדת ב־checks.json |
| הפצה נקייה | בדיקת wheel מותקן עברה בתוך הרגרסיה | `test_workflow_specialization_package` ב־full |
| סביבת runtime | doctor ו־pip check עברו מחוץ לסנדבוקס | checks.json |

הקבוצות חופפות ואין לסכום את ההרצות כמדגם ייחודי. אזהרות שנשמרו: audioop דרך pydub, Manim `set_width` ב־panels, ו־Pydantic settings forward reference ב־lifespan. הן לא הושתקו ולא שונו תלויות כדי להעלימן.

בתוך הרגרסיה נספרו 141 מקרי workflow: **140 עברו ו־1 דולג** (הרשאת symlink ב־registration), ללא כשל במודולי workflow. שני הכשלים המלאים נמצאים בבדיקות המחקר הכלליות המפורטות להלן.

## כשלים, דילוגים ופערים שנותרו

1. **symlink / Windows privilege:** `ResearchTests.test_snapshot_omissions_and_symlinks` נכשל ב־WinError 1314 לפני בדיקת ההשמטה, גם ב־HEAD המקורי. `test_source_junction_or_symlink_escape_is_rejected` במסלול registration דולג מאותה סיבה. נדרש חשבון/סביבת CI עם הרשאת symlink כדי להשלים את הכיסוי הזה; לא שונו הגדרות Windows.
2. **Git environment אחרי שחזור fixture:** בדיקת run context נכשלת ב־`git init` בקוד 128. ב־Windows, שחזור `os.environ` באמצעות `patch.dict` מאבד ב־OS ערכי `GIT_CONFIG_VALUE_n` ריקים, בעוד COUNT נשמר. אבחון ממוקד שיחזר `missing config value GIT_CONFIG_VALUE_0`; קריאה עם `env=dict(os.environ)` הצליחה. אותו סדר restore→test נכשל גם ב־HEAD המקורי. לכן זו רגישות קיימת לסדר fixtures/סביבת Windows, ולא timeout של metadata. בדיקות מבודדות בתהליך טרי עברו. לא אופס Git config גלובלי ולא שונו בדיקות כדי להציג pass; תיקון isolation של ה־harness עדיין נדרש לפני הכרזה על full green.
3. **בדיקת hook עם shell POSIX:** דולגה במכוון ב־Windows; בדיקות encoding ו־hooks אחרות רצו. נדרשת ריצת Linux לכיסוי המקרה הזה.
4. **גבולות מימוש מוסכמים:** rollback של specialization נתמך באותו Design ורישום בלבד. פאנל VS Code אינו מנהל V2 מלא. אלה גבולות מפורשים, לא מסלולי fallback.
5. **ראיות פיילוט חסרות:** login/זמינות המודל שנבחר, איכות Intent/Didactics/Design אמיתיים, render אמיתי, RTL ומתמטיקה, השוואת usage, ושיוך המחקר לשיחת המפעיל הנוכחית טרם נבדקו. אין להסיק מן ה־fixtures חיסכון בטוקנים או איכות הוראה.

כשל CRLF/LF המקורי של העתקת Creator אינו מופיע: הבדיקה המקורית עברה ברגרסיה לאחר תיקון שמירת הבתים בשלב 7, ללא שינוי ציפייתה.

## ראיות ומיפוי קבלה

הרגרסיה כוללת את כל מאגר `tests`, ובפרט Director, Didactic/Visual Designer, רישום, Creator ותיקונים, ברירת המחדל V2, legacy, runner, CLI/MCP, הפצה, staged edits, מחקר ו־delivery. בדיקות הרחבת VS Code רצות בנפרד דרך `npm test`.

נוספה בדיקת חיבור `test_specialization_roles_registration_local_revision_and_standalone_research`: התחלה עם consent מחקר סינתטי בתוך fixture זמני, Director → Didactic → Visual → רישום שתי סצנות → שני threads של Creator → תיקון מקומי באותו thread → שימור המשימה והמקור האחרים → integrity, ZIP, verification ושחזור. נספרים שישה runs מדומים. coverage נשאר במכוון partial כאשר usage ושיחת מפעיל אמיתית אינם נצפים; לא מוחלפים חוסרים באפסים.

[מיפוי הקריטריונים](workflow-v2-stage8-criteria.json) קובע את שמות הבדיקות המחייבים לכל קבוצה. בונה החבילה דורש שכל pattern יופיע בפועל ב־JUnit, ומסמן covered / partial / failed לפי תוצאתו. קבוצה שיש בה דילוג אינה מסומנת covered מלא.

| קבוצה | ראיה מרכזית | גבול הטענה |
| --- | --- | --- |
| חוזים ומקורות | closed schemas, פלט יחיד, hashes/fingerprints legacy | תקינות מבנה, לא איכות תוכן |
| skills והפצה | מסמכים בפועל לפי role/phase/mode ו־wheel מותקן מבודד | אין גישה נדרשת לבית המפתח |
| Director | discovery, resume, אילוצים והעברה כ־artifact מאושר | אין ראיית מודל אמיתי |
| Designer | READY, walkthrough, modes וקבלות איכות | gates דטרמיניסטיים אינם הערכה פדגוגית |
| registration | אישור מדויק, collisions, recovery, ownership ו־checksums | בדיקת symlink תלויה בהרשאת Windows |
| Creator | sources מצומצמים, שני threads, קבוצה מצומדת ותיקון ממוקד | renderer מדומה בבדיקות שרשרת ההפקה |
| revisions/rollback | invalidation, escalation, stale approval ושחזור מקור | specialization rollback נתמך רק באותו Design ורישום |
| ברירת מחדל | CLI/RPC/MCP V2, V1 מפורש, mode עצמאי ו־snapshot ישן | פאנל VS Code מפנה V2 ל־CLI; אינו ממשק V2 מלא |
| מחקר וייצוא | consent fixtures, no-backfill, outbox, integrity ושחזור ZIP | אינו אישור capture של השיחה הנוכחית |
| delivery | guards, מקור/מהדורה/אישור מדויקים ו־receipt recovery | לא אושר או יוצא תוצר משתמש |
| runner | כשל אינו מפרסם פלט, הפרדת threads ו־process lifecycle | login ומודל לפיילוט טרם נבדקו |

## סביבת הפעלה

נצפו Python 3.11.9, Manim 0.20.1, manim-slides 5.6.0, FFmpeg 7.0.1, MiKTeX 25.12, dvisvgm 3.4.3 וגופן DejaVu Sans. `pip check` עבר. `codex --version` החזיר `0.179.0-alpha.5.1` מחוץ לסנדבוקס; לא בוצעה קריאה למודל או בחירת מודל בשם המשתמש.

`studio doctor` עבר בסביבת ההפעלה הרגילה. בהרצה בתוך הסנדבוקס MiKTeX נכשל ו־Codex הציג אזהרות תיקיית temp; אותן בדיקות גרסה עברו מחוץ לסנדבוקס ללא התקנה או שינוי הגדרות. זמינות בינארים וגופן אינה הוכחת render, RTL, מתמטיקה, חפיפות או איכות חזותית.

## חבילת ראיות

`scripts/workflow_v2_readiness.py` יוצר snapshot של hashes לקוד, tests, משאבי role, Creator הקנוני וכניסות VS Code, ובונה ZIP עם הדוח, מיפוי הקריטריונים, תוצאות JUnit ובדיקות חיצוניות. אין בו קריאה למודל, הפעלת מחקר או יצירת תוכן. ה־snapshot המקומי מכיל 241 קבצים; הוא נלקח סמוך לתחילת הרגרסיה. בבניית החבילה נדרש שכל קלט יישאר זהה. HEAD הבסיסי הוא `2d1d8d0`; שינויים לא מחויבים משלבים קודמים נשמרו.

החבילה כוללת manifest עם SHA-256 לכל קובץ ראיה, ונפתחת מחדש לאימות CRC וה־hashes. source hashes הם זיהוי ה־working tree שנבדק; HEAD לבדו אינו מתאר את המימוש הלא מחויב. אין כאן חתימה דיגיטלית או ארכיון מלא של קוד המקור.

החבילה המקומית הסופית: `.manim-studio/specialization-baseline/workflow-v2-stage8-readiness-final.zip`. היא כוללת גם את דוחות HEAD, הבדיקות המבודדות ואבחון Git environment. פלט הבנייה מדווח `archive_verified: true` ו־`automated_tests_passed: false`; exit code 1 של הבונה משקף את כשלי הבדיקות השמורים, אף שהארכיון עצמו נוצר ואומת. הבונה אינו משנה את תוצאת הקריטריונים בעקבות בדיקה מבודדת מוצלחת.

פקודות שחזור לבדיקות, ללא פיילוט:

```powershell
.venv/Scripts/python.exe -m pytest tests -q --tb=short --basetemp=.manim-studio/s8-replay --junitxml=.manim-studio/specialization-baseline/stage8-replay.xml
# From vscode-extension:
npm test
# With the virtualenv Scripts directory on PATH, outside the restrictive sandbox:
studio doctor
```

הריצה שבוצעה קיבעה גם TMP/TEMP לתיקייה קצרה בפרויקט. בדיקות subprocess/archive בוצעו מחוץ לסנדבוקס; אין צורך לשנות את מדיניות ה־runner שנשאר read-only / approvals=never.

## תנאים לפני הפיילוט

1. לבחור במפורש Guided או Flexible עבור הפיילוט, נושא מצומצם, מודל ותקציב invocations. לא להסיק אותם מהגרסה או מבדיקות fixture.
2. לקרוא את Creator הקנוני ואת רפרנס המצב. לבדוק מחקר בנפרד: consent, היקף ו־binding מאומת לשיחה הנוכחית. סירוב למחקר אינו חוסם יצירה.
3. לפתוח את מסלול ההתמחות דרך `studio authoring start` או `studio workflow start` בהתאם ל[מדריך שלב 7](workflow-v2-defaults-stage7-he.md). `scripts/workflow_v2_pilot.py` הוא harness היסטורי לחוזי legacy; אין להתייחס אליו כאל הוכחת הפיילוט החדש.
4. לסקור ולאשר Intent ו־Design לפי המדיניות, ורק אחר כך לאשר registration ולהפעיל Creator באופן סדרתי לשתי סצנות לפחות.
5. לרנדר draft אמיתי ולבדוק RTL, תוכן מעורב, מתמטיקה, חפיפות וקצב. לבצע תיקון מקומי מכוון ולהשוות refs/bytes/checksums של הסצנה האחרת.
6. לאמת packets, manifest, IDs, usage נצפה וחוסרים. לסיים ולייצא רק באישור המשתמש; מחקר ותוצר נבדקים ומיוצאים בנפרד.

שלב 9 אינו מופעל על ידי בניית חבילת המוכנות.
