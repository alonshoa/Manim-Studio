# שלב 0 — סקירת בסיס להתמחות Workflow V2

תאריך בדיקה: 19.12.2026. בסיס: `2d1d8d0ed81094aa4e6a3dd3b9e45de67d465d1a`. ענף: `codex/workflow-v2-contracts-controller`.

סטטוס: שלב 0 הושלם לפי בחירת המקור המעודכנת של המשתמש. לאחר שלא נמצא Director v0.2, המשתמש בחר במפורש להשתמש ב־v0.1 שנמצא. [הדיזיין המשותף](workflow-v2-38-40-specialization-he.md) מוכן לאישור לפני מימוש. תוצאות הבסיס: 119 passed בחבילת workflow/runner/research ו־69 passed / 1 failed בחבילת כניסות ותאימות. אין טענה לרגרסיה מלאה ירוקה.

## שמירת מצב העבודה

בכניסה למשימה היה קובץ untracked יחיד: `workflow-v2-38-40-specialization-plan-he.md`, שנוצר בסבב התכנון הקודם. לא שונו קוד, skills, catalog, סצנות או AGENTS. לא בוצעו checkout, reset, commit, push, merge או סגירת issue. בפרויקט Research נמצאו שינויים מקומיים רבים; הוא נקרא בלבד ולא שונה.

הבדיקות השתמשו ב־fixtures מקומיים. לא הופעל מודל אמיתי, לא נוצרה מצגת ולא הופעל איסוף השיחה הזו. יצירת מסדי מחקר ב־test fixtures אינה הסכמת משתמש למחקר או ראיה לאיסוף פעיל.

## איתור המקורות

| מקור | מיקום | מצב |
| --- | --- | --- |
| Director | `C:/repos/Manim-Studio-Research/.agents/skills/manim-studio-director/` | נמצא v0.1 בלבד; SKILL וכל ארבעת הרפרנסים נקראו |
| Director v0.2 | לא נמצא במיקומים שנבדקו | לאחר שאלת מיקום המשתמש בחר במפורש ב־v0.1; החסם הוסר באמצעות בחירת מקור, לא באמצעות טענה ש־v0.2 נמצא |
| Didactics | `C:/repos/Manim-Studio-Research/.agents/skills/manim-studio-didactics/` | SKILL, didactic-brief ו־pilot-cases נקראו |
| Didactics ZIP | `C:/Users/shoaa/Downloads/manim-studio-didactics-v0.1.zip` | כל שלושת קובצי Markdown זהים ברמת bytes לעותק Research |
| scene-planner | `C:/Users/shoaa/.codex/skills/scene-planner/` | SKILL ושלושת הרפרנסים נקראו; זהים ברמת bytes ל־snapshot הארוז |
| Creator | `.agents/skills/manim-studio-creator/` | SKILL ושני מצבי העבודה נקראו; זהים ברמת bytes ל־snapshot הארוז |

החיפוש כלל את הפרויקט, ספריות skills של Codex ו־Agents, worktrees, פרויקטי Manim השכנים Research/nextgen/CLUDE, Downloads/Documents, attachments של Codex וספריות plugins/Claude/Cursor/Gemini שנבדקו. חיפוש שמות ב־OneDrive מצא ZIP של Director **v0.1** בלבד. אין טענה שכל התקן או מקור ענן של המשתמש נסרקו.

ה־Director v0.1 נמצא כקובץ untracked ב־Research; HEAD של אותו פרויקט הוא `4dad2f1`. אין לייחס את תוכנו ל־commit זה. [מצאי המקורות](workflow-v2-38-40-source-inventory.json) שומר root, relative path, SHA256 וגדלים לכל מסמך שנבדק, כולל המקורות וה־snapshots. לא הועתק skill לפרויקט לצורך שימוש בביצוע.

### ממצאי תוכן של skills

- Director v0.1 משמר מקור/מצב/חוזק של החלטות, מעדיף דיון ממוקד, מפריד brief מ־storyboard ומזהיר מאישור מדומה. directorial-brief.md דורש Markdown ללא mandatory JSON/schema; handoff פונה ל־Creator הישן. לכן הזרקה ישירה שלו ל־V2 תיצור סתירה. אין להסיק מכך מה כתוב ב־v0.2.
- Didactics מגדיר problem → causal route → transfer, מסלול בשפת התלמיד ו־READY/NOT READY לפי חמישה תנאים. READY אינו אישור. Flexible אינו מקבל טקס אישור נוסף רק מפני שקיים brief. pilot-cases כולל Binary Search, audit של deck לא קוהרנטי, convolution ו־scope guard להדגמה קטנה.
- scene-planner מחייב בדיוק שבעה סעיפי brief וטבלת beats, כולל שאלות Director ו־handoff טכני. החוזה הזה מתאים להתאמה חזותית, לא לפלט Director קומפקטי.
- Creator המקורי כולל פעולות inspection/render/research/export שאינן זמינות למודל מבודד. ה־adapter מצהיר על היעדר כלים, אך עדיין מזריק את המסמכים המלאים; נדרשת התאמה עקבית של הטקסט עצמו ושל חוזי התפקיד.

## סקירת תשתית #35–#37 ו־#41/#43

נקראו מסמכי הדיזיין וההפעלה של runner, contracts/context ו־controller, הדיזיין המשותף של revisions/research ודוח הקבלה. נבדקו המימושים הנוגעים בדבר, וכן CLI/RPC, project_builder והבדיקות הקיימות. issues #34–#43 נקראו דרך GitHub בסבב התכנון הקודם בשיחה זו; לא שונו.

| רכיב | מה כבר קיים | השלכה לדיזיין |
| --- | --- | --- |
| `agents/contracts.py` | RunRequest ו־ExecutionPolicy, read-only/never, ללא retry אוטומטי | אין לשנות runner protocol כדי להתמחות בתוכן |
| `role_skills.py` | binding יחיד לפי role/mode; Director/Designer משתמשים באותו planner | נדרשים profiles, phase ורשימת skills דטרמיניסטית |
| `contracts.py` | Intent/Design עם BRIEF; output יחיד ו־semantic validation | להסיר BRIEF מ־Intent חדש, לשמר schema היסטורי |
| `artifacts.py` | immutable revisions, refs, schema hash, ApprovalView | schema משתנה אינו יכול להחליף בשקט schema של artifact ישן |
| `context.py` | allowlists, source checksums, budget bytes, local diagnostics, manifests | להרחיב אותו ולא לבנות מסלול הקשר מקביל |
| `dependencies.py` | projections של Intent/Design ל־Creator, consumption/reuse proofs וגרף | שדות source/shared narrative קשורים לסכמות הישנות; נדרש עדכון ממוספר |
| `controller._import` | Designer רשאי להשתמש רק ב־project.targets ובקטלוג רשום | החסם לפירוק הוא בבקר וב־adapter, לא רק בהוראות למודל |
| `controller._approve` | אישור Design פותח Production tasks | נדרשת הבחנה בין didactic phase, final Design ורישום שהושלם |
| `ProductionAdapter` | baseline source חובה, staged source replacement, draft/verify/apply | registration ייצור baseline טכני לפני Creator; אין צורך במנוע apply חדש |
| `revisions._edition` | מצלם source עבור כל scene_task מאושר | logical scenes לפני רישום לא יכולות להיכנס למסלול הקריאה הנוכחי |
| `delivery.register` | קורא targets מ־project artifact revision 1 | להחליף מקור בעלות במיפוי resolved ממוספר, בלי לשכתב artifact |
| `revisions.py` | cases, plans, routing, editions, rollback, impact | להשתמש בלולאת התיקון הקיימת ולשמור אישורים ו־reuse |
| diagnostics / FEEDBACK | local diagnostics כבר מוגדרים; FEEDBACK מתיר actor=user בלבד | יש לחבר diagnostics למסלול ולא להציג אותם כמשוב אנושי |
| `telemetry`, `research_workflow`, coverage/export | consent/epochs, seals, expected runs, coverage, archive associations | להוסיף phase/registration evidence בלי לשנות הרשאות או לספור invocation פעמיים |
| `project_builder._agents`, CLI/RPC | templates עם mode מפורש; authoring ישן ו־workflow opt-in נפרדים | נדרש ניתוב יצירה חדשה מפורש ועקבי עם גרסה שמורה |

בדיקת CLI help אישרה את פקודות workflow הקיימות ואת הדרישה ל־mode/model/request ב־workflow start. `authoring start` כיום אינו מציע workflow-version, mode או model. אין להציג פקודה מוצעת בדיזיין כפקודה שכבר קיימת.

נבדקו גם packets מלאים שנוצרו כעת ב־`test_three_skill_roles_end_to_end_and_explicit_finish`, עם ScriptedRunner וללא מודל. הם נשמרו מקומית ב־`.manim-studio/specialization-baseline/packets/`, וסיכום hashes/documents נמצא במצאי המקורות:

| role | packet bytes UTF-8 | global bytes | sources |
| --- | ---: | ---: | ---: |
| Director | 15,888 | 15,130 | 0 |
| Designer | 16,976 | 15,183 | 0 |
| Creator | 8,092 | 5,546 | 1 |

רשימת ארבעת documents וה־hashes של Director ו־Designer זהה; ההפרש בשכבה הגלובלית מגיע מה־adapter וה־manifest. זו ראיה להזרקה הנוכחית, לא מדידת tokens ולא השוואת ביצועים או איכות.

## ממצאי Binary Search → דרישות קבלה

הבדיקות בעמודה האחרונה הן דרישות למימוש הבא, לא בדיקות שכבר נוספו.

| ממצא מהניסוי | החלטה / issue | בדיקת קבלה מתוכננת |
| --- | --- | --- |
| 1. שני תפקידי תכנון עם אותו planner | role/phase profiles — #38/#39 | לבדוק documents וטקסט מוזרקים בפועל, לא רק role label |
| 2. Director ייעודי לא הוזרק | איתור ו־binding — #38; המשתמש בחר v0.1 כמקור | skill חסר נכשל במפורש; המקור וההתאמה שנבחרו מזוהים בגרסה/hash |
| 3. Didactics לא הוזרק | Designer/didactic — #39 | lesson מקבל Didactics; small demo אינו מקבל תבנית שיעור מלאה |
| 4. שני briefs מלאים | Intent קומפקטי — #38/#39 | Intent ללא beats/layout; visual מקבל תוצר מאושר בלבד |
| 5. Director הקדים storyboard | גבולות role ו־schema — #38 | fixtures התנהגותיים והרצה אמיתית מאמתים חלוקת אחריות |
| 6. Designer בעיקר שימר עשרה beats | phase דידקטי לפני visual — #39 | fixture לא קוהרנטי מחזיר NOT_READY עם broken link |
| 7. רישום target יחיד מראש | logical scenes ורישום מאוחר — #39/#40 | zero targets → שני logical scenes → שני resolved targets/tasks |
| 8. מפעיל תיקן Creator ידנית | diagnostic/case ל־Creator — #40/#41 | תיקון חוזר ל־thread המקורי ומשמר סצנה אחרת |
| 9. skill מניח כלים לא זמינים | חלוקת model/service — #40 | טקסט מוזרק נטול הוראות להפעלת כלים אצל המודל; checks נשארים unchecked |
| 10. שימוש נצפה ללא baseline השוואתי | phase usage/coverage — #43 | סכימה לפי invocation, חסר אינו אפס; אין טענת חיסכון |

## בדיקות בסיס

סביבה: Windows, Python 3.11 בסביבת `.venv`, pytest 8.4.2, jsonschema 4.26.0 ו־manim-studio 0.1.0. פרטי Python/platform מלאים במצאי המקורות. לא שונו ציפיות בדיקה ולא תוקן קוד במהלך הבסיס.

### ניסיונות מקדימים

1. suite ממוקד עם temp ברירת מחדל של sandbox נתקל ב־WinError 206. הריצה הראשונה הופסקה; probe ממוקד עם `-x` שחזר error אחד ב־setup. אין סיכום suite תקף להרצה שהופסקה.
2. ניסיון עם `--basetemp=.test-tmp/v2-specialization-base` לפני יצירת תיקיית האב הסתיים ב־10 passed / 109 errors של setup. זהו כשל בהכנת ההרצה; הוא אינו baseline תפקודי. תיקיית האב נוצרה והבדיקות הורצו מחדש.
3. חבילת entry points עם basetemp קצר אך tempfile רגיל: 64 passed / 6 failed. כשל אחד הוא CRLF/LF; חמשת האחרים נעלמו בריצה עם tempfile קצר, ללא שינוי קוד.

### חבילת כניסות ותאימות קיימת — תוצאה סופית

קבצים: test_project_builder, test_project_verifier, test_catalog, test_staged_edits, test_authoring_sessions, test_studio_cli.

**69 passed / 1 failed**, 13.06 שניות, אזהרת audioop deprecation אחת. הכשל:

`ProjectBuilderTests.test_generated_clients_receive_identical_canonical_skill_and_explicit_mode_gate` — השוואת bytes של Creator מקורי עם CRLF מול עותק שנכתב עם LF. הכשל קיים על קוד הבסיס שלא שונה, ומתאים לתיאור היסטורי; לא תוקן ולא הוסתר בשינוי assertion.

הפקודה הפעילה `pytest.main` מתוך `.venv/Scripts/python.exe` עם `tempfile.tempdir`, `TMP` ו־`TEMP` מכוונים לתיקייה ייעודית `.manim-studio/specialization-baseline/tmp`, ועם `--basetemp=.test-tmp/v2-entry-02`. דוח JUnit מקומי: `.manim-studio/specialization-baseline/entry.xml`.

### חבילת workflow/runner/research

קבצים: test_workflow_v2, test_workflow_revisions_research, test_workflow_completion, test_agent_runner, test_research_lifecycle, test_research_integrity, test_research_export.

הרצה בתוך sandbox עם basetemp קצר: **91 passed / 28 failed**, 400.17 שניות. נצפו Access denied בארכוב research ו־storage_or_export_error, וכן נתיב tempfile ארוך ב־combined authoring. אין לראות בה כישלון פונקציונלי מאומת של כל 28 התרחישים; כמה מהם נעצרו לפני הקריטריון שאותו הם אמורים לבדוק.

הרצה חוזרת מחוץ ל־sandbox לאחר בקשת הרשאה, עם tempfile קצר ו־JUnit, הסתיימה ב־**119 passed**, 345.12 שניות, ואזהרת audioop deprecation אחת. כל 28 התרחישים שנכשלו בהרצה המוגבלת עברו ללא שינוי קוד; ההבדל הוא סביבת ההרצה ונתיבי tempfile. אין שינוי ב־process_windows.py או חקירת מנגנון התהליכים כחלק מסקירה זו.

דוח JUnit מקומי: `.manim-studio/specialization-baseline/workflow.xml`. רשימת קובצי הבדיקה זהה לזו שבהרצת ה־sandbox, עם `--basetemp=.test-tmp/v2-base-02`, ועם tempfile/TMP/TEMP באותה תיקייה קצרה שבה השתמשה בדיקת הכניסות. בסך הכול נבדקו 189 מקרים בשתי החבילות הסופיות: **188 passed / 1 failed**. לא הורצה כל חבילת הבדיקות של המאגר, ואין לחבר לספירה זו הרצות חוזרות או ניסיונות setup.

ראיות מקומיות נמצאות תחת `.manim-studio/specialization-baseline/`: דוחות JUnit, packets מלאים וסביבת הבדיקות שנשמרה ב־`test-workspaces/`. סיכום ממוספר שלהן נמצא ב־[baseline JSON](workflow-v2-38-40-baseline-results.json). קבצי runtime לא צורפו ל־Git; inventory וממצאים תמציתיים כן נכתבו לתיעוד.

בדיקות JSON, קישורי תיעוד מקומיים ורווחי סוף שורה עברו. לא הופעלו מודל אמיתי, render אמיתי או export של תוצר משתמש; test subprocesses ו־export fixtures אינם פיילוט.

## שער המשך

מוכנים לסקירת הדיזיין המשותף עם תוצאות הבסיס שלעיל. Director v0.1 נבחר במפורש על ידי המשתמש כמקור שנבדק, וגרסתו תישמר ב־provenance. האישור למקור אינו אישור מימוש; נדרש אישור נפרד לדיזיין, לפי בקשת המשתמש ושער שלב 1 בתוכנית. כשל CRLF/LF יישאר במפת הבסיס ולא יוסתר, ואינו מצדיק הרחבת היקף המשימה לתיקוני סביבה לא קשורים.
