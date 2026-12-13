# דיזיין #37: בקר Workflow v2 ושלוש לולאות

תאריך: 13.12.2026. סטטוס: מימוש מקומי ובדיקות offline הושלמו; checkpoint האינטגרציה האמיתית ממתין לאימות research capture שבחר המשתמש. התחביר הממומש מפורט ב־[מדריך ההפעלה](../workflows/experimental-workflow-v2.md); דוגמאות התכנון להלן אינן כולן תחביר CLI סופי.

Issue: [#37](https://github.com/alonshoa/Manim-Studio/issues/37), הורה [#34](https://github.com/alonshoa/Manim-Studio/issues/34). תלויות: [#35](https://github.com/alonshoa/Manim-Studio/issues/35) ו־[דיזיין #36](workflow-v2-36-context-contracts-he.md).

## ההחלטה והבסיס

נוסיף `WorkflowController` ב־Python, במסלול opt-in מפורש `studio workflow`. הבקר מנהל Intent → Design → Production, אישורים, תלויות ו־next action; סוכנים מחזירים הצעות בלבד. מחזור כל שלב הוא בקשה → הצעה → בדיקה → אישור או תיקון. נשמור snapshot אטומי ופקודות idempotent, ונפעיל לכל היותר run אחד באותו runner store. אין daemon חדש או כתיבה ישירה של מודל לקובצי המקור.

הבסיס שנבדק הוא commit מקומי `5a671f2` בענף `codex/workflow-v2-agent-runner`, ב־`C:/Users/shoaa/.codex/worktrees/workflow-v2/Manim-Studio`. ממשקי #35 בפועל הם `start(RunRequest)`, ‏`resume(RunRequest, thread_ref)`, ‏`status(run_id)` ו־`cancel(run_id)`; `RunRequest.input_packet` הוא string. הבקר משתמש ב־protocol, בלי תלות ב־`CodexRunner.wait` שאינה חלק ממנו. במימוש #37 נוסף `lookup(request_id) -> RunHandle | None`, לקריאת האינדקס השמור בלי dispatch, כדי לשחזר handle שאבד גם בזמן cancellation.

בדקנו גם `AuthoringSessionController`, ‏`movie_sessions`, ‏`staged_edits`, ‏`project_builder`, מדיניות ה־Creator ודוח ההרצה של #35. דוח #35 מתעד checkpoint חיובי עם נראות חלקית והיעדר בידוד filesystem, לצד כשלים קיימים ברגרסיות. ה־checkout הראשי, שבעת התכנון היה ב־`06af198`, עודכן באישור המשתמש ל־`5a671f2` לפני המימוש. תוצאות האימות של המימוש הנוכחי מופיעות במדריך ההפעלה המקושר למעלה.

## גבולות האחריות

```text
CLI מפורש → WorkflowController → ContextBuilder / ArtifactRepository (#36)
                            → AgentRunner (#35) → הצעה מובנית
                            → ProductionAdapter → staged edits / render קיימים
```

לא מפעילים את `AuthoringSessionController` כבקר פנימי נוסף שמנהל את אותם אישורים. משתמשים בשירותי staged edits/render שמתחתיו דרך adapter קטן. ה־authoring CLI/RPC הקיים ממשיך לפעול בנפרד; #44 יוסיף UI בעתיד. research consent והשיוך לשיחת מחקר נשארים בשליטה הקיימת, ללא פתיחת מחקר או קשירת threads אוטומטית.

ב־#37 מחברים כבר סוכני Director/Designer/Creator אמיתיים, המבוססים על ה־skills הקיימים, דרך AgentRunner ו־ContextBuilder. החיבור כולל התאמת התוצרים לסכמות ושלוש לולאות שניתן להפעיל מקצה לקצה. #38–#40 יעמיקו את התפקידים ואת איכותם המקצועית על בסיס זה. הרצה עם #35 יכולה להחזיר `production_candidate` כ־Python/patch ב־JSON, אבל אינה יכולה להפעיל כלים או לכתוב workspace. Python יעביר את ההצעה לשירות staged קיים לאחר validation; אין הרחבה שקטה של `ExecutionPolicy`.

## תשתית התפקידים: skills קיימים

בבדיקה נמצאו שני skills רלוונטיים: `scene-planner` מותקן ב־`C:/Users/shoaa/.codex/skills/scene-planner/`, ו־`manim-studio-creator` נמצא ב־`.agents/skills/manim-studio-creator/` בענף #35. לא נמצא skill עצמאי בשם Designer; ה־scene-planner הקיים כולל במפורש visual language, beat script, narration ו־handoff, ולכן הוא התשתית גם ל־Designer. אלה שני תפקידים עם tasks ו־threads נפרדים, גם כשהם משתמשים באותו skill.

| תפקיד | skill ו־references קיימים | ההתאמה לחוזי #36 |
| --- | --- | --- |
| Director / Intent | `scene-planner/SKILL.md`, ‏`references/director-interview.md`, ‏`references/scene-brief-template.md`, ‏`references/manim-studio-handoff.md` | בירור קהל, מסר, ידע קודם, takeaway, היקף והנחות; הפקת `intent` עם מטרות וקריטריוני קבלה או `needs_context` |
| Designer / Design | אותו `scene-planner` ואותם references, עם intent מאושר כקלט | פיתוח Visual Language, Beat Script, Narration And Text ו־Manim Studio Handoff ל־`design`, ‏`style` ו־`scene_task`, כולל continuity |
| Creator / Production | `manim-studio-creator/SKILL.md` ו־`references/guided.md` או `references/flexible.md` לפי mode שנבחר | מימוש design מאושר ב־Python/patch מוצע, שימור IDs, beats ו־RTL; הפקת `production_candidate` לשירותי staged/render של הבקר |

נוסיף `RoleSkillBinding` כקונפיגורציה מפורשת: role, skill name, source revision/hash, רשימת references, adapter version ו־output schema hash. ה־ContextBuilder יטען snapshot מזוהה של תוכן ה־skill וה־references לשכבת global, ויצרף את manifest ל־packet ול־run provenance. אין להסתמך על גילוי אוטומטי ב־cwd של #35, ואין להטמיע נתיב משתמש מוחלט כמיקום חובה במוצר. במימוש נכלול עותק מגרסה מזוהה של `scene-planner` במשאבי הפרויקט, לצד ה־Creator הקיים, עם מקור ו־hash; שינוי skill באמצע task מחייב epoch/thread חדש.

נדרשת התאמה מפורשת לפורמט ולא רק צירוף SKILL.md לפרומפט: `scene-planner` דורש brief בעל שבע כותרות וטבלת beats מוגדרת. adapter של התפקיד ישמר את שבעת הסעיפים בתוכן מובנה שניתן להציג כ־brief, ובמקביל ימפה אותם לשדות #36. ב־Intent הפרטים החזותיים שטרם נקבעו יסומנו כהצעות/שאלות פתוחות, ולא כ־design מאושר; Designer יפתח אותם לאחר אישור הכוונה. לא נשמיט בשקט סעיפי skill ולא נציג מיפוי אוטומטי כבדיקת איכות. הסכמות והבדיקות יכסו את התאמת ה־brief לחוזה.

ה־skills הקיימים מניחים עבודה אינטראקטיבית וכלי פרויקט. ב־v2 הבקר מספק context וקוד נבחרים, מעביר שאלות משתמש דרך `needs_context`, ושומר בחירת mode ואישורים כך שלא נשאלים מחדש בכל thread. פעולות inspection, validate, render ו־apply המוזכרות ב־Creator מבוצעות דרך שירותי Python של הבקר; הסוכן מקבל ראיות ותוצאות בדיקה לסבב תיקון. יכולת שחסרה אינה מסומנת כהצלחה. גבול התכנון של `scene-planner` נשמר: הוא אינו יוצר קוד או patch; רק משימת Creator נפרדת אחרי אישור design עושה זאת.

הקבלה של #37 תכלול הרצה אמיתית של שלושת התפקידים עם snapshots של skills, תוצרים לפי schemas, תיקון בעקבות feedback ומעבר אישורים עד staged render ו־apply. בדיקות offline ישתמשו ב־test doubles של runner ושירותים לשם הזרקת כשלים; הם אינם מימוש התפקידים ואינם תחליף להוכחת האינטגרציה עם ה־skills.

## מודל הנתונים

| רשומה | שדות עיקריים |
| --- | --- |
| Workflow | schema version, project/workflow ID, root/catalog refs, mode מפורש, policy version, role skill bindings, generation, lifecycle, cursor, stages/tasks, approvals, command receipts, pending effects |
| Stage | intent/design/production, status, proposed refs, approved refs, dependency fingerprint, blocking questions |
| Task | task ID, role, scope/scene ID, epoch, state, attempt IDs, thread ref, packet ref/hash, expected dependencies, error |
| Attempt | request ID, run ID כשידוע, result import ref, runner status, superseded flag |
| Approval | actor משתמש, command ID, תוצר/refs+hashes, dependency fingerprint, expected generation, timestamp, scope מפורש |
| Effect | ID, סוג פעולה, command/attempt מקור, expected base, מצב prepared/applied/failed/uncertain, ראיות |

`proposed_ref` ו־`approved_ref` נפרדים. יצירת טיוטה חדשה אינה מוחקת אישור ישן. אם המשתמש ביקש להחליף upstream, descendants מסומנים stale ונחסמים עד אישור מחודש; ההיסטוריה המאושרת נשמרת לעיון/שחזור. מכונת המצבים אינה משנה status ב־run הסופי של #35: היא משנה את מצב task ויחסו ל־run.

לכל workflow ‏`generation` עולה בכל mutation. כל פקודה משנה דורשת `command_id` ו־`expected_generation`. בקשה חוזרת זהה מחזירה receipt קיים, גם אם generation כבר עלה; אותו command ID עם תוכן אחר נדחה. פקודה חדשה עם generation ישן נדחית לפני פעולה. הרשאות approval אינן מתקבלות מתוך פלט סוכן או מאירוע runner.

## מצבים ו־transitions

Lifecycle עצמאי: `ACTIVE`, ‏`PAUSED`, ‏`CANCELLING`, ‏`CANCELLED`, ‏`COMPLETED`. סיום מוצלח מצריך פקודת משתמש מפורשת; cancel אינו rollback.

מצב stage נגזר ממצבי tasks/refs: `PENDING`, ‏`WORKING`, ‏`WAITING_CONTEXT`, ‏`REVIEW_REQUIRED`, ‏`APPROVED`, ‏`BLOCKED`, ‏`STALE`. ל־task: `READY`, ‏`DISPATCH_PENDING`, ‏`RUNNING`, ‏`WAITING_CONTEXT`, ‏`REVIEW_REQUIRED`, ‏`APPROVED`, ‏`FAILED`, ‏`INTERRUPTED`, ‏`CANCELLED`, ‏`SUPERSEDED`.

| פעולה/אירוע | תנאי | תוצאה |
| --- | --- | --- |
| start | project תקין, mode ו־model מפורשים | workflow ACTIVE; task Intent READY |
| advance | ACTIVE, task READY, deps מאושרים | שמירת dispatch intent; יצירת run; RUNNING |
| run הצליח | packet deps עדיין תקפים; schema+semantic validation | פרסום draft; REVIEW_REQUIRED |
| needs_context | output תקין מסוג זה | WAITING_CONTEXT; שאלות ב־status |
| supply-context | source/answer מורשים ותואמים policy | continuation מפורש, או task חדש אם upstream השתנה |
| approve | ref נוכחי, hashes/deps/generation תקפים, אין blockers | stage/task APPROVED; הכנת השלב הבא |
| revise/reject | ref מפורש ו־feedback | supersede להצעה; task תיקון READY או BLOCKED עד שסופק feedback |
| כשל/timeout | אירוע terminal של runner | FAILED עם שגיאה ו־next action; approved refs נשמרים |
| worker מת/סיום עמום | reconciliation של runner | INTERRUPTED; אין replay אוטומטי |
| pause | lifecycle ACTIVE | PAUSED, אין dispatch נוסף; run שכבר עובד רשאי לסיים |
| resume workflow | PAUSED | reconcile ואז ACTIVE; לא יוצר run בעצמו |
| cancel | אינו terminal | CANCELLING, cancel ל־run פעיל, ואז CANCELLED אחרי terminal/reconciliation |
| finish | כל tasks הפעילים אושרו ואין effects עמומים | COMPLETED; אין export אוטומטי |

הפעלה של stage מתקדם עם intent/design לא מאושרים נדחית. הצעה מאוחרת מ־run שכבר בוטל או superseded נשמרת כראיה/טיוטה אך אינה מתקדמת לשלב הבא. cancellation מנצח אישור חדש מרגע שנשמר `CANCELLING`. בקשת approve בזמן PAUSED נדחית; אפשר לקרוא תוצרים ואז לחזור לפעילות במפורש.

`next_action` נגזר מאותם guards המשמשים mutations; הוא אינו נשמר כהוראה עצמאית שעלולה להתיישן. status מחזיר lifecycle, cursor, generation, refs מוצעים/מאושרים, מצב stale/blockers, active run, last error, ורשימת פעולות מותרות עם הסיבה לפעולה המומלצת.

## Guided ו־Flexible

אין ברירת מחדל ל־mode. המדיניות נשמרת ב־snapshot ונבדקת בקוד, בנפרד מהפרומפט. שינוי mode דורש פקודה מפורשת ו־generation צפוי; הוא אינו מאשר דבר בדיעבד.

| החלטה | Guided | Flexible |
| --- | --- | --- |
| Intent | הצעת narrative/outline ואישור לפני Design | אפשר לייבא intent תמציתי קיים; המשתמש מאשר את ה־ref המדויק |
| Design | אישור storyboard לפני Production | אפשר להתחיל מ־design קיים ולבחור scene; נדרש אישור design מדויק לפני Production |
| תיקון מקומי | אישור כל הצעה | ניווט ישיר ל־task מאושר או יבוא מקור קיים; אישור ממוקד לפני apply |
| שינוי upstream | עצירת downstream ותיקון התלויות | אותה הגנה; אפשר לבחור scope קטן, בלי עקיפת stale checks |
| export וסיום | בקשה ואישור מפורשים | בקשה ואישור מפורשים |

Flexible מפחית שאלון וסדר ניווט כפוי, אך אינו מבטל את דרישת #37 ל־design מאושר. יבוא משתמש הוא תוצר עם provenance אנושי שעובר schema; פקודת import לבדה אינה approval. אפשר להציג bundle לאישור אחד אם כל refs כבר קיימים ונסקרו; הוא אינו מאשר תוצרים עתידיים. בפעם הראשונה נדרשת גם בחירת mode מפורשת בהתאם למדיניות ה־Creator הקיימת.

## תיקונים ותלויות

`revise --stage intent|design|production` בוחר במפורש את יעד התיקון. Feedback מצביע ל־ref ול־scene/beat רלוונטיים. אותו task/role עם upstream fingerprint זהה יכול לחדש thread קיים באמצעות `resume(request, thread_ref)` ו־request ID חדש. תיקון שדורש upstream חדש מקבל task ID ו־thread חדשים; אין `--last` או חידוש thread של תפקיד אחר.

שינוי Intent פוסל להמשך את Design וכל Production שתלויים בו. שינוי style/design פוסל רק descendants בגרף, אבל ב־v1 תוצר Design הוא bundle אחד ולכן שינויו דורש אישור מחדש של ה־bundle ושל tasks התלויים בו. אופטימיזציה לפי שדות נשארת להמשך. שינוי continuity של scene מסמן גם סצנות תלויות. מקורות שכבר הוחלו נשארים קיימים ומוצגים כ־outdated; הבקר אינו מבצע rollback אוטומטי.

אין פיתוח של router חכם ב־#37; בקשת משוב ללא יעד חד־משמעי נעצרת עם `revision_target_required`. ה־controller מספק את מנגנון התיקון ש־#41 יוכל להפעיל בעתיד.

## שמירה, dispatch ושחזור

אחסון תחת `.manim-studio/workflow-v2/`: תיקיות runner הקיימות לצד `workflows/<id>/state.json`, ‏packets ותוצרים בלתי משתנים. נעילת workflow מגינה על snapshot; נעילת runner מגינה על store ההרצות. לא מחזיקים נעילה אחת בזמן קריאה שעלולה לקחת את השנייה. runner נשאר סדרתי לכל store, גם בין workflows.

`state.json` הוא מקור הסמכות היחיד ל־approvals, receipts ו־effects. הוא נכתב באמצעות temp+flush+fsync+`os.replace` באותו volume, כפי שממומש ב־`agents.store.write_json`. receipt והמעבר נשמרים באותה כתיבה. audit log, אם יתווסף, הוא נגזר ואינו מקור מצב שני. orphan artifacts אחרי קריסה אינם מאושרים.

Dispatch מתבצע כך:

1. תחת נעילת workflow, אימות generation/guards ושמירת packet immutable, request payload מלא, request ID דטרמיניסטי ל־attempt ו־effect במצב prepared; task הופך ל־DISPATCH_PENDING.
2. מחוץ לנעילה, `runner.start` או `runner.resume` עם אותה בקשה בדיוק.
3. תחת נעילת workflow, שמירת handle/run ID. אם cancel/pause/revision התחרו במהלך dispatch, ההחלטה החדשה נשמרת; run לא מורשה מקבל cancel ואינו יכול לקדם stage.
4. completion נצרך פעם אחת לפי run ID ו־result hash, ועובר validation של #36 לפני draft publication.

קריסה בין 2 ל־3: אותה בקשה ו־request ID מוגשים שוב; #35 מחזיר את ה־handle הקיים מהאינדקס שלו ואינו משגר turn נוסף. אם #35 שמר run לפני spawn ואז קרס, ה־run ישוחזר/יסומן interrupted על ידו; הבקר אינו מייצר request ID חדש כדי לעקוף זאת. נעילה זמנית תפוסה או `runner_busy` משאירים dispatch ממתין ומחזירים next action, ללא busy loop.

לאחר restart קוראים snapshot, מאמתים schemas/refs, פונים ל־`runner.status` לכל attempt שאינו consumed, מייבאים תוצאה סופית פעם אחת ומטפלים ב־pending effects. worker חי ממשיך בבעלותו; אין הפעלת מודל מתוך `status`. פקודת `advance` מתירה dispatch חדש; `resume` של workflow רק משחררת pause. `retry` או `continue-task` הן בחירות מפורשות אחרי failed/interrupted, תמיד attempt ו־request ID חדשים. thread חסר דורש התחלה חדשה מפורשת עם packet נבחר; אין fallback שקט.

## גבול Production ושירותים קיימים

`ProductionAdapter` מוצע עם `prepare`, ‏`validate`, ‏`preview`, ‏`apply`, ‏`reconcile`. הוא משתמש ב־`propose_scene_patch`, ‏`validate_scene_patch`, ‏`render_scene_patch` ו־`apply_scene_patch`. פלט סוכן לא יכול לקרוא להם בעצמו. source/base checksum נבדקים לפני proposal ושוב לפני apply; רק target רשום ו־scope מאושר מותרים. הקוד נשאר Python רגיל וקטלוג קיים.

בדיקת schema של patch אינה בדיקת תקינות Manim. לפני אישור Production נדרשים staged validation מוצלח, draft render מוצלח, ו־refs לראיות בדיקה/סקירה. אישור מתייחס ל־proposal ID, checksum של המקור המוצע, design ref ו־preview build ID. שינוי staged source אחרי preview פוסל ראיות ואישור. `apply_scene_patch(confirm='apply')` נקרא רק מכוח פקודת אישור משתמש שנשמרה, לא מכוח אישור Design.

אין הבטחת exactly-once אוטומטית לפעולות שירות קיימות: `apply_scene_patch` כותב canonical source לפני כתיבת metadata, ולכן קריסה ביניהן אפשרית. לפני apply נשמרים expected base/result checksums ו־effect ID. שחזור: checksum תוצאה צפויה + ראיות תואמות מאפשרים reconciliation ל־applied; base ללא שינוי מאפשר ניסיון חוזר תחת אותה כוונת אישור; תוכן אחר או metadata עמום מחזירים `effect_uncertain` ועוצרים להחלטת מפעיל. לא מייצרים proposal חדש ולא דורסים שינוי חיצוני כדי להסתיר עמימות.

נדרשת בעלות כתיבה לפרויקט בעת mutation. adapter יקבל נעילת project משותפת במסלול v2 ויבדוק מקור מיד לפני apply; המסלול הישן אינו מכבד כיום בהכרח נעילה זו. ב־v1 יש לתעד שאין תמיכה בעריכה מקבילה דרך הבקר הישן באותו target, ולדחות שינוי מקור שזוהה. לפני תמיכה בכמה כותבים נדרשת נעילה משותפת גם בשירות apply עצמו. אין להציג filesystem lock מקומי לבקר כהגנה מפני עורך חיצוני.

יצירת target/catalog חדש נדרשת ל־production מלא: ב־#37 adapter ראשון פועל על target קיים, ובדיקות שלוש הלולאות משתמשות בפרויקט fixture מאותחל. ה־CLI מפנה ל־project init/target setup הקיים כשאין target. #40 ירחיב יצירת סצנות באמצעות השירותים הקיימים עם effects מזוהים; אין צורך להמציא פורמט catalog חדש בשביל checkpoint הבקר.

## ממשק מפעיל מינימלי

נבחר CLI בשלב זה; RPC יכול לעטוף אותו שירות בהמשך. דוגמה מוצעת ל־fixture/יעד קיים:

```text
studio workflow start --project <path> --mode guided --model <model> --request-file brief.json --command-id c1 --json
studio workflow status <id> --json
studio workflow advance <id> --expected-generation <g> --command-id c2 --json
studio workflow approve <id> --stage intent --artifact <id>:<revision> --hash <hash> --expected-generation <g> --command-id c3 --json
studio workflow revise <id> --stage design --feedback-file feedback.json --expected-generation <g> --command-id c4 --json
studio workflow pause <id> --expected-generation <g> --command-id c5 --json
studio workflow resume <id> --expected-generation <g> --command-id c6 --json
studio workflow cancel <id> --expected-generation <g> --command-id c7 --json
```

`approve` של design bundle יכלול manifest ref המזהה את כל scene task refs; אישור Production יכלול גם preview/proposal refs. פקודות נוספות באותו שירות: `import`, ‏`supply-context`, ‏`retry`, ‏`continue-task`, ‏`set-mode`, ‏`finish`. כל הפקודות המשנות דורשות command ID ודור צפוי. ברירת ההפעלה של `studio workflow` היא התפקידים המבוססים על skills דרך runner אמיתי. הזרקת test doubles נעשית דרך תשתית הבדיקות; אין fallback לסוכן מדומה בכשל אמיתי.

מסלול הפעלה: start → advance ל־Intent → status וסקירת draft → revise או approve → advance ל־Design → סקירת bundle ואישור → advance לכל Production task → preview ואישור apply → finish מפורש. הפקודות מחזירות refs ונתיבים לקריאת התוצרים; אין צורך ב־UI חדש. export נשאר בקשה נפרדת בשירות הקיים.

קודי שגיאה מוצעים: `invalid_transition`, ‏`stale_generation`, ‏`stale_approval`, ‏`dependency_stale`, ‏`context_required`, ‏`context_budget_exceeded`, ‏`approval_required`, ‏`revision_target_required`, ‏`effect_uncertain`, ‏`target_setup_required`. שגיאות runner נשמרות עם קוד המקור ו־run ID, ללא החלפת ספק/model או retry אוטומטי.

## תוכנית מימוש ואימות

| שלב | תוצר מוצע |
| --- | --- |
| 1 | `workflow_v2/state.py`, ‏`transitions.py`: מודל ו־pure guards/next action, טבלת מעברים |
| 2 | `store.py`, ‏`controller.py`: CAS לפי generation, receipts, dispatch/reconciliation וחיבור #35/#36 |
| 3 | `role_skills.py`, ‏`roles.py`: snapshots/bindings של skills קיימים, adapters לתפקידי Director/Designer/Creator, מיפוי brief לסכמות וחיבור ל־runner אמיתי |
| 4 | `production.py`: adapter לשירותים קיימים ו־test doubles לבדיקות state ללא Manim/model |
| 5 | CLI opt-in ו־operator walkthrough ב־`docs/workflows/experimental-workflow-v2.md` |
| 6 | בדיקות חוזים, E2E דטרמיניסטי, crash injection ורגרסיות, והרצת אינטגרציה אמיתית של שלושת התפקידים המבוססים על skills; דוח checkpoint |

| קריטריון קבלה | תרחיש נדרש |
| --- | --- |
| כל שלוש הלולאות | Director/Designer על בסיס scene-planner ו־Creator על בסיס manim-studio-creator, דרך runner אמיתי; תוצרים מאומתים, feedback ותיקון, רצף אישורים עד render/apply וסיום; בדיקות דטרמיניסטיות נוספות מכסות rejection ותיקון בכל לולאה |
| שימוש מוכח ב־skills | skill/reference hashes ב־packet וב־provenance, שבעת סעיפי brief וטבלת beats נשמרים במיפוי, mode reference מתאים, skill חסר או גרסה שהשתנתה אינם עוברים בשקט |
| אכיפת policy | ללא mode נדחה; שני modes, import ו־mode change; Production ללא design מאושר נדחה; מחקר נשאר כבוי ללא consent |
| אישורים תקפים | hash/ref/generation ישנים, blocker פתוח, dependency stale, output של סוכן שמנסה לאשר, preview שהשתנה |
| שמירת approved refs | failed/interrupted/cancel ותיקון upstream אינם מוחקים revision מאושר; תוצאה מאוחרת אינה מתקדמת |
| restart ללא כפילות | crash לפני/אחרי dispatch ולפני שמירת handle; אחרי completion לפני import; duplicate command; מספר start calls/turns מוכח ב־runner double; restart גם במהלך walkthrough אמיתי |
| effects ושירותים | crash אחרי source write ולפני metadata; base חיצוני שונה; apply ללא preview; orphan artifact; שני מפעילים עם generation זהה |
| שליטה בזמן run | pause עם run פעיל, cancel מול completion/dispatch, resume ללא שליחה חדשה, context request וחידוש task מתאים |
| תאימות | suites קיימים של CLI/MCP/authoring/movie/staged edits/project/catalog/research ו־runner; smoke של adapter מול fixture עם render אמיתי |

בדיקות מכונת המצבים משתמשות ב־scripted implementation של `AgentRunner` שמאפשר לקבוע outputs ונקודות קריסה. `agents.fake.FakeRunner` של #35 משמש בנוסף לבדיקת חיבור subprocess מקומי; אין להניח שה־fixture הנוכחי שלו כבר יודע לייצר את כל סכמות התפקידים. fault injection יבדוק תופעות חיצוניות ומניעת turns כפולים, מעבר לבדיקת enum בלבד. בדיקות אלה מבודדות את תשתית הבקר; הוכחת התפקידים נעשית בהרצה נפרדת עם skills ומודל אמיתי.

הרצת האינטגרציה האמיתית תהיה פקודה מפורשת מחוץ ל־CI הרגיל, עם project fixture ויעד קיימים, בחירת mode ו־model, אישורי מפעיל ותקציב זמן/מספר invocations מוגדר. היא צורכת מכסה בחשבון הקיים. הדוח יכלול skill bindings, packet/artifact/run/thread IDs, בדיקות schema, feedback ותיקון, ראיות draft render/apply ו־restart, וכן usage שמגיע מ־#35. כשלי תוכן או חוזה נשמרים ומתוקנים באופן גלוי; אין החלפה בתשובת fixture כדי להשלים מסלול.

ב־regression נרשום failures חדשים בנפרד מהבעיות המתועדות על בסיס #35 ונריץ בסיס השוואה באותה סביבה. אין לקרוא לריצה עם כשל לא מוסבר green. שילוב adapter כולל render אמיתי לפרויקט fixture אינו מחייב קריאת מודל.

**Go ל־#38–#40:** שלוש הלולאות עוברות אינטגרציה אמיתית עם התפקידים המבוססים על ה־skills הקיימים; בדיקות דטרמיניסטיות מוכיחות gates, ‏stale checks ושחזור מכשלים; restart אינו משכפל turns שהושלמו, approved refs נשמרים, adapter מיישם הצעה רק לאחר preview ואישור, ואין regression חדש בלתי מוסבר. נדרשים דוח תרחישים ו־walkthrough שניתן לשחזר, עם ראיות לשימוש ב־skills בפועל. מעבר בדיקות doubles בלבד אינו מספיק ל־Go.

**No-go:** אפשר לעקוף אישור, לאבד revision מאושר, להפעיל שוב turn בעקבות restart או להחיל patch אחרי שינוי בלתי מזוהה. כשל כזה מתוקן בשכבת הבקר לפני השקעה באיכות התפקידים או UI. תכנון זה אינו מבטיח איכות שיעור או חיסכון; אלה נמדדים בהמשך.
