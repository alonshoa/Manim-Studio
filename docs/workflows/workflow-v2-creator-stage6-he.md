# מסירת שלב 6 — Creator לפי סצנה ולולאת תיקון ממוקדת

שלב זה מחבר את מפרטי הסצנות הפתורים משלב 5 למשימות Creator, עם הפקה סדרתית ותיקונים בבקר הקיים. ברירת המחדל ליצירה לא שונתה; שלב 7 לא התחיל. לא הופעל מודל אמיתי או פיילוט משתמש.

## התחלת הפקה

לאחר Design מאושר ורישום שהושלם, `studio workflow start-production` מכין משימות מתוך ה־scene_task refs המאושרים. הפקודה משתמשת ב־workflow ID, command ID ו־expected generation כמו שאר mutations, וזמינה גם ב־WorkflowController.command וב־RPC הקיים. היא אינה מפעילה מודל בעצמה; `advance` מפעיל את המשימה הנבחרת.

כל מקור עצמאי מקבל task/thread נפרדים. כמה סצנות רשומות באותו קובץ מקור מקבלות משימה מצומדת אחת עם כל ה־scene refs וה־class names. אין שתי משימות עצמאיות המציעות החלפת אותו קובץ. התחלת הפקה שנייה תחת פקודה שונה נדחית; replay של אותה פקודה נשאר idempotent לפי מנגנון הבקר הקיים.

לפני ההתחלה נבדקים אישורי התלויות וה־baseline checksums שנרשמו. המודל ממשיך לפעול ללא כלים: הוא מציע source Python בלבד; השירותים מבצעים בדיקות, staging, draft, איסוף ראיות והחלה מאושרת.

## הקשר ובעלות על קוד

Creator מקבל את project constraints, שפה ופורמט, יעדים רלוונטיים ומסר, style משותף, מפרטי הסצנות במשימה, continuity נחוץ ומקורות שנבחרו עם checksums. בקבוצה נכללים references נחוצים מכל הסצנות באותו מקור, ללא הזרקה אוטומטית של קוד סצנות אחרות.

ה־project projection אינו כולל את הבקשה המלאה, root, catalog או רשימת targets. Design projection מכיל selected_scene_ids בלבד, במקום סדר כל המצגת. אין transcript של Director/Designer או diagnostics של משימה אחרת. metadata ו־consumption מתארים את השדות שנמסרו בפועל: selectors מפורשים creator-project/creator-intent/creator-design, consumption/2 ו־builder/3. מסלול legacy שומר את הייצוגים הקודמים.

הבקר בודק שזהות הסצנה/path/target תואמת למפרט, ש־base checksum תואם למקור הנוכחי, ש־Python עובר parsing ושכל classes של הקבוצה נשמרים. classes ופונקציות קיימות שאינם בתחום משימת הקוד מוגנים בבדיקת AST; שינוי שלהם דורש escalation. אלה בדיקות מוגדרות, לא הוכחה מלאה לשימור משמעות הקוד או לאיכות תוכן.

תיקון מקומי מחדש את thread אותה משימה כאשר skill, mode ותלויות תואמים. שינוי upstream פותח את הלולאה המתאימה ולא מקבל תיקון תוכן שקט בקוד. רשומות consumption וגרף ההשפעה כוללים גם את מיפוי המקורות הפיזיים, כך שתוכנית תיקון מזהה קובץ משותף.

## Preview, אישור והחלה

המימוש משתמש ב־ProductionAdapter וב־staged_edits הקיימים. מקור canonical לא משתנה בעת יצירת מועמד או draft. נדרשים validation, draft וראיות checksum תקפות לפני אישור apply. שינוי source או preview פוסל ראיות ישנות.

לקבוצה מצומדת, prepare_group מכין הצעות staging לכל target על אותם bytes. preview מרנדר כל target, ו־verify מאמת כל תוצר מול build root שלו. רק לאחר שכל הראיות תקפות אפשר להחיל את המקור פעם אחת דרך ההצעה הראשית. הצלחת render אינה הוכחה לדיוק דידקטי או ל־RTL תקין; קריטריונים שלא נבדקו נשארים כאלה.

המהדורות מזהות כעת מקור שהוחל באישור Creator, במקום לדרוש שהמקור יישאר זהה ל־baseline הרישום. מקורות אחרים נבדקים מול ה־checksums המאושרים שלהם; drift חיצוני אינו נעלם בגלל יצירת edition חדשה.

## תיקונים ו־diagnostics

המסלול האנושי הקיים של #41 נשמר: submit-feedback → route-revision → plan-revision → approve-plan → משימת תיקון → draft ואישור → resolve-case. המשימה המקומית משתמשת באותו thread ומשאירה משימות בלתי מושפעות במקומן.

נוספה `revise-diagnostic` עבור תיקון טכני מקומי עם task-id ו־data-file. קובץ הנתונים מכיל:

```json
{"diagnostic":{"criterion_id":"layout","message":"Observed label overlap","evidence_ref":"reference-to-the-reviewed-draft"}}
```

הרשומה נשמרת ב־diagnostics וב־case קיים/חדש, עם אירוע actor=orchestrator. היא אינה נרשמת כ־FEEDBACK.actor=user. גוף המשוב האנושי אינו מומצא, ותיקון אינו מאשר candidate או apply אוטומטית. תיקון שחורג ממשימה מקומית או מתנגש ב־case פעיל נחסם/מוסלם.

כשל validation/render של preview נשמר כ־effect failure עם diagnostic של service, build/effect ref ותמצית מוגבלת של stdout/stderr כאשר קיימת. preview שנכשל באופן מוכח אינו מחזיק חסימה של canonical apply עמום; אפשר להחזיר את הממצא ל־Creator ולהפיק מועמד חדש. apply לא ודאי נשאר חסום עד recovery מתאים. פלט Creator שנכשל ב־schema/syntax/scope נשמר כשגיאת משימה עם diagnostic לריצת ההמשך; אין לולאת retry אוטומטית.

`needs_revision` אינו משנה Intent/Design בעצמו; הוא יוצר ROUTE_REQUIRED לפי מנגנון ההסלמה הקיים. המפעיל מתאם תיקון במקום לערוך את קוד Creator ידנית.

## גבולות ותאימות

- ההרצה סדרתית; אין כאן הפקה מקבילית או Reviewer חדש.
- סיום וייצוא נשארים פעולות מפורשות עם שערי delivery קיימים. מחקר דורש consent ובדיקה נפרדת; הוא אינו מופעל על ידי start-production.
- מסלול legacy, fingerprints היסטוריים ו־artifacts קיימים נשמרים. החוזים החדשים פועלים במסלול specialization המפורש.
- עדכון באימות שלב 6 לפני שלב 7: rollback בין מהדורות הפקה עם אותו Design מאושר ואותו registration מחובר ונבדק. הוא משחזר phases, registrations וקבלות איכות, מכין מועמד לשחזור ודורש preview ואישור לפני apply. היסטוריית משימות נשמרת. rollback שחוצה Design או registration עדיין נדחה במפורש; אינו מבצע migration של חוזים.
- שינוי Design/Intent נשאר מסלול upstream עם פסילה שמרנית; אין טענה שכל תרחישי reuse אחרי שינוי upstream במסלול החדש כבר הודגמו בפיילוט.

## בדיקות וראיות

8 בדיקות Creator המורחבות עברו. הן מכסות שני contexts עצמאיים, הקשר מצומצם, אישור/apply, diagnostics שאינם משוב אנושי, resume מקומי ושימור סצנה אחרת, render failure ותיקון דרך Creator, escalation ל־Design, תיקון דרך #41, קבוצה משותפת והגנת class, ושינוי מקור חיצוני. אחת הבדיקות מפעילה את שירותי staging/render/verify/apply האמיתיים עבור שני targets עם renderer מדומה; אין זו ראיית render אמיתי.

20 בדיקות חוזי ההתמחות עברו לאחר עדכון גרסאות consumption/builder. בדיקת staging מוקדמת זיהתה checksum שחושב מ־LF מול fixture שנכתב עם CRLF ב־Windows; כתיבת fixture הוגדרה במפורש כ־LF והבדיקה עברה, ללא החלשת checksum. רגרסיה שהחלה לפני תיקון fixture הופסקה ולא נחשבת תוצאה מלאה.

הרגרסיה המשולבת הסופית הסתיימה ב־**159 passed / 1 skipped**, 313.24 שניות ואזהרת audioop deprecation אחת. הדילוג הוא בדיקת symlink ללא הרשאת Windows מתאימה. הריצה כוללת בדיקות בקר, מחקר, רישום, Director/Designer, Creator, חוזים והתקנת wheel. דוחות JUnit מקומיים: `.manim-studio/specialization-baseline/stage6-creator-final.xml` ו־`stage6-regression.xml`. קבוצות הבדיקות חופפות ואין לסכום את ההרצות כמדגם תרחישים ייחודי.

לאחר הוספת diagnostic עבור פלט Creator שלא עבר אימות, בדיקה ממוקדת נוספת עברה: invalid_python → FAILED → continue-task → חידוש אותו thread עם הודעת הכשל בהקשר. המקור canonical נשאר מוגן. בדיקות ההזרקה וגרסאות consumption/builder הורצו מחדש: 20 passed.

קומפילציה, עזרת CLI ובדיקת diff נבדקו. לא נבדקו בפועל איכות הוראה, חיסכון בטוקנים או עברית/מתמטיקה ברינדור. אלה נשארים תנאי הפיילוט המורשה; mocks אינם תחליף לראיות אלה.

## אימות משלים לפני שלב 7

בבקשת המשתמש לאמת השלמה נוספה תמיכה ב־rollback בין מהדורות הפקה בעלות אותו Design מאושר ואותו registration. שחזור מועמד ממתין ל־preview ולאישור לפני apply, משמר משימות היסטוריות, phases, קבלות איכות ומיפוי, ומחזיר מקור אחד ללא שינוי בסצנה השנייה. `_edition` מאמת checksums מתוך משימות ההפקה הפעילות, כך שמשימה היסטורית אינה מחליפה checksum של מהדורה משוחזרת.

הבדיקה החדשה עברה בנפרד ובתוך רגרסיית שלב 7: **141 passed**, כולל כל 10 בדיקות Creator וה־rollback הוותיק. דוח: `.manim-studio/specialization-baseline/stage7-regression.xml`. לא נמצא כשל בתנאי המעבר התשתיתיים של שלב 6. שחזור בין Design/registration שונים, איכות חזותית ופיילוט אמיתי נשארים מחוץ לטענה זו. [שלב 7](workflow-v2-defaults-stage7-he.md) הושלם בהמשך אותה בקשה.
