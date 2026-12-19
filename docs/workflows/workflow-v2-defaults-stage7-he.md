# שלב 7 — V2 כברירת מחדל ליצירה חדשה

יצירה חדשה ב־CLI, ב־authoring RPC וב־MCP מתחילה כברירת מחדל ב־Workflow V2 עם `specialization-v1`, Director המבוסס על v0.1, Designer ו־Creator לפי סצנה. המדיניות נמצאת בקוד; אין בדיקת שם ענף. התחלה אינה מריצה מודל: `advance` הוא פעולה נפרדת.

## התחלה והמשך

דוגמת `project.json` לפרויקט חדש (נתוני תוכן להמחשה בלבד):

```json
{
  "name": "Search lesson",
  "language": "en",
  "format": "manim",
  "request": "Explain why sorted input permits eliminating a search range",
  "constraints": [],
  "targets": [],
  "project_kind": "educational",
  "didactic_scope": "lesson",
  "registration_policy": {
    "deck_id": "search",
    "source_directory": "scenes",
    "allow_new_scenes": true
  }
}
```

לאחר בחירה מפורשת של המשתמש ב־Guided או Flexible ובמודל:

```powershell
studio authoring start --repo-root . --mode guided --model <model> --request-file project.json --command-id start-001 --json
studio workflow status <workflow-id> --json
studio workflow advance <workflow-id> --command-id advance-001 --expected-generation <generation> --json
```

`studio workflow start --project . --mode guided --model <model> --request-file project.json --command-id start-001 --json` הוא מסלול V2 מקביל; ברירת המחדל שלו היא כעת `specialization-v1`. `--contract-set legacy-v1` בפקודה זו בוחר חוזים היסטוריים של בקר V2, ואינו בחירת authoring V1.

`studio authoring start --workflow-version 1 --title "Legacy movie" --deck-id legacy_movie` מפעיל את שירות ה־authoring הישן במפורש. פקודות `authoring status/resume/...` ממשיכות לקבל session ID ישן; פקודות `workflow` מקבלות workflow ID ושומרות את החוזים שב־snapshot. אין migration אוטומטי או fallback אחרי כשל.

## כניסות ושערים

| כניסה | התחלה חדשה | המשך |
| --- | --- | --- |
| CLI authoring start | V2; `--workflow-version 1` לבחירה מפורשת | authoring עבור session ישן, workflow עבור workflow ID |
| authoring RPC start_session | V2; project, mode, model, command_id; `workflow_version: 1` לישן | get_status ושאר פקודות session נשמרות |
| workflow RPC workflow.start | V2 specialization | workflow.status / workflow.command |
| MCP start_movie_session | V2 עם אותם נתוני setup; מחזיר workflow_id | המשך V2 ב־workflow CLI/RPC; כלים ישנים מקבלים session_id ישן |
| VS Code start session | בחירה מפורשת: V2 מפנה לטרמינל; V1 מפעיל את הפאנל הקיים | sessions קיימים ממשיכים ללא החלפה |

פאנל VS Code אינו ממשק ניהול V2 מלא; בניית ממשק כזה נשארת מחוץ להיקף (#44). V2 זמין ב־CLI/RPC ולא עובר ל־V1 מאחורי הקלעים. APIs פנימיים היסטוריים `AuthoringSessionController.start_session` ו־`WorkflowController.start` שומרים את משמעותם לתאימות; כניסות היצירה הציבוריות בוחרות את המדיניות החדשה במפורש.

`studio session start` נשאר primitive נמוך ליצירת משאב empty-slate רשום ו־steps ledger. בדומה ל־starter של project init, הוא אינו מפעיל את בקר היצירה או סוכנים; יצירה מתוזמרת חדשה מתחילה ב־`authoring start` או `workflow start`. לא הוחלפה משמעותם של primitives קיימים.

מצב Guided/Flexible אינו נגזר מהגרסה או מנתוני request. בכניסה החדשה הוא נדרש במפורש; שגיאת `mode_required` או `authoring_setup_required` מוחזרת לפני יצירת state. גם project וחוזה policy נבדקים לפני יצירת controller. שגיאה אינה יוצרת סצנת V1. command ID זהה עם קלט זהה מחזיר אותו workflow; קלט שונה נדחה.

מחקר נשאר בחירה נפרדת עם consent ו־binding מאומת. התחלת V2 אינה מפעילה מחקר. סיום וייצוא נשארים מאחורי האישורים והשערים הקיימים. פקודות render, validate ותחזוקה עצמאיות לא שונו.

## תבניות והפצה

AGENTS הראשי, AGENTS/CLAUDE הנוצרים בפרויקט, Creator הקנוני, הנחיות Operator ותיעוד CLI/MCP עודכנו. snapshots היסטוריים של skills וחוזים נשמרו; fingerprints legacy נבדקים בנפרד. העתקת Creator לפרויקטים שומרת כעת גם את סיומות השורה המקוריות, כך שהקובץ הנוצר זהה בבתים למקור ב־Windows וב־Linux.

## בדיקות

- אימות כניסות סופי: **31 passed** (`test_workflow_defaults` — 13, `test_studio_cli` — 18), כולל ברירת מחדל בשני מסלולי CLI, RPC, MCP והסכמה המפורסמת של הכלי, setup שגוי ללא כתיבה, replay ושמירת snapshot legacy. דוח: `.manim-studio/specialization-baseline/stage7-entry-final.xml`.
- אימות חבילה ותבניות: **17 passed**, כולל wheel מותקן בתהליך Python מבודד, משאבי roles והעתקת Creator הקנוני מהחבילה. דוח: `.manim-studio/specialization-baseline/stage7-package-final.xml`. ריצה זו קדמה לחמש בדיקות setup/schema נוספות, שנכללו באימות הכניסות הסופי.
- `npm test` ב־vscode-extension עבר: TypeScript compile וכל 11 קובצי הבדיקות, כולל בחירת V2 ללא קריאה ל־V1 ובחירת V1 מפורשת.
- בדיקת rollback החדשה עברה גם בהרצה ממוקדת: שחזור מקור יחיד, שימור סצנה אחרת, phases וקבלות איכות, ו־delivery manifest תקף לאחר אישור. היא נכללה גם ברגרסיה המשולבת שלהלן.
- עזרת שתי פקודות start נבדקה; `git diff --check` הסתיים בקוד 0.

אזהרת SDK מסוג `IncompleteFieldDefinitionWarning` הופיעה בבדיקת סכמת MCP; הבדיקה עברה. לא הושתקה האזהרה. בדיקות אוטומטיות משתמשות בנתוני fixture ובמודל/renderer מדומים; הן אינן פיילוט חינוכי אמיתי או בדיקה חזותית של RTL ומתמטיקה. שלב 8 והפיילוט טרם התחילו.

הרגרסיה המשולבת הסופית הסתיימה ב־**141 passed**, ללא כשל או דילוג, ב־1259.02 שניות. היא כוללת כניסות authoring, sessions ישנים, MCP, תבניות, כל 10 תרחישי Creator (כולל rollback החדש), Designer, חוזים ו־fingerprints legacy, wheel מותקן, בקר V2, revisions/research ושערי completion/delivery. דוח: `.manim-studio/specialization-baseline/stage7-regression.xml`. הריצה נאספה לפני הוספת חמש בדיקות setup/schema האחרונות; אלה עברו בהרצת הכניסות הסופית בת 31 הבדיקות. אין לסכום קבוצות חופפות למדגם ייחודי.

ברגרסיה הופיעו שתי אזהרות ספרייה: אותה אזהרת Pydantic settings על forward reference ב־lifespan, ואזהרת deprecation של audioop דרך pydub. שתיהן נשמרו בדוח, ללא שינוי תלות או השתקה. כשל הבסיס של העתקת Creator בין CRLF ל־LF אינו מופיע עוד: ההעתקה שומרת בתים והבדיקה המקורית עברה ללא שינוי ציפייתה.
