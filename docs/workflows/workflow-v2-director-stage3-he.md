# מסירת שלב 3 — Director / Intent Loop

שלב 3 מחבר את Director v0.1 המותאם לתשתית החוזים של שלב 2. מדובר במימוש לולאת הבקר ובבדיקות דטרמיניסטיות; לא הופעל מודל אמיתי, לא נוצר תוכן משתמש ולא התחיל שלב 4.

## הפעלה מפורשת

ב־API משתמשים ב־`WorkflowController.start(..., contract_set="specialization-v1")` עם project/2. ב־CLI נוסף `studio workflow start --contract-set specialization-v1` לצד שאר הדגלים הקיימים: project, request-file, mode, model ו־command-id. עזרת CLI נבדקה בפועל.

request-file צריך לעמוד בחוזה project/2: project_kind, didactic_scope ו־registration_policy, בנוסף לשדות הפרויקט הקיימים. רשימת targets יכולה להיות ריקה לצורך Intent; רישום סצנות יבוצע בשלב מאוחר יותר. אין ברירת מחדל ל־Guided/Flexible, ואיסוף מחקר אינו מופעל על ידי בחירת חוזה.

ברירת המחדל של contract-set נשארת legacy-v1 בשלב זה. זהו מזהה חוזים בתוך Workflow V2, **לא בחירה ב־Workflow V1**. שינוי ברירת המחדל של תהליך היצירה שייך לשלב 7 בתוכנית.

## לולאת Intent

הבקר יוצר snapshot/3 שמקבע contract set, project kind, didactic scope ו־fingerprints לפי role/phase. משימת Director מקבלת phase=intent. packet, output schema, אימות התשובה ופרסום artifact בוחרים באותה מדיניות: project/2 ו־Intent/2 ללא brief חזותי חובה.

המצבים והפקודות הקיימים נשמרים:

1. `advance` מפעיל Director דרך AgentRunner עם ה־skill והרפרנסים הארוזים.
2. `needs_context` עוצר ב־WAITING_CONTEXT. `supply-context` מקבל תשובות רק למזהי השאלות הנוכחיים, ללא כפילויות, ומחייב מענה לשאלות חוסמות.
3. ההמשך מחדש את thread המשימה כאשר המדיניות והתלויות תואמות, גם אחרי יצירת controller חדש. תשובות קודמות והצעה קודמת נשמרות בהקשר המקומי.
4. הצעה תקינה נשמרת כ־Intent/2 עם run/thread/packet provenance. הצעה אינה אישור.
5. `revise` ו־`approve` פועלות על refs מדויקים דרך שערי generation/dependencies הקיימים. אפשר לפתוח מחדש Intent מאושר; downstream מסומן stale וה־artifact הישן נשמר.

אילוצי project מפורשים חייבים להישמר מילה במילה ב־Intent.constraints. תיקון אינו רשאי למחוק החלטות established/accepted/delegated/superseded או לשנות את value/source/evidence ההיסטוריים שלהן. שינוי החלטה מחייב שימור הרשומה הישנה כ־superseded והחלטה חדשה עם ראיה. אלה בדיקות עקביות מוגדרות; אין טענה שהבקר מבין אוטומטית את כל משמעות בקשת המשתמש או מאמת כל ציטוט שמודל מפיק.

שינוי mode מפורש מקבע מחדש את profiles ומנקה threads ישנים. שינוי resources ללא repinning אינו מחדש thread בשקט. snapshot/2 קיים אינו מוסב למסלול החדש; בקשת start חוזרת עם אותו command-id אך חוזה אחר נדחית.

## Handoff ל־Designer וגבול השלב

אישור Intent יוצר משימת Designer חדשה עם refs של project ו־Intent המאושר בלבד. עבור lesson ה־phase המתוכנן הוא didactic, ועבור demo/creative הוא visual. ניתן לבנות ממנה packet עצמאי דרך ContextBuilder בלי שיחת Director, היסטוריית הבירור או source של סצנות.

**הרצת Designer במסלול ההתמחות עדיין אינה זמינה.** status מציג capability_blocker עם `phase_not_available` ו־next_action מסוג `await-designer-integration`. ניסיון advance/import/approve לשלב שלא חובר אינו נופל למימוש Designer הישן. שלב 4 יחבר את התכנון הדידקטי והחזותי; כאן אין הפקת storyboard, רישום או Production.

החסימה היא גבול מימוש מפורש של שלב זה, ולא דרישת אישור חדשה בתהליך התוכן. workflows קיימים במסלול legacy ממשיכים בלולאות הקיימות ללא חסימה זו.

## קבצים שנגעו בהם בשלב 3

- controller.py: בחירת חוזה, profiles מקובעים, schema ופלט לפי task, שימור החלטות והכנת handoff.
- store.py: תמיכה ב־snapshot/3 לצד /2, אימות profiles ו־phase, ללא migration שקט.
- cli.py: דגל contract-set מפורש ל־start בלבד.
- רפרנס directorial-brief המותאם: כללי שימור אילוצים והיסטוריית החלטות.
- tests/test_workflow_director.py: בדיקות לולאת Director, CLI, resume, תיקונים ותאימות.

## בדיקות

11 הבדיקות הייעודיות עברו. הן כוללות Intent קצר והזרקת Director v0.1 בפועל, provenance, בירור ממוקד ותשובות, thread resume לאחר restart, שימור היסטוריה ואילוצים, תיקון Intent מאושר, invalid snapshot, skill pinning, mode change ו־CLI start ללא dispatch. הבדיקות מזריקות תשובות קבועות; הן אינן מוכיחות התנהגות מקצועית של מודל אמיתי על בקשה חסרה או שלמה.

רגרסיית הבקר, המחקר ותשתית שלב 2 הסתיימה ב־**121 passed**, 203.61 שניות ואזהרת audioop deprecation אחת. הריצה כללה 8 בדיקות Director שנאספו בתחילתה; 11 הבדיקות הייעודיות הסופיות הורצו לאחר הרחבת מקרי CLI/pinning/reopening, ולכן הקבוצות חופפות ואינן מסתכמות ל־132 תרחישים ייחודיים. לאחר חיזוק אימות התאמת task role ל־stage הורצו שוב שתי בדיקות state/legacy: שתיהן עברו.

קומפילציה, בדיקת עזרת CLI, קישורי התיעוד ו־`git diff --check` עברו. הקבצים וההרצות תועדו ב־JUnit תחת `.manim-studio/specialization-baseline/stage3-*.xml`. בדיקות המחקר משתמשות בנתונים סינתטיים ובהרצה מחוץ ל־sandbox, עקב מגבלת הרשאות ארכוב שאומתה בשלבים הקודמים; אין בכך הפעלת מחקר על השיחה הנוכחית.

הקבלה האמיתית של #38 עדיין דורשת משתמש ומודל בפועל: גילוי מידע חסר כשנדרש, restraint כשהבקשה מספקת, דיון/תיקון/אישור והמשך ל־Designer המחובר. ראיות אלה ייאספו בפיילוט המורשה לאחר השלמת התשתית, ולא מוחלפות על ידי fixtures. אין טענת חיסכון או סגירת issue.
