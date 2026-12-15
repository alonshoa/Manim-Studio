# דיזיין משותף #41 ו־#43: תיקונים, גרסאות וניסוי שניתן לבחון

תאריך: 13.12.2026. סטטוס: מימוש מקומי בבדיקה; פיילוט אמיתי ואישור משתמש לסגירת שני ה־issues עדיין נדרשים. [מדריך ההפעלה](../workflows/workflow-v2-revisions-research.md) מתאר את הממשקים הממומשים. מסמך זה מחליף את התכנון הנפרד של #43.

Issues: [#41 — Feedback & Revision Routing](https://github.com/alonshoa/Manim-Studio/issues/41), [#43 — Research & Resource Monitoring](https://github.com/alonshoa/Manim-Studio/issues/43). הורה: [#34](https://github.com/alonshoa/Manim-Studio/issues/34). בסיס: [#35](workflow-v2-35-agent-runner-he.md), [#36](workflow-v2-36-context-contracts-he.md), [#37](workflow-v2-37-controller-he.md).

סדר ההשלמה ובדיקות הקבלה מפורטים ב־[תוכנית ההשלמה מ־15.12.2026](workflow-v2-41-43-completion-plan-he.md); תוצאות המימוש והחסמים הנותרים מפורטים ב־[דוח הקבלה](../workflows/workflow-v2-41-43-acceptance-he.md).

## התוצאה המבוקשת

המשתמש יוכל לבחון שיעור, לתת משוב על בעיה מסוימת, להבין באיזה שלב צריך לתקן אותה ואילו סצנות יושפעו, לאשר את התיקון ולחזור לגרסה קודמת בעת הצורך. עבודה מאושרת שלא הושפעה תישאר שימושית. כאשר נבחר איסוף מחקר, כל התהליך יישמר עם התוכן, הגרסאות, ההחלטות והמשאבים, כך שאפשר יהיה לבדוק אותו גם לאחר סיום העבודה וללא תיקיות העבודה המקוריות.

היחידה המחברת את שני ה־issues היא **מקרה תיקון** (`RevisionCase`): משוב → החלטת ניתוב → תוכנית השפעה → ניסיונות ותוצרים → סקירה ואישור → החלה או חזרה לגרסה קודמת. אותם מזהים ואירועים מפעילים את הבקר ומאפשרים למחקר להסביר מה השתנה ולמה. אין מערכת משוב אחת ולוג מחקרי שמנסה לשחזר אותה בדיעבד.

התכנון כולל את שני ה־issues עד קבלה משותפת. חלוקת המימוש לשלבים היא סדר הנדסי; אינה דחיית ניתוב התיקונים לשלב עתידי נפרד.

## הבסיס שנבדק והפערים

נבדקו דרישות #41/#43 והממשקים המבוקשים ב־#39/#40, וכן הקוד בענף `codex/workflow-v2-contracts-controller`, על בסיס runtime ב־`77965c7`. קומיט התיעוד `f8f30be` אינו שינוי runtime. נבדקו `controller.py`, ‏`contracts.py`, ‏`artifacts.py`, ‏`production.py`, ‏`role_skills.py`, ה־runner ומנגנוני research/schema/capture/artifacts/export.

| מה קיים | מה חסר לסגירה המשותפת |
| --- | --- |
| שלוש לולאות, artifacts בלתי משתנים, approvals, generation/receipts ו־effects | מקרה תיקון עמיד שמחבר משוב, ניתוב, השפעה, תוצרים ואישורים |
| `revise/reject` על ההצעה הנוכחית | משוב גם על תוצר מאושר או היסטורי, ניתוב לשלב המקור ואישור כשיש עמימות |
| `_invalidate` מסמן שלבים שלמים כ־stale | גרף השפעה שמבדיל בין סצנה מקומית, תוכן משותף ועבודה שלא השתנתה |
| artifacts מצביעים ל־design bundle ול־style משותפים | הפרדה בין מקור היסטורי של תוצר לבין התלות הסמנטית שקובעת אם עדיין ניתן להשתמש בו |
| היסטוריית approved artifacts קיימת | בחירת מהדורה עקבית, rollback מפורש של בחירה ושל קוד, ו־export שמאמת את הבחירה |
| runner שומר request/events/usage/result וקושר threads | חיבור למחקר ושימור פלט זמין גם בניסיון שנכשל, נדחה או לא עבר schema |
| usage עם scope/baseline ו־null לחסר | חשבונאות מאוחדת בין ריצות ומקורות, עם הוכחת מניעת כפל וייחוס לתיקון |
| SQLite research, artifacts, timers, integrity ו־ZIP | ריבוי מקורות למחקר, ארכוב תוכן במהלך העבודה, ומבט משותף על תיקונים ומשאבים |

`research_sources.session_id` מוגבל כיום ב־UNIQUE וב־guard בקוד למקור אחד. `research_lifecycle.start` מסתמך גם על ספירות session מצטברות. ה־runner מכבה hooks ומסנן research env בכוונה. לכן חיבור המחקר ייעשה מצד Python, בלי להפעיל hooks אצל הסוכנים ובלי לשנות את מדיניות no-tools של #35.

#39/#40 מגדירים את העמקת Designer/Creator. במימוש המשותף נכלול את התאמות החוזים הנחוצות לגרף dependencies, handoff עצמאי, escalation ותיעוד draft/final על גבי adapters של #37. אין צורך להמתין לסגירת כל שיפורי התפקידים כדי לבנות את התשתית, ואין בכך טענה ש־#39/#40 הושלמו. אם הפיילוט יחשוף יכולת חסרה שחוסמת את המסלול, היא תטופל או תדווח כחסם לקבלה המשותפת.

## מסלול משתמש אחד

1. פותחים workflow במצב Guided/Flexible שכבר נבחר. מחקר נשאר opt-in נפרד; אם נבחר, מאמתים session, שיחת מפעיל, היקף תוכן ושימור לפני הרצת ניסוי שאמור להישמר.
2. יוצרים Intent, Design וסצנות עם האישורים הקיימים. כל approval בוחר refs מדויקים. נשמרת מהדורה מאושרת עקבית (`ApprovalEdition`).
3. המשתמש נותן משוב על טקסט, scene spec, קוד או preview מסוימים. פותחים RevisionCase עם הראיה שנבדקה והגרסה שעליה ניתן המשוב.
4. מוצגת הצעת ניתוב: השלב שבו צריך לתקן, הסיבה, ומה עדיין עמום. יעד מפורש של המשתמש מתקבל אם הוא תקין; במקרה עמום ממתינים לבחירתו לפני שינוי תוכן או פסילת אישורים.
5. מוצגת תוכנית השפעה: מה יתוקן, מה דורש סקירה, מה ניתן להשאיר, ומה לא ידוע. אישור התוכנית אינו אישור לתוכן החדש.
6. הבקר שולח עבודה רק לתפקידים ולסצנות הנדרשים. התוצרים החדשים, המשוב, בדיקות התלות וניסיונות הרינדור נקשרים לאותו case. כל הסלמה חוזרת לתוכנית השפעה גלויה.
7. המשתמש סוקר ומאשר את התוצרים וה־preview המדויקים. הבקר מאמת תלות וקוד, מחיל דרך staged edits ומפרסם מהדורה נוכחית חדשה. מהדורה קודמת נשארת בהיסטוריה.
8. מפיקים final render ו־delivery export רק ממהדורה תקפה ואחרי האישורים הנדרשים. אפשר לחזור למהדורה קודמת דרך תוכנית rollback. המחקר מציג את שרשרת התיקון, התוכן והעלות שנצפתה, וניתן לייצאו באישור נפרד.

תיקון טכני בסצנה אחת אינו דורש אישור מחדש לכל ה־Intent/Design; הוא עדיין דורש סקירת השינוי וה־preview. שינוי במטרת השיעור מחזיר ל־Intent ולסקירת השפעה על Design. המערכת אינה בוחרת עבור המשתמש מהו המסר הנכון.

לדוגמה: במהדורה E1 הסצנות A ו־B מאושרות. משוב על חיתוך טקסט ב־A פותח C1, מנותב ל־Production ונוגע רק לקוד/preview של A; במהדורה E2 נשמרים ה־refs והמדיה של B ללא קריאת מודל נוספת עבורה. משוב על מונח משותף פותח C2 ב־Design ומרחיב את הסקירה לכל הצרכנים שלו. בדוח הניסוי רואים את שני המקרים, את ההבדל בהשפעה ואת הריצות והמדיה ששימשו לכל החלטה, בלי לספור את יצירת B מחדש.

## המודל המשותף

| ישות | שדות וחוזה |
| --- | --- |
| `FeedbackRecord` | ID, actor, הטקסט המקורי, target ref מדויק, scene/beat/check אם ידועים, observed preview/build, observation, requested change, severity, acceptance criterion; לא משכתבים משוב ישן |
| `RevisionCase` | ID, feedback IDs, base edition, route decision, impact plan refs/revisions, state, related cases, attempts, result edition/outcome. מספר משובים יכול להתקשר למקרה בלי שכפול attempts |
| `RouteDecision` | proposed/confirmed stage ו־scope, `technical/semantic/mixed/unknown`, reason, ambiguity/questions, proposer, user confirmation וה־generation שאליו התייחסה |
| `ImpactPlan` | base edition, changed nodes/fields, dependency graph hash, affected/review-required/unaffected/unknown sets, נימוקים/ראיות, required tasks, conflicts ו־user approval |
| `DependencyNode/Edge` | node ref/hash, scope/scene, סמנטיקת edge, selectors לנתונים שנצרכו, confidence `declared/verified/unknown`, source code/asset/style/continuity refs |
| `ApprovalEdition` | ID, parent edition, intent/shared design/style refs, מפת scene specs וקוד/מדיה מאושרים, dependency attestations, approval receipts ו־content manifest. בלתי משתנה; current pointer נפרד |
| `WorkflowEvent` | ID, generation/local sequence, actor kind, case/feedback/plan IDs, stage/task/epoch, request/run/thread/turn, effect/build/edition, before/after refs, evidence refs ותוצאה |
| `ResearchBinding` | research project/session, workflow project/store identity, workflow ID, consent scope/receipt, capture epoch, experiment/condition revision, source boundaries ו־delivery watermark |
| `ContentRecord/UsageObservation` | inventory refs ל־bytes, policy/coverage/provenance; תצפית usage גולמית והחלטת reconciliation לאותה invocation. אלה נתוני מחקר כאשר האיסוף נבחר |

הבקר שומר את כל הנדרש להחלטות, התאוששות וגרסאות גם ללא מחקר: cases, plans, approvals, editions ואירועים תפעוליים מצומצמים. ההיסטוריה התפעולית אינה כוללת ארכיון מחקר אוטומטי של כל השיחות/streams. עם consent, המחקר מקבל את האירועים הרלוונטיים ואת התוכן המותר ומשמר אותם עצמאית. מזהי מחקר ומזהי workflow אינם מוחלפים זה בזה; store identity מונע איחוד IDs זהים בשני stores.

## ניתוב משוב ומצבי תיקון

| משוב | יעד התחלתי | המשך |
| --- | --- | --- |
| מיקום, קריאות, שגיאת קוד/רינדור, כאשר התכנון עדיין מתאים | Production של scene/group מפורש | תיקון מקומי; בלי שינוי upstream סמוי |
| דוגמה, קצב הסבר, storyboard, notation/continuity שאינם מממשים היטב את הכוונה | Design | שינוי specs/תוכן משותף וסקירת הסצנות התלויות |
| קהל, מטרה, takeaway, היקף או דרישות יסוד | Intent | שינוי חוזה Intent ואז סקירת השפעה על Design לפני Production |
| “לא ברור”, ראיה חסרה, או שילוב מספר סיבות | unresolved | שאלת הבהרה/הצעת חלופות; לא מנחשים ניתוב ולא פוסלים עבודה |

כללי ניתוב הם הצעה ניתנת להסבר, לא classifier שמאשר לעצמו שינוי. סוכן יכול להציע route/escalation; רק Python מאמת את הזהויות וה־guards, והמשתמש מאשר החלטה עמומה. יעד מפורש אינו עוקף תלות: Creator שמגלה צורך לשנות spec מחזיר escalation ולא “מתקן” את התכנון בקוד.

מצבי case: `OPEN → ROUTE_REQUIRED → IMPACT_REVIEW → APPROVED_TO_REVISE → WORKING → RESULT_REVIEW → RESOLVED`. אפשר גם `BLOCKED`, ‏`CANCELLED` או `SUPERSEDED`. `RESOLVED` דורש outcome מפורש: accepted/rolled_back/no_change, עם receipt מתאים; סיום ריצת סוכן לבדו אינו פתרון. כל מקרה שומר את תוצאות ניסיונותיו גם לאחר ביטול.

משוב על ref היסטורי נשמר עם אותו target. אם current edition השתנתה, מציגים diff ובחירה מפורשת: לבדוק אם הבעיה עדיין קיימת במהדורה הנוכחית, לפתוח case חדש נגדה, או לתכנן rollback. אין retarget אוטומטי. אישור plan עם generation/edition/graph ישנים נדחה ונדרש replan.

הגשת משוב אינה פוסלת אישורים. לאחר אישור impact plan, ההיקף המושפע מקבל `under_revision/review_required` ואינו מועמד ל־delivery נוכחי; ההיסטוריה המאושרת נשמרת. case blocking פתוח חוסם סיום/מסירה של ההיקף גם לפני פתרונו. משוב לא blocking שאינו מטופל יכול להיסגר/להידחות במפורש, בלי לסמן שהבעיה תוקנה.

## גרף תלות והשפעה ממוקדת

גרף refs של #36 הוא הוכחת provenance; כשכל scene תלויה ב־design bundle אחד, כל שינוי bundle נראה כאילו השפיע על כולן. נפריד בין provenance לבין גרף consumption שקובע תקפות. לשם כך נפרק את ה־design המאושר ל־shared narrative/style/assets ול־scene specs בעלי IDs יציבים, ונוסיף `DesignAssembly` שמאגד refs מדויקים. ה־Designer עדיין יכול להחזיר bundle; ה־adapter מפרסם nodes ו־assembly רק לאחר validation. היסטוריית bundle ישנה נשמרת.

כל scene packet כולל את selectors של התוכן שבאמת נצרך ואת hashes שלהם, וכן dependencies של continuity, קוד ונכסים. selector הוא מזהה objective/beat/asset או שדה schema מוגדר; אינו query חופשי. צריכה לא מוצהרת, shared source לא מפוענח או חסר בתלות מסומנים unknown ומרחיבים סקירה באופן שמרני. היעדר edge אינו הוכחה לעצמאות.

תוכנית ההשפעה מחושבת כך:

לפני יצירת candidate התוכנית היא prospective: היא מגדירה את היעדים, selectors המותרים לשינוי וה־closure השמרני על המהדורה הקיימת. אחריה נוצר actual diff, ורק הוא יכול לבסס reuse ולהסיר חסימה. אישור ההיקף מראש אינו ראיה לכך שהתוצאה אכן נשארה בתוכו.

1. משווים payloads/refs מאושרים ל־candidate, לפי IDs ושדות ממוספרים. מקור התיקון והטקסט המקורי נשמרים; diff טכני אינו מסיק משמעות פדגוגית לבד.
2. מגלים direct consumers של nodes שהשתנו, וממשיכים ב־closure לפי סמנטיקת התלות. continuity/shared asset עשויים להרחיב לסצנות נוספות.
3. מסווגים כל node כ־`revise`, ‏`review_required`, ‏`unchanged` או `unknown`, עם סיבה. שינוי Intent תמיד מחייב Design impact review; רק אחרי בדיקתו אפשר לשמר תוכן שלא השתנה.
4. מראים למשתמש plan עם השפעה והיקף עבודה. לא ניתן להסיר consumer מה־closure רק כדי לצמצם עלות; החרגה מחייבת ראיה/attestation תואמת תלות. unknown נשאר review-required עד בירור או שינוי scope מפורש.
5. אחרי יצירת candidate חוזרים על החישוב לפי השינוי בפועל. השפעה רחבה יותר מהתוכנית מחזירה ל־IMPACT_REVIEW לפני dispatch נוסף או apply. גם החלטה `no_change` נשמרת עם ראיה.

עבודה שלא הושפעה שומרת על אישוריה, task/thread והמדיה שלה. כאשר ה־assembly השתנה אך התוכן שנצרך נשאר זהה, הבקר יכול להפיק `ReuseAttestation` הקושר את ה־ref הישן ל־edition החדשה ול־hashes/selector checks. אין שינוי של dependency refs בתוך artifact ישן או הכרה שקטה ב־dependency לא מאושר. checks חדשים או שינוי סמנטי דורשים סקירה; attestation אינו אישור תוכן של מודל.

ה־ContextBuilder יצרף לסוכן רק את החוזים המאושרים, החלק הרלוונטי ב־case/plan, feedback מקומי וראיות הבדיקה הנחוצות. ארכיון מחקר מלא אינו context למודל. גרף dependencies ו־reuse אינם היתר להעביר תמלילים או פלטים מסצנות אחרות; budgets ו־omissions של #36 נשמרים.

שינוי style/asset משותף נוגע לכל הצרכנים המוצהרים; תלות לא ידועה מחייבת סקירת כל ההיקף הסביר. שתי סצנות באותו קובץ או המשתמשות helper משותף אינן נחשבות עצמאיות כברירת מחדל. נציג coupled group ונבדוק source scope/checksums לפני apply. פיילוט העצמאות ישתמש תחילה בסצנות בקבצים נפרדים; בדיקות ייעודיות יכסו shared file/asset/continuity.

## הרצה, אישור, מהדורות ו־rollback

נריץ serially על #35, ללא הוספת סוכנים מקוננים. local Production revision יכול להמשיך thread רק אם task identity, dependencies, skill binding והיקף הקוד לא השתנו. שינוי תלות או route יוצר task epoch ו־thread חדשים. retry תשתיתי נשמר כ־attempt נוסף; לא ממזגים אותו עם שינוי תוכן. כל invocation מקבלת case ID, plan revision, packet/dependency fingerprints ו־baseline ref.

אין dispatch להיקף שבו יש run פעיל או effect לא פתור שסותר את התוכנית. מותר לשמור משוב בזמן run; ההחלטה כיצד להמשיך ממתינה ל־terminal/cancel/reconcile מפורשים. late result נשמר כראיה אך אינו מקודם אם ה־plan/edition הוחלפו. cases לא חופפים יכולים להמתין בתור; השקה נשארת serial, ותוכנית נבדקת מחדש אחרי כל שינוי current edition. cases חופפים מסומנים conflict ומצריכים merge/supersede/replan גלוי.

approval מתייחס ל־candidate refs, plan revision, dependencies ו־preview hash מדויקים. לפני apply בודקים מחדש source base, נכסים ומדיה. אירועי `approval.recorded` ו־`apply.succeeded/failed/uncertain` נפרדים; מהדורה לא מסומנת כמיושמת לפני שה־effect התיישב. apply של מספר קבצים אינו transaction של filesystem: מכינים effects לכל target, שומרים progress, וחוסמים current edition למסירה עד שכולם הושלמו. כשל משאיר מצב recoverable ומפורש, בלי rollback אוטומטי שמוחק שינויים.

`RollbackPlan` בוחר edition קודמת ואת ה־closure הדרוש לשילוב עקבי. rollback של Intent/Design בלבד הוא שינוי בחירה ותלויות, לא הבטחה שקוד הפרויקט כבר הוחזר. אם קוד/נכסים השתנו, משתמשים בתוכן המאורכב/התפעולי הזמין כדי ליצור staged restore מול ה־base הנוכחי, להציג diff/preview ולאשר החלה. שינוי חיצוני או תוכן חסר חוסמים restore עד פתרון. אין `git reset`, מחיקת היסטוריה או ייחוס אישור ישן ל־preview חדש.

rollback יוצר edition חדשה עם `restores_edition_id`, ולא מזיז זמן לאחור. אם מבקשים לשחזר רק scene אחת, נבדקות תאימותה ל־shared contracts ול־continuity הנוכחיים; אחרת מוצע להרחיב את ה־closure. מחזורי התיקון והמשאבים שכבר נצרכו נשארים במחקר. מדיה ישנה ניתנת לשימוש חוזר רק עם checksum זהה של הקוד, הנכסים, פרופיל/סביבת הרינדור ובדיקות קבלה תקפות; אחרת נדרש render חדש.

יכולת rollback אינה תלויה במחקר: לכל edition נשמר במאגר התפעולי manifest ועותק immutable של המקורות/נכסים שבניהול המערכת ונדרשים לשחזור, בכפוף להיקף הפרויקט. baseline נקלט לפני apply ראשון; imported/external content שאינו זמין מסומן מראש `restore_unavailable`. מאגר זה מאפשר חזרה תפעולית, אך אינו תחליף לארכיון שיחות וניסוי עצמאי. המחקר, אם נבחר, משמר עותק תוכן משלו עם provenance משותף.

## שתי חבילות נפרדות באותו תהליך

**Delivery** כולל רק תוכן מהמהדורה שנבחרה ועבר gates. `workflow finish` ו־workflow-aware final render/build/export מאמתים שאין stale/unknown/unresolved blocking cases, שהקוד מתאים למהדורה וש־required effects התיישבו. בעת export נוצר `DeliveryManifest` נעול עם scene order, refs, source/asset/media hashes ו־approval receipts. שינוי במקורות בזמן הייצוא גורם לכשל במקום ערבוב מהדורות.

נוסיף לשירותי render/build/export בדיקת ownership של targets שמנוהלים ב־workflow v2: מסלול legacy ללא context לא יעקוף gate בשקט עבור יעד מנוהל; יידרש context תקף או release מפורש של ניהול היעד, המתועד כהמשך מחוץ ל־workflow. יעדים שאינם מנוהלים ומסלול authoring הקיים שומרים על התנהגותם. לא נשנה קבצים שכבר נמסרו או נכריז ש־delivery ישן הפך חדש.

**Research export** יכול לכלול היסטוריה מלאה, טיוטות, stale/rejected artifacts, כשלים וחוסרים, גם כשהעבודה עדיין לא מוכנה למסירה. כל פריט מסומן במעמדו; archive אינו אישור לתוכן. export מחקר חלקי נשאר מותר עם coverage גלוי. סיום workflow, סיום מחקר, delivery export ו־research export נשארים פעולות מפורשות עם אישורי המשתמש הנדרשים; אף אחד מהם אינו מפעיל את האחרים אוטומטית.

## מחקר ושמירת התוכן כחלק ממחזור התיקון

הסכמה למחקר נפרדת מבחירת mode ומביצוע תיקונים. binding מציין session, workflow/store, שיחת מפעיל והיקף תוכן, וכן threads עתידיים של אותו workflow. לאחר שהיקף זה אושר אין אישור חוזר לכל thread. לא נצרף שיחה אחרת לפי ניחוש או סריקת auth home. שיחות ותוכן שכבר נאספו ממשיכים להיות כפופים למדיניות הקיימת ולגבולות pause.

נרחיב את research schema מ־7 ל־8 עם גיבוי וטרנזקציה: נסיר את UNIQUE על `research_sources.session_id` ואת guard המקור היחיד, ונשמור UNIQUE על thread ID. נוסיף bindings/source mappings, event indexes, content inventory, usage observations ו־quality reports. events נשאר append-only וה־projections ניתנים לבנייה מחדש. migration של workflow state תהיה ממוספרת עם ברירות מחדל מחקר כבויות; אין אימוץ אוטומטי של workflows ישנים לאיסוף.

מקור מפעיל משתמש ב־hooks הקיימים; מקור runner נרשם מראש לפי request ומקבל run/thread/turn מה־observer בצד Python. `agent.input` אינו prompt אנושי גם אם dialect הספק קורא לו user message. status בודק ראיות לכל source ו־epoch, ובפרט ל־thread המפעיל המבוקש; ספירות היסטוריות של session אינן אימות מקור חדש. fallback/dedup בקוד capture יכללו thread/source/epoch כדי לא לבלוע הודעות זהות משיחות שונות.

### תוכן ששומרים בזמן העבודה

| נקודת מחזור | מה נשמר בפועל בהיקף ההסכמה |
| --- | --- |
| התחלת ניסוי/dispatch | experiment question/condition, fixture, baseline ממוקד של קוד/catalog/config, packet המדויק, skill/reference text, schema ופרמטרים; commit+dirty אינם תחליף ל־bytes |
| תגובת משתמש/סוכן | הודעות משתמש ותשובות גלויות, שאלות ותשובות context, stream events זמינים ופלט מקורי גם אם invalid/failed/cancelled. אין טענה לשימור מידע פנימי שהספק אינו חושף |
| משוב ותוכנית | טקסט feedback, target והמדיה שנבדקה, הצעת route והאישור, impact plans/diffs, ראיות reuse/unknown והסלמות |
| פרסום גרסה/החלה | כל drafts והגרסאות המאושרות/הדחויות, handoffs/dependencies, קוד לפני/אחרי, staged patch/source ו־apply outcome |
| נכסים ורינדור | קובצי קלט/נכסים שנצרכו, diagnostics/logs בהיקף, command/profile/settings, כל ניסיון, preview שהוצג ו־final media אם נוצרו |
| סיום תיקון/מסירה | edition/outcome, rollback links, DeliveryManifest ותוצר המסירה אם הופק, דיווחי איכות וזמן שהמשתמש מסר |

נשתמש ב־`ResearchArtifacts` וב־content-addressed archive הקיימים. לכל פריט inventory עם kind, scope/case/run/ref, source evidence, archive hash/size, policy revision, epoch ומצב `pending/retained/missing/omitted/purged`. `retained` מחייב bytes שנכתבו ואומתו; קובץ ב־runner store או ref בלבד אינם עותק מחקרי.

נוסיף bridge לקבצים ול־streams מזוהים של run מורשה, שכן runner store עשוי להיות מחוץ ל־project root. אין פתיחת הרשאות נתיב גורפת. מדיניות `ResearchArtifacts` הנוכחית עם `paths: []` ומגבלות file/log/video/session אינה מבטיחה שימור; preflight חייב לכלול את פריטי החובה בפועל ואת מגבלות הגודל, כולל JSONL ומדיה. נכס שאסור או אי אפשר לשמור מסומן omitted עם סיבה; URL בלבד אינו עותק תוכן.

checkpoint נכתב לפני dispatch, במהלך stream במקטעים ממוספרים, בפרסום גרסה, בהצגת preview ובהשלמת effect. cleanup של המערכת לא ימחק מקור נדרש לפני שהעותק הפך retained או שנרשם ויתור מפורש. תוכן של revision ישן אינו מפונה אוטומטית בגלל חדש. purge מפורש מכבד pins ומעדכן completeness; אין להסתמך על export מאוחר להצלת קובץ שנדרס.

### עמידות, גבולות איסוף והתנהגות בכשל

נשמור יומן אירועים תפעולי מצומצם יחד עם state/receipts באותו commit מקומי אטומי. בגישה ללא מחקר אין ארכיון מחקר או outbox של תוכן. כאשר יש binding פעיל, מחקר מקבל outbox עם event ID דטרמיניסטי, binding/epoch והרשאת איסוף scoped לאירוע; התוכן המותר מקובע ל־spool/ארכיון עם hash. SQL commit ו־ack נפרדים, עם UNIQUE/receipt: retry של delivery אינו מכפיל אירוע ואינו מפעיל את העבודה שוב.

מפתח transition הוא workflow/store identity + generation/local sequence; usage observation נושא run ID ו־source sequence/hash. אותו ID עם payload שונה הוא conflict. אין transaction משותף ל־SQLite ול־workflow files: bind משתמש ב־prepared → CAS של הצד התפעולי → activation אם session revision/epoch עדיין תקפים. עד activation אין איסוף. reconcile מטפל בצד חסר ללא dispatch; unbind סוגר הרשאות לפני עדכון הצד התפעולי. נעילות קצרות ללא החזקת workflow lock ו־SQLite write lock יחד.

pause/finish/disable מחקר עוצרים הרשאות חדשות לכל המקורות; workflow יכול להמשיך. permit של התחלת run אינו היתר לתשובה עתידית. אירוע שתוכנו כבר הותר וקובע לפני הגבול יכול להימסר מאוחר באותו epoch, בלי הרחבת payload. ריצה שחוצה גבול מסומנת partial: לא מעתיקים פלט מאוחר או cumulative usage הכולל את תקופת ההפסקה. resume יוצר גבולות חדשים; אין backfill אוטומטי. לוגים תפעוליים מהפסקה אינם מועתקים למחקר. finish מאפשר drain של תוכן שכבר הותר ואינו מוחק spool תלוי.

פעולת מחקר כושלת אינה משנה approval ואינה מריצה מודל מחדש. כדי להתחיל פיילוט שמוצהר כמתועד נדרשים source/content readiness, מדיניות שימור וקיבולת ו־checkpoint מאומת. בפיילוט זה, כשל בשימור קלט חוסם dispatch; כשל בארכוב תוצר חוסם התקדמות תלויה/cleanup עד sync או בחירה מפורשת להמשיך עם gap. עבודה שכבר רצה יכולה להסתיים ל־spool בתחום ההסכמה; כשל כתיבה מדווח מיד. authoring ללא דרישת איסוף ממשיך לעבוד כרגיל.

status מציג בנפרד operational state, research source readiness, pending/failed archive jobs, last durable sequence, completeness ו־missing reasons. אין הבטחת אפס אובדן בדיסק תקול או מקור שלא נחשף. export חלקי מותר; חיווי “ניסוי נשמר במלואו” מחייב inventory/coverage ובדיקת תוכן, לא רק תקינות ZIP.

## משאבים, זמן ואיכות מתוך אותו case

יחידת החשבונאות היא invocation של runner, לא thread או artifact. כל run מקושר ל־case/plan/task/scene ו־packet שנשלח. resumed turn הוא invocation נוספת; failed/cancelled/superseded attempts עדיין צורכים משאבים. run שמשרת מספר feedback items נספר פעם אחת; במבט case משותף אין לשכפל עלות. עלות Intent/Design/style משותפת מוצגת כ־shared, ואינה מחולקת שרירותית בין סצנות.

נרחיב את `account_usage` וראיות `audit.py`: נשמור תצפיות מקור, hashes/offsets ו־scope evidence. `usage.json`, ‏`turn.completed` ו־rollout הם מקורות לאותה צריכה. hook/MCP המתאר פעולה זו הוא alias; אינו תוספת tokens או render נוסף. מקורות בלי מפתח זהות משותף נשמרים unresolved ולא מתאחדים לפי זמן/טקסט. observations חוזרות זהות הן duplicate, עדכון בסדרה מזוהה הוא superseded, וסתירה לא מוכרעת היא conflict עם null בתחום שבמחלוקת.

| שדה/מצב | כלל חשבונאי |
| --- | --- |
| input/cached/uncached | input ו־cached כפי שנצפו; uncached = input−cached רק עם סמנטיקת subset מאומתת ומונים עקביים |
| cumulative counter ב־resume | delta רק עם baseline וסדר מאומתים באותו thread ובגבול איסוף מותר. reset/baseline חסר/scope לא ידוע נותנים null+reason |
| output/reasoning | בנפרד עם `reasoning_is_output_subset` ממקור מאומת או null; reasoning אינו מתווסף ל־output שכבר כולל אותו |
| quota | תצפית מצב עם חלון/timestamp/provenance אם נחשפה; לא סכום ולא שיוך שינוי יתרה לריצה. כרגע #35 מחזיר null |
| nested/inclusive | #35 מכבה nested agents. הופעתם נותנת finding; אין סכימת הורה כולל וילד. הרחבה עתידית דורשת parent/scope מאומתים |
| aggregation | לכל שדה known_sum/known_count/expected_count/missing_count/conflicts; total מלא רק כשכל התרומות פתורות. null אינו אפס |

בדיקת חשבונאות קבועה: run ראשון cumulative input/cached/output=100/20/30; resume=160/35/50 עם baseline מאומת. התרומה השנייה 60/15/20, הסכום 160/35/50 ו־uncached=125. duplicate hook/MCP אינו משנה סכום. reasoning subset של 5 אינו מוסיף 5 ל־output. baseline חסר משאיר תרומה לא ידועה ולא 160/0.

נמדוד runner/render elapsed, queue wait אם נצפה ו־stage/case wall span בנפרד. חפיפה אינה מסוכמת כזמן שעבר; restart בלי continuity מונוטוני מקבל uncertainty. active human time מגיע מ־`research_time` הקיים או דיווח מפורש, עם scope/revision ותיקוני חפיפות קיימים. פער בין הודעות אינו מאמץ אנושי. waiting, authoring ו־classification נפרדים; זמן לא משויך נשאר unallocated.

סוג rework מגיע מ־RouteDecision המאושר לצד failure codes ו־`retry_of_attempt_id`; כשל טכני אינו מוכיח סיבה פדגוגית. מדווחים feedback cycles, revisions, model attempts ו־render attempts כמדדים שונים. איכות היא user report עם rubric/scale version ו־edition/ref שנבדקו; אין ציון אוטומטי מהצלחה טכנית. הגדרת ניסוי כוללת question/condition/fixture, mode/model/effort, code/runtime/skill/schema versions. ניתן לתעד גם בלי השוואה; לא טוענים לחיסכון או לסיבתיות ללא תנאים וכיסוי מתאימים.

## חבילת מחקר וסקירה עצמאית

נרחיב snapshot/jobs/pinning/integrity הקיימים. snapshot מקבע ledger sequence, workflow event/generation watermark, editions, cases ו־inventory. pending delivery מופיע כפער; אירוע מאוחר לא מתווסף לחבילה שכבר נוצרה. כל member מקבל checksum. full export כולל תוכן מותר וראיות מקור מצומצמות לריצה/turn, ללא auth home או transcript מחוץ להיקף.

| קובץ/תחום | תפקיד |
| --- | --- |
| `workflow/manifest.json` | experiment/conditions, IDs, versions, consent boundaries ו־watermarks |
| `workflow/cases.jsonl`, `workflow/editions.jsonl` | feedback/route/impact/revision/approval/apply/rollback lineage וקישורי ראיות |
| `workflow/events.jsonl`, `workflow/runs.jsonl` | רצף האירועים, run/thread/turn/build IDs ו־usage reconciliation עם source evidence |
| `workflow/content-inventory.json`, `workflow/coverage.json` | bytes שנשמרו, omitted/purged/missing, source coverage ו־pending tails |
| `workflow/review.md` | אינדקס קריא לפי שלב/case/edition, עם לפני/אחרי וקישורים יחסיים לתוכן ולמדיה. אין צורך ב־UI חדש כדי לבדוק ניסוי |
| `summaries/workflow.json`, `summaries/workflow.csv` | השוואה לפי שלב/סצנה/shared/case: גרסאות, תיקונים, שימוש, renders, זמנים ואיכות עם כיסוי ומכנים |

חבילה עם workflow תהיה `export_version=2`, ‏`workflow_schema_version=1`, ‏`aggregation_version=2`. verifier/restore החדשים תומכים v1/v2; legacy ללא נתוני workflow נשאר v1. קורא v1 ישן דוחה v2. metadata export משתמש ב־allowlist ייעודי ללא שיחות/feedback/code/נתיבים אישיים; CSV ללא טקסט משתמש חופשי. metadata אינו מוצג כארכיון תוכן מלא.

שחזור ראיות הוא פתיחת full export בסביבה נקייה ללא project/runner stores/rollout: אפשר לקרוא input/output, לראות revisions/decisions ולפתוח preview/final שנכללו. אין הרצה אוטומטית של קוד מיובא ואין הבטחת rerender זהה מתלות חיצונית שלא נשמרה. מקור חסר/משתנה ופגיעה ב־hash מדווחים באופן שונה מ־omission מורשה.

## ממשקי הפעלה וחלוקת קבצים

הפקודות להלן מוצעות למימוש ואינן קיימות כיום. נרחיב `studio workflow` בקבוצות `feedback`, ‏`revision` ו־`research`: submit/show, propose-route/confirm-route, plan/approve-plan, status/resolve, rollback-plan/apply, bind/status/sync/unbind. נשתמש ב־advance/preview/approve הקיימים עם case/plan scope במקום ליצור מנוע הרצה נוסף. mutations נשארות עם command ID ו־expected generation; תוכן קבצי JSON מאפשר review מדויק. אפשר ליצור route+plan ולאשר יחד כששניהם מפורשים; אין עוקפים gates.

research lifecycle/time/export נשארים בשירותי המחקר הקיימים עם source-specific status. workflow-aware render/build/export מקבלים edition/context מפורשים. summary מחזיר case queue, plan diffs, affected/unaffected refs, blockers, archive completeness ו־next action. בחירת mode קיימת נשמרת; שינוי mode דורש את הפקודה המפורשת הקיימת.

| שלב מימוש משותף | תוצר שניתן לבדוק |
| --- | --- |
| 1. חוזים ועמידות | `workflow_v2/revisions.py` ו־schemas, operational events, editions ו־state migration; fixtures למשוב מאושר/היסטורי ול־CAS/restart |
| 2. תלויות וניתוב | `workflow_v2/dependencies.py`, התאמת artifact/context/role adapters ל־DesignAssembly, route/impact diff ו־reuse attestations; deterministic affected sets |
| 3. controller/effects | scope tasks/epochs, case queue/conflicts, אישורים, apply recovery, rollback ו־delivery gates בשירותי render/build/export |
| 4. איסוף תוכן באותן נקודות | `workflow_v2/telemetry.py`, research schema/sessions/capture/artifacts ו־runner observer: bindings, outbox, content bridge/checkpoints ו־inventory |
| 5. ניתוח וחבילה | `research_workflow.py`, usage/audit, timers/quality, integrity/jobs/export v2, review index ו־summaries עם תאימות v1 |
| 6. קבלה משותפת | CLI/RPC/docs, tests, פיילוט הוראה אמיתי עם תיקונים ו־rollback, delivery export ו־research export מאומתים ומשוב משתמש |

שלב 4 יפותח מול אירועי שלבים 1–3, והבדיקות לכל שלב יכללו את הקשרים שישמשו באיסוף; לא נכריז על שלב ניסוי לפני שימור התוכן. אין צורך לשנות את agent execution policy או להוסיף daemon. ההיסטוריה הנוכחית לא מכילה כל אירוע: migration שומרת refs ויוצרת `baseline_at_migration`, עם legacy/unknown לתלויות שאין להן ראיה. אין אישור אוטומטי של reuse או המצאת משוב עבר.

## בדיקות וקריטריוני קבלה משותפים

| תרחיש | הוכחה נדרשת |
| --- | --- |
| משוב טכני על scene A | תיקון רק ב־task/thread המתאים; B ו־Intent/Design נשארים מאושרים, ללא invocation/rerender נוספים; refs וקוד B זהים |
| שינוי Design מקומי | semantic diff ו־closure מסבירים מי הושפע; reuse מאומת למי שלא הושפע; source/shared deps לא ידועים חוסמים reuse שקט |
| שינוי Intent | Design impact review לפני Production; אין approval/export מתוך תלות stale, גם דרך שירות delivery על יעד מנוהל |
| עמימות/הסלמה/היסטוריה | אין mutation לפני בירור נדרש; route/plan ניתנים לסקירה; feedback נשאר על ה־ref המקורי; replan בעקבות שינוי בפועל |
| shared asset/file/continuity | closure שמרני מוסבר, coupled scopes ובדיקות stale source; אין חיסכון נטען על סמך edge חסר |
| restart/concurrency | command replay, plan ישן, שני cases חופפים, lost handle, late result, crash ב־apply רב־קבצי; אין turns/effects כפולים או אישור שגוי |
| rollback | מהדורה עקבית חדשה, restore מפורש מול current base, אישורים/preview מתאימים; external edit ותוכן חסר חוסמים; ההיסטוריה אינה נמחקת |
| מחקר רב־מקורות | מפעיל וכל roles, resume/retry, source identity/epoch, hook/MCP aliases ומפת run IDs מול ראיות המקור |
| שימור תוכן | שיחות, packets/skills/schemas, feedback/plans וכל candidates כולל invalid/failed, קוד/נכסים/מדיה נשמרים; מגבלות/קריסת stream גלויות; bytes זמינים מתוך archive |
| גבולות מחקר | כבוי/ללא consent, bind באמצע, pause במהלך run/render, resume/finish ו־late events; אין backfill, מקור זר או חיווי מלא מטעה |
| חשבונאות וזמן | דוגמת cumulative counters, duplicates/nested/conflicts, missing cache/reasoning/quota, failed work, human timer corrections; null ו־denominators נשמרים |
| תאימות וייצוא | migrations עם גיבוי, v1 verify/restore, v2 standalone, corruption/omissions/redaction, review מתוך full export נקי; legacy authoring ויעדים לא מנוהלים ממשיכים לעבוד |

נריץ suites רלוונטיים של workflow/runner/staged edits/render/export/research lifecycle/capture/artifacts/time/integrity, בדיקות CLI/RPC ובניית docs. בדיקות doubles יזריקו כשלים וימדדו invocations/effects בפועל; אינן מחליפות הוכחת שימוש בתפקידים וב־render אמיתיים. אין לכתוב הצלחה על suite עם כשל בלתי מוסבר.

מיפוי לסגירה: #41 דורש הוכחת ניתוב מקומי, Design impact, Intent review, עמימות/shared/restart/rollback ופיילוט עם משוב משתמש; #43 דורש באותו פיילוט reconciliation רב־threads, usage/coverage, consent ותאימות, שרשרת revisions/final renders ו־export עצמאי. דוח הקבלה יציג כל סעיף בשני ה־issues כ־passed/blocked עם נתיב לראיה, כך שהתקדמות של אחד אינה מסתירה חסר בשני.

הפיילוט המשותף יוצר שיעור קטן רב־סצנות בקבצים נפרדים, עם תכנון, קשר continuity או asset משותף מוגדר וסצנה שאינה תלויה בשינוי המקומי. לפני יצירת תוכן נדרשים mode מפורש לפי Creator, הסכמה נפרדת למחקר, source/content readiness ותקציב invocations/זמן. זו אינה הפעלת מחקר או בחירת mode דרך מסמך הדיזיין.

נריץ את שלוש הלולאות, נסקור Intent/Design, נאשר previews, נבצע תיקון טכני מקומי, שינוי Design בעל השפעה מוגדרת ושינוי Intent עם impact review. נדגים עמימות אחת, restart ו־rollback מפורש, בלי לייצר צריכת מודל מיותרת לצורך הזרקת כשלים שכבר מכוסים בבדיקות. נאמת שבמקרה המקומי הסצנה הלא מושפעת לא הורצה מחדש. המשתמש ייתן משוב על שימושיות התהליך ואיכות התוצאה.

אחרי האישורים המתאימים נפיק delivery ממהדורה תקפה ו־full research export. דוח הפיילוט יכלול case/edition/run/thread/build IDs, לפני/אחרי, impact/reuse/rollback evidence, רינדור עברית RTL ומתמטיקה שנבדקו בפועל, usage מול מקור, חוסרים, איכות/זמן שדווחו ואימות standalone של התוכן. פיילוט יחיד מוכיח שימושיות ועקיבות, לא יתרון סטטיסטי או חיסכון.

**סגירה משותפת של #41 ו־#43:** המשוב מגיע ללולאה הנכונה, העבודה הלא מושפעת נשמרת, אין מסירה stale, rollback ושחזור מכשלים עובדים, ותוכן הניסוי יחד עם שרשרת ההחלטות והמשאבים ניתן לסקירה מחבילה עצמאית. כל אלה נדרשים באותו checkpoint; telemetry לבדה או ניתוב ללא ארכיון תוכן אינם מספיקים. פער מקור/תוכן חוסם טענת שימור מלא, ופער סמנטיקת usage נשאר גלוי גם כשהתוכן נשמר.
