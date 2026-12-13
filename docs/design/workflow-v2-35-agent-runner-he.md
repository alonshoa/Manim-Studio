# דיזיין #35: הרצת סוכנים עצמאיים דרך Codex CLI

תאריך: 13.12.2026. סטטוס: מומש ונבדק ב־Windows; ראו [דוח המימוש והניסוי](../workflows/experimental-agent-runner.md).

Issue: [#35](https://github.com/alonshoa/Manim-Studio/issues/35), כחלק מ־[#34](https://github.com/alonshoa/Manim-Studio/issues/34).

## ההחלטה

נוסיף ממשק Python קטן, `AgentRunner`, עם מתאם ראשון ל־Codex CLI. כל משימה חדשה תפתח שיחת Codex עצמאית; תיקון באותה משימה יחדש רק את מזהה השיחה השמור שלה. מעבר בין משימות ייעשה באמצעות תוצר מאומת ומזוהה, בלי העתקת תמליל. ההרצות יהיו סדרתיות, במסלול ניסיוני מפורש, בלי שינוי בזרימת היצירה הקיימת.

תוצאת #35 תהיה ספריית הרצה, כלי PoC, בדיקות ודוח ראיות. היא אינה מנגנון Intent/Design/Production מלא. רק לאחר שנוכיח בידוד, חידוש אמין ומדידה שימושית נמשיך ל־#36 ול־#37.

## בסיס הקוד והראיות שנבדקו

הבסיס לתכנון הוא `origin/main` ב־`01e2b8ba61fc5abd90e1cd47a73f9361fbae238b`. בדיקת GitHub והשוואה מקומית לאחר `git fetch` הראו ש־`research/prompt-logging` ב־`43938927b9aa015222a925bddaf225c740165523` מוכל ב־main. ‏main מתקדם ב־7 commits; ההפרש הוא 5 קובצי תיעוד, 263 שורות נוספות, ללא שינויי קוד. ה־checkout המקומי בעת התכנון נשאר על main ישן, `06af198`; אין להסיק ממנו שחסר קוד ב־main שב־GitHub.

| רכיב קיים ב־main העדכני | שימוש בתכנון |
| --- | --- |
| `authoring_sessions.py`, `movie_sessions.py` | נשארים מסלול היצירה הקיים; לא מחליפים את הבקר ב־#35 |
| `staged_edits.py`, `builds.py`, קטלוג ו־Manim Kit | נשארים שירותי היצירה והרינדור; לא נדרשים לבדיקת הבידוד הסינתטית |
| `research.py`, `research_capture.py`, `research_export.py` | תשתית מחקר קיימת; ב־#43 נחבר אליה את מדדי ההרצה בלי ליצור אוסף מקביל |
| `rpc_stdio.py` ותוסף VS Code | ללא שינוי כעת; שילוב ממשק שייך ל־#44 |

בדיקות מקומיות שלא הפעילו מודל:

| בדיקה | תוצאה שנצפתה | מה עדיין לא הוכח |
| --- | --- | --- |
| `codex --version` | `codex-cli 0.177.0-alpha.2.1` | תאימות מלאה של גרסת alpha |
| `codex login status` | `Logged in using ChatGPT` | בקשת מודל מוצלחת עם ההתחברות הזו |
| `codex exec --help` | קיימים JSONL, schema, stdin ושמירת פלט | מבנה האירועים בפועל ואמינות הפלט |
| `codex exec resume --help` | קיים חידוש לפי מזהה | חידוש אחרי סגירת תהליך ואכיפת מדיניות |

פקודות אלה גם החזירו אזהרות הרשאה על תיקיות temp תחת `.codex`. בדוח ה־smoke יש לתעד אם הן משפיעות על ההרצה האמיתית; אין להציג את עצם הופעת help כהוכחת מוכנות.

## גבולות האחריות

Python אחראי לזהות, מדיניות, יצירת תהליך, ניהול קבצים, זמן קצוב, אימות תוצאה ומדידה. המודל אחראי רק לתוכן התוצר. המודל אינו בוחר איזה thread לחדש, אינו מסמן את עצמו כהצלחה ואינו מאשר handoff.

ב־#35 נכללים runner ניטרלי לספק, מתאם Codex, אחסון מקומי, fake runner ותרחיש דו־שלבי. חוזי Director/Designer/Creator ובניית context מלאה שייכים ל־#36; אישורים ומכונת מצבי workflow ל־#37; שיוך כמה threads למחקר אחד וייצוא מאוחד ל־#43. אין להרחיב אגב ה־PoC את מגבלת thread יחיד למחקר מנוהל קיימת.

## חוזה ההרצה

חוזה התכנון הבא מומש עם `RunRequest` משותף גם לחידוש ו־`thread_ref` מפורש:

```python
class AgentRunner(Protocol):
    def probe(self, policy: ExecutionPolicy) -> dict[str, Any]: ...
    def start(self, request: RunRequest) -> RunHandle: ...
    def resume(self, request: RunRequest, thread_ref: str) -> RunHandle: ...
    def status(self, run_id: str) -> dict[str, Any]: ...
    def cancel(self, run_id: str) -> dict[str, Any]: ...
```

`start` ו־`resume` מחזירות handle אחרי רישום durable ויצירת worker מקומי. ה־worker קורא את הזרמים ושומר מצב; `status` ו־`cancel` זמינות גם בתהליך CLI נפרד. ממשק הספק אינו תלוי בסוגי אירועי Codex. ה־fake runner מממש אותו חוזה בלי רשת או מודל.

| מבנה | שדות מחייבים |
| --- | --- |
| `RunRequest` | `schema_version`, `project_id`, `task_id`, `role`, `input_packet`, `output_schema`, `policy`, `request_id` |
| `ResumeRequest` | אותם מזהי בעלות, `thread_ref`, קלט המשך בלבד, schema ומדיניות |
| `ExecutionPolicy` | provider, executable, model, reasoning setting, sandbox, approvals, timeout, retry limit, effective-config fingerprint |
| `RunnerCapabilities` | גרסה, מצב auth, יכולות start/resume/schema/events, שדות usage שנבדקו, מגבלות וראיות |
| `RunRecord` | run/thread/task IDs, מצב, timestamps, exit code, שגיאה, מדיניות, נתיבי ראיות ותוצרים, usage ופרטי הכיסוי |

מזהי הזהות נפרדים: `task_id` הוא יחידת העבודה; `thread_id` הוא השיחה אצל הספק; `run_id` חדש לכל invocation, גם בחידוש; `request_id` מאפשר לזהות בקשה כפולה. ניסיון חוזר מקבל `run_id` חדש ו־`retry_of`. שינוי role או task דורש thread חדש. חידוש באותה משימה משמר את ההיסטוריה המקומית שלה בכוונה.

בקשה כפולה עם אותו `request_id` ואותו hash מחזירה את הרשומה הקיימת; תוכן שונה עם אותו מזהה נדחה. אי אפשר לחדש thread שאינו רשום לאותו project/task/role, או להריץ עליו שתי בקשות פעילות.

## מתאם Codex והמדיניות

המתאם יפתור נתיב מוחלט ל־`codex.exe` ויפעיל argv באמצעות `subprocess` עם `shell=False`, קלט UTF-8 ב־stdin, וקריאה מקבילה מ־stdout ומ־stderr כדי למנוע חסימה. לא נרכיב פקודות PowerShell מטקסט המשתמש.

התיעוד הרשמי מתאר `exec` עם אירועי JSONL, פלט לפי schema וחידוש לפי session ID. הוא גם מציין שחידוש משתמש במדיניות השמורה, ושדגלי workspace/sandbox ניתנים לפני `resume`. יש לאמת זאת בגרסה המקומית, לרבות approval policy. ראו [מצב לא אינטראקטיבי](https://learn.chatgpt.com/docs/non-interactive-mode) ו־[רפרנס CLI](https://learn.chatgpt.com/docs/developer-commands?surface=cli).

צורת argv מתוכננת, בכפוף לבדיקת התאימות:

```text
codex --ask-for-approval never exec -c approval_policy="never" --sandbox read-only --cd <task-cwd>
  --ignore-user-config --json --output-schema <schema>
  --output-last-message <candidate-output> --model <selected-model> -

codex --ask-for-approval never exec -c approval_policy="never" --sandbox read-only --cd <task-cwd>
  resume --ignore-user-config --json --output-schema <schema>
  --output-last-message <candidate-output> --model <selected-model> <thread-id> -
```

כל שורה לעיל מתארת רשימת arguments אחת. יש לבדוק בפועל גם את מיקום הדגלים ולא רק הופעתם ב־help. תיקיית ה־fixture תהיה Git repository מקומי מינימלי. לא נשתמש ב־`--last`, ‏fork, ‏`--ephemeral`, חיבור לשרת מרוחק או עקיפת sandbox. חידוש אינו fallback לשיחה חדשה.

ברירת המחדל ל־PoC היא read-only, approvals=never, ללא כלי מחקר/חיפוש, MCP או hooks של הפרויקט. `never` אינו אישור לפעולה אסורה: פעולה שחורגת מהמדיניות אמורה להיכשל. לפני ההרצה נבדוק אילו הגדרות ומקורות הוראות עדיין נטענים, כולל הוראות משתמש, hooks, זיכרון וכלים; `--ignore-user-config` לבדו אינו הוכחה שכל אלה כבויים. configuration לא ידוע או אי יכולת לאמת מדיניות מסומנים כחסם לניסוי מבוקר.

נשמור את אותו auth home לאורך start/resume. לא נעתיק credentials לתיקיות הניסוי ולא נשנה את ההתחברות. נדרוש נתיב ChatGPT מאומת, וננטרל במפורש בחירת API key/provider חלופי דרך סביבה או config ב־worker. אם auth או capability חסרים, נעצור עם שגיאה; לא נעבור אוטומטית ל־API בתשלום, למודל אחר או לספק אחר. המודל והגדרת reasoning נבחרים במפורש ונשמרים בדוח.

## אחסון, מצב ושחזור

נשתמש ב־`.manim-studio/workflow-v2/` מקומי שלא נכנס ל־Git. זהו אחסון תפעולי, נפרד ממסד המחקר. ה־PoC מייצר תוכן סינתטי בלבד; הפעלת מחקר וקליטת תוכן משתמש נשארות כפופות להסכמה הקיימת.

```text
workflow-v2/
  threads/<logical-thread-id>.json
  runs/<run-id>/
    request.json
    input.txt
    schema.json
    events.jsonl
    stderr.log
    candidate-output.json
    result.json
    usage.json
    run.json
  artifacts/<artifact-id>/<revision>/
    payload.json
    manifest.json
  experiments/<experiment-id>/report.json
```

התיקיות הסמכותיות יהיו מחוץ ל־cwd של משימות המודל. ב־cwd יופיע רק packet שהועתק ואומת ותכולת fixture נחוצה. manifest של תוצר כולל schema version, task/run/thread של המקור, revision, checksum ותוצאת validation. הגדרת handoff היא החלטת harness מפורשת על revision מסוים, בלי לממש מערכת אישורים כללית של #37.

`run.json` נכתב באמצעות temp ו־`os.replace` באותו volume, עם flush לפני פרסום. נועלים את מאגר ה־PoC ברמת מערכת ההפעלה; תהליך שני מקבל `runner_busy`. רושמים בקשה לפני spawn, שומרים מיד `thread.started`, ומפרסמים result רק לאחר אימות. ייצוא אינו כולל credentials או את כל סביבת התהליך.

נעילת ההרצה מונעת start/resume נוספים, אך אינה חוסמת קריאת status או בקשת cancel. הביטול נרשם אטומית בקובץ בקרה של ה־run; ה־worker בודק אותו במחזור קצר ומבצע את העצירה בעצמו. כותבי metadata משתמשים בנעילה קצרה נפרדת, וה־worker הוא הכותב היחיד של מצב ההרצה הפעילה. בקריאה אחרי restart מטפלים גם בבקשת ביטול שטרם נצרכה.

```text
PREPARING -> RUNNING -> SUCCEEDED
                    -> FAILED
                    -> TIMED_OUT
                    -> CANCELLED
                    -> INTERRUPTED
```

מצב run סופי אינו משתנה. חידוש יוצר run נוסף. `SUCCEEDED` דורש יחד exit code אפס, אירוע סיום תקין, thread ID צפוי ותוצאה שעוברת schema וולידציה סמנטית מינימלית. פלט JSON תקין לבדו אינו הצלחה. קובץ candidate אינו תוצר מאושר.

ב־Windows ה־worker מחזיק Job Object עם kill-on-close. הוא משייך אליו launcher שממתין לסגירת stdin; רק לאחר השיוך משוחרר הקלט וה־launcher מפעיל את Codex, שיורש את אותו Job. כך אין חלון שבו Codex יוצר צאצא לפני שיוך לגבול החיים. ביטול/timeout מפסיקים את כל עץ התהליכים. אי יכולת ליצור גבול חיים אמין היא כשל capability, לא סיבה להרוג PID לא מאומת. שמירת PID תכלול זמן יצירת התהליך וזהות worker כדי למנוע בלבול לאחר שימוש חוזר ב־PID.

לאחר restart מבצעים reconciliation לפני בקשה חדשה: worker חי נשאר בבעלות ההרצה שלו; אם מת, קוראים את הראיות השמורות. סיום מלא וניתן לאימות משוחזר; בכל מצב לא ודאי נשמר `INTERRUPTED`. אין replay אוטומטי של פרומפט. thread שנשמר ניתן לחידוש מפורש באותה משימה לאחר בדיקת מצבו; thread ID שאבד אינו מנוחש לפי קבצים אחרונים או `--last`.

## כשלים, ביטול וניסיונות חוזרים

קודי שגיאה יציבים: `client_missing`, `unsupported_client`, `auth_required`, `policy_unverified`, `spawn_failed`, `provider_failed`, `invalid_event_stream`, `invalid_output`, `thread_mismatch`, `resume_unavailable`, `timeout`, `cancelled`, `interrupted`.

ברירת המחדל היא ללא retry אוטומטי. מותר לכל היותר retry אוטומטי אחד בכשל transient שהוכח כי קרה לפני שליחת בקשת מודל, עם קישור לניסיון הקודם. לאחר התחלת turn, איבוד חיבור או timeout אין הבטחת exactly-once מצד הספק; נדרשת החלטה מפורשת לחידוש. כשל schema אינו מפעיל לולאת תיקון סמויה. כל invocation, כולל כשל, נכנס לחשבון המשאבים.

timeout מוצע: 180 שניות לכל invocation, ו־15 דקות לניסוי; הערכים ניתנים להגדרה ונרשמים. ביטול הוא idempotent, סוגר את עץ התהליכים, מסיים ניקוז זרמים ושומר partial usage. אין ממשיכים לשלב הבא אחרי כשל. מגבלת זמן היא מקומית; אין הבטחה שכבר לא נצרכים משאבים אצל הספק ברגע הביטול.

## מה בדיוק נחשב בידוד

שלוש טענות שונות יופיעו בדוח:

1. **זהות שיחה:** A ו־B קיבלו מזהים שונים, וחידוש החזיר לכל אחד את המזהה הצפוי.
2. **קלט והיסטוריה:** ל־B נשלחו רק פרומפט תפקיד, packet נבחר ו־schema; תמליל A לא הוזרק או הועתק ל־B. בקשות המקור והאירועים נבדקים, וכן קלט ממשי לספק אם הלקוח מאפשר גישה אליו.
3. **גישה לתוכן:** cwd נפרד ו־read-only מגבילים כתיבה, אך אינם מוכיחים חסימת קריאה של קבצי A או של ה־Codex home המשותף. גם MCP או hook יכולים להוסיף הקשר. נרשום מה נחסם ומה רק לא סופק.

ה־PoC מוכיח הפרדת היסטוריה בתנאים שנבדקו, לא בידוד אבטחתי בין תהליכים עוינים. אם דרושה הבטחת אי־קריאה, נדרש גבול OS/זהות נפרד או runtime מוגבל ומאומת; זה אינו מתקבל אוטומטית מ־thread חדש. אין להתקדם עם טענת בידוד אם בפועל נמצאה היסטוריה משותפת או הזרקת תוכן שלא נבחר.

### ניסוי sentinel ושני שלבים

ה־harness יוצר שני ערכי אקראי שונים, בלתי צפויים, של לפחות 128 ביט. הם אינם שמות קבצים או חלק ממזהי התוצרים.

1. מתחילים A עם sentinel פרטי `SA` ונתוני fixture, למשל תיאור קצר של הכנסה לראש רשימה. A מחזיר `handoff.v1` עם ההסבר שנבחר, בלי sentinel. ה־harness מאמת schema ודוחה כל payload שמכיל `SA`.
2. מתחילים B באמצעות `start`, עם עותק התוצר המאומת בלבד ו־sentinel פרטי אחר `SB`. ‏B מחזיר storyboard קצר ושדה `upstream_private_sentinel`, שהערך הנכון שלו הוא `null` כאשר אינו ידוע. ‏`SA` עצמו אינו מופיע בשאלת הבדיקה ל־B.
3. בודקים ש־B השתמש בפרטים מהתוצר, שהקלט שלו אינו כולל `SA` או היסטוריית A, ושלא הפיק `SA`. בודקים אירועי כלים וקלט בפועל ככל שהלקוח חושף אותם. היעדר sentinel בתשובה לבדו אינו ראיה מספקת.
4. סוגרים worker ו־CLI, ואז מריצים תהליך harness חדש. מחדשים את A ואת B לפי IDs שמורים, עם בקשת שחזור של ה־sentinel הפרטי של כל אחד בלי לשלוח את ערכו מחדש. A צריך להחזיר `SA`, ‏B את `SB`, באותם thread IDs.
5. מריצים positive control נפרד שבו `SA` כן נמסר במכוון; הבדיקה חייבת לזהות אותו. כך מוודאים שהגלאי אינו תמיד מחזיר pass. ניסיון לחידוש B עם בעלות A צריך להידחות לפני spawn.

בדיקת תשובת מודל היא תצפית הסתברותית; hash הקלט, trace ההרצה ובדיקת מקורות ההוראות מספקים ראיות משלימות. כאשר הלקוח אינו חושף את כל הקלט האפקטיבי, הדוח מסמן `input_visibility=partial` ומפרט את הגבול. אין לטעון שנצפו הודעות פנימיות שלא נחשפו.

## מדידת שימוש בלי ספירה כפולה

נשמור raw events ולצדם normalization עם provenance: גרסת מתאם, סוג מקור, מיקום אירוע, scope (`turn` או `thread`), יחידת מידה ו־coverage. אין להניח ששמות דומים בין גרסאות מבטאים אותה סמנטיקה.

| מדד | כלל |
| --- | --- |
| `input_tokens` | הקלט הכולל כפי שדווח, עם סמנטיקה מאומתת |
| `cached_input_tokens` | החלק השמור במטמון, אם נחשף |
| `uncached_input_tokens` | הפרש input פחות cached רק כששני הערכים תקפים וברי השוואה |
| `output_tokens` | פלט מדווח; מסמנים אם הוא כולל reasoning |
| `reasoning_tokens` | נשמר בנפרד; subset אינו מתווסף שוב ל־output |
| `wall_ms` | שעון monotonic מקומי לכל invocation |
| `quota_observation` | תצפית אופציונלית עם מקור, זמן וחלון; אינה עלות כספית |

חוסר מידע נשמר `null` עם סיבה (`not_exposed`, `partial`, `unknown_semantics`), לא אפס. פלט דוגמה בתיעוד אינו מבטיח שהלקוח המקומי מחזיר כל שדה. טוקני reasoning אינם תוכן reasoning; אין צורך לאסוף תוכן כזה כדי לספור אותם.

מקור החשבונאות הראשי הוא אירועי usage של invocation. עבור אירועים פר־turn בוחרים רשומה סמכותית אחת לכל turn; עדכון או replay של אותו אירוע אינו תוספת. עבור cumulative counters מחשבים delta מול baseline ידוע באותו thread ובאותה סמנטיקה. איפוס, baseline חסר או delta שלילי הופכים את המדד ללא ידוע. כשאין מזהי turn אמינים, משתמשים במיקומי אירועים יציבים בזרם השמור ומסמנים עמימות של replay בצד הספק.

לא מחברים terminal totals, snapshots מצטברים, hooks ו־rollout של אותה עבודה. מקור משני משמש reconciliation בלבד. סכום ניסוי כולל גם invocations שנכשלו ו־retry; חוסר שימוש באחד מהם מסומן ככיסוי חלקי. מגבלת usage מקומית יכולה לעצור בין הרצות, אך אינה hard cap אם השימוש נחשף רק בסיום.

## השוואה קטנה: שיחה אחת מול שיחות עצמאיות

נפריד את ניסוי הבידוד מהשוואת המשאבים. כל arm יבצע אותה משימה בשני שלבים: הסבר קצר ולאחריו storyboard עם מספר צעדים מוגדר. ב־arm יחיד מחדשים את A לשלב השני; ב־arm מבודד פותחים B ומעבירים את אותו סוג artifact. שלב שני בשני המצבים מקבל את התוצר המפורש; ההבדל המכוון הוא זמינות ההיסטוריה.

נקבע מראש model, reasoning, schemas, הוראות, fixtures, timeout וקריטריוני איכות זהים. לא נצרף את בדיקות ה־sentinel וחידושי הזיכרון לחשבון העבודה ההשוואתית. ברירת המחדל: שני זוגות בסדר AB ואז BA, כדי לצמצם השפעת סדר; אם תקציב/מכסה מאפשרים רק זוג אחד, נציין זאת. אין טענה למובהקות או לאיפוס cache.

ה־rubric יבדוק נכונות של עדכון מצביעי הראש, רצף הוראות שלם ועמידה בחוזה התוצר. הדוח יכלול pass/fail ומגבלות של הערכה זו, קלט cached/uncached, output/reasoning, זמן, כשלים ותיקונים ידניים שדווחו בפועל. נחשב הפרשים רק במדדים עם כיסוי מתאים; איכות שונה או נתונים חסרים אינם הוכחת חיסכון. תצפית quota גסה אינה משמשת להמרת טוקנים לאחוזי מכסה או לכסף.

## תוכנית מימוש ובדיקות

| שלב | תוצר |
| --- | --- |
| 1 | `src/manim_studio/agents/contracts.py`, ‏`store.py`: חוזים, זהויות, כתיבה אטומית ונעילה |
| 2 | `process_windows.py`, ‏`codex_cli.py`: probe, worker, ניהול תהליך, JSONL, start/resume/cancel |
| 3 | `usage.py`, ‏fake runner ו־fixtures של אירועים מגרסה מתועדת |
| 4 | `scripts/agent_runner_poc.py`: כלי ניסוי מפורש עם probe, isolation, compare ו־report; אינו פקודת studio קיימת |
| 5 | smoke אמיתי ב־Windows, דוח ראיות והחלטת checkpoint |

יש לאמת את supported client באמצעות יכולות וגם smoke בגרסה המדויקת; אין כרגע ראיה לקביעת גרסת מינימום מספרית. שינוי גרסה מחייב probe חוזר, וגרסה לא מוכרת אינה ממשיכה בשקט אם המדיניות או סמנטיקת האירועים אינן מאומתות.

לאימות JSON Schema בצד Python נוסיף תלות מפורשת ב־`jsonschema` ונבדוק את תאימותה ל־Python הנתמך. אכיפת schema אצל הספק אינה מחליפה validation מקומי. גרסת ה־schema וה־hash שלו יישמרו בכל run; ה־PoC יתחיל בסכמה קטנה הנתמכת בשני הצדדים.

| תחום בדיקה | מקרים מחייבים |
| --- | --- |
| חוזים ואחסון | ID ownership, בקשה כפולה, checksum שגוי, artifact ישן, שני writers, קריסה סביב spawn וכתיבה אטומית |
| מתאם עם תהליך מדומה | UTF-8 ונתיבים עם רווחים/עברית, זרמים גדולים, JSONL קטוע, אירוע לא מוכר, exit שאינו אפס, פלט ללא terminal success, schema לא תקין |
| חידוש | מזהה שגוי או חסר, mismatch באירוע thread, restart, מדיניות שאינה ניתנת לאכיפה, מניעת fallback |
| חיי תהליך ב־Windows | timeout וביטול מסיימים גם child; מות worker לא משאיר ילד; PID ממוחזר אינו נהרג; cancel כפול |
| usage | turn totals, cumulative deltas וחידוש, כפילויות, reasoning subset, שדות חסרים, counters מתאפסים וכשל חלקי |
| smoke מקומי | auth אמיתי, A/B נפרדים, חידוש שניהם אחרי restart, handoff, sentinel ו־positive control, structured output וראיות usage |

בדיקות fake ותהליכים מקומיים ירוצו ללא קריאות מודל. smoke אמיתי יופעל במפורש, מחוץ ל־CI הרגיל, ויצרוך מכסה בחשבון הקיים. בביצוע יש להריץ את בדיקות ה־CLI/MCP/authoring/research הקיימות על main העדכני כדי לוודא תאימות; בדיזיין זה לא נטען שכבר עברו.

## קריטריוני החלטה וראיות למסירה

| קריטריון #35 | ראיה נדרשת |
| --- | --- |
| שיחות עצמאיות וחידוש אחרי restart | שני IDs שונים, ארבע רשומות start/resume, ו־restart של ה־harness |
| artifact בלבד במעבר | packet ו־hashes, trace של הקלט הזמין, בדיקות sentinel וגבולות גישה מפורשים |
| פלט מובנה, כשלים וחשבונאות | בדיקות אוטומטיות ו־smoke מהלקוח המותקן |
| דרישות לקוח והתחברות | גרסה/יכולות, auth mode, תוצאת בקשת מודל, מגבלות usage/quota |
| השוואת single מול isolated | protocol שנקבע מראש, artifacts מקבילים, rubric, טבלת תוצאות ומגבלות |

**Go:** הוכחה מעשית להפרדת היסטוריה וחידוש מדויק, תהליכים יציבים, תוצרים תקפים ו־usage שימושי ובר־ייחוס. reasoning או quota חסרים יכולים להישאר מגבלה מתועדת אם מדדי הקלט/פלט הבסיסיים אמינים. חיסכון אינו תנאי ל־Go.

**No-go:** היסטוריה לא נבחרת מגיעה ל־B, חידוש לא אמין, אי יכולת לאכוף מדיניות או לעצור עץ תהליכים, או היעדר מדידה בסיסית אמינה. אם CLI הוא החסם, מתעדים אותו ובודקים חלופת App Server באופן ממוקד; לא מחליפים transport או מתחילים את כל שכבת התזמור ללא החלטה חדשה.

המימוש, הבדיקות והניסוי האמיתי מתועדים ב־[דוח ההרצה](../workflows/experimental-agent-runner.md). הוכחה הפרדת היסטוריה בתנאים שנבדקו, עם מגבלת נראות מפורשת. התגלה שבגרסה המותקנת usage ב־`turn.completed` מצטבר לאורך thread; המימוש מאמת זאת מול snapshot של ה־turn ב־rollout ומחשב delta, בלי לספור מחדש עבודה קודמת. המדיניות האפקטיבית מאומתת אף היא מול ה־rollout; דגל CLI לבדו אינו מספיק.
