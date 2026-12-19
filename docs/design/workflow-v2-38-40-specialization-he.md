# דיזיין משותף #38–#40 — התמחות תפקידים ב־Workflow V2

סטטוס: הדיזיין אושר בשיחה, והמשתמש אישר ביצוע שלב 2 ועדכון לפני שלב 3. [דוח שלב 2](../workflows/workflow-v2-specialization-stage2-he.md) מתעד את התשתית שמומשה ואת גבולות הפעלתה. המשתמש אישר להשתמש ב־Director v0.1 שנמצא במקום v0.2 שלא אותר; בחירה זו מתייחסת ל־skill בלבד ולא מחליפה את Workflow V2. בסיס: `2d1d8d0ed81094aa4e6a3dd3b9e45de67d465d1a`, בענף `codex/workflow-v2-contracts-controller`.

בסיס הבדיקות לסקירה: 119 passed בחבילת workflow/runner/research; 69 passed / 1 failed בחבילת כניסות ותאימות — הכשל הוא השוואת CRLF/LF במקור Creator. פירוט והרצות הסביבה ב־[דוח שלב 0](workflow-v2-38-40-stage0-he.md). אלה בדיקות דטרמיניסטיות של המימוש הקיים, לא אימות של הדיזיין שטרם מומש ולא ראיית פיילוט.

עדכון מימוש: לאחר אישור נוסף, שלב 3 חיבר את Director לבקר. [דוח שלב 3](../workflows/workflow-v2-director-stage3-he.md) מפרט את ההפעלה המפורשת ואת ה־handoff שחסום להרצה עד שלב 4. תוצאות שלב 0 לעיל נשמרות כבסיס ההיסטורי ולא מתארות בדיקות חדשות.

עדכון שלב 4: [Designer חובר](../workflows/workflow-v2-designer-stage4-he.md) עם phases דידקטי וחזותי, קבלת איכות נפרדת מאישור אנושי, walkthrough וסצנות לוגיות. החסימה הנוכחית היא רישום והפקה בשלב 5, ולא כניסה ל־Designer.

עדכון שלב 5: [רישום סצנות חובר](../workflows/workflow-v2-registration-stage5-he.md) כ־effect מאושר עם plan, ownership, source checksums ושחזור. resolved scene specs נוצרים ללא הפעלת Creator; הגבול הנוכחי הוא שלב 6.

עדכון שלב 6: [Creator חובר](../workflows/workflow-v2-creator-stage6-he.md) בהפעלה מפורשת, עם הקשרים לפי משימה, טיפול בקובץ מצומד ולולאת diagnostics/משוב. ברירות המחדל לא שונו; מגבלות התאימות והפיילוט מפורטות בדוח.

מסמכים משלימים: [תוכנית השלבים](workflow-v2-38-40-specialization-plan-he.md), [סקירת שלב 0](workflow-v2-38-40-stage0-he.md), [מצאי מקורות ו־hashes](workflow-v2-38-40-source-inventory.json). הדרישות: [#38 Director](https://github.com/alonshoa/Manim-Studio/issues/38), [#39 Designer](https://github.com/alonshoa/Manim-Studio/issues/39), [#40 Creator](https://github.com/alonshoa/Manim-Studio/issues/40), על בסיס #35–#37 ו־#41/#43. שינוי ברירת המחדל הוא דרישה נוספת במסמך המשתמש.

## החלטה ארכיטקטונית

מרחיבים את `WorkflowController`, `ArtifactRepository`, `ContextBuilder`, `RevisionController` ו־`ProductionAdapter` הקיימים. ה־runner נשאר עם `RunRequest`, `start`, `resume`, `status`, `lookup` ו־`cancel`; אין תזמור חלופי, DSL לאנימציה, סוכן Reviewer או הרשאות כלים חדשות למודל.

שלושת השלבים נשארים Intent → Design → Production. בתוך Design נוסיף שתי משימות עוקבות של אותו תפקיד: didactic כאשר חל, ואז visual. בין Design מאושר ל־Production יופעל effect לרישום סצנות. תחילת Production מותנית בהשלמת effect וברישום מאומת, בנוסף לאישור העיצוב.

```text
בקשה + מצב מפורש
  → Director: intent proposal ↔ context/feedback → אישור Intent
  → Designer/didactic: brief ↔ repair → READY
  → Designer/visual: storyboard + logical scenes → walkthrough ואישור Design
  → Python: registration plan → materialize/reconcile → scene tasks
  → Creator A: candidate → Python draft → inspection → אישור/apply
  → Creator B: candidate → Python draft → inspection → אישור/apply
  → בקשת משתמש לסיום ולייצוא דרך ה־guards הקיימים
```

READY הוא הערכת איכות מוגבלת, לא החלטת משתמש. הצעה שלא נבדקה חזותית לא תהפוך לבדיקה חזותית שעברה. הזרקת packet מצומצם אינה בידוד filesystem מוכח; נשמרים `input_visibility=partial` ו־`filesystem_isolation=False` כל עוד אין ראיה חדשה.

## המקורות שנבדקו וההתאמות הדרושות

| מקור | ממצא | שימוש מוצע |
| --- | --- | --- |
| Director ב־`C:/repos/Manim-Studio-Research/.agents/skills/manim-studio-director/` | מסומן v0.1; נבדקו SKILL וארבעת הרפרנסים. לא נמצא v0.2 | מקור ההתאמה ל־Director לפי בחירת המשתמש; גרסת המקור תישמר v0.1 |
| Didactics באותו פרויקט | SKILL ושני רפרנסים זהים ל־Downloads/manim-studio-didactics-v0.1.zip | מקור מוצע ל־Designer/didactic, מזוהה ב־hash |
| scene-planner המקומי | SKILL ושלושה רפרנסים זהים ל־snapshot הארוז | התאמה ל־Designer/visual בלבד |
| Creator בפרויקט | זהה ל־snapshot הארוז, כולל שני מצבי העבודה | לפצל אחריות מימוש מהנחיות הפעלת כלים ולשמר מקור/גרסת התאמה |

Director v0.1 כולל במפורש איסור על mandatory JSON ועל schema validator ב־directorial-brief.md, handoff ל־Creator והפעלה opt-in בלבד. אלה הנחות של המסלול הניסיוני הקודם, הסותרות בחלקן את V2. **אין להזריק את המסמך ללא התאמה או להסתיר סתירה באמצעות משפט override בסוף packet.** בהתאם לבחירת המשתמש, ייווצר עותק מותאם ל־V2: מקור v0.1 יישמר מזוהה ב־hash, וגרסת ההתאמה תזוהה בנפרד. לא ייקרא לעותק v0.2 כאילו אותה גרסה אותרה.

Didactics דורש causal chain, מסלול בשפת התלמיד, transfer ושער בן חמישה תנאים. הרפרנס pilot-cases כולל במפורש Binary Search, deck מלוטש אך לא קוהרנטי, convolution והדגמה של 30 שניות. יש להשתמש בהם לבדיקות התנהגות, לא כתסריט חובה לכל שיעור.

## חוזים וגרסאות

נוסיף schema registry ממוספר בתוך `contracts.py`, במקום להחליף את משמעות `payload_version=1` הנוכחית. `payload_schema`, `envelope_schema`, `semantic` ו־`ArtifactRepository.get` יקבלו גרסה נבחרת מתוך artifact, לא רק kind. ה־envelope וזהות `ArtifactRef` נשארים ללא שינוי אם אין צורך לשנותם בפועל.

חבילת ההתמחות החדשה תזוהה ב־`contract_set=specialization-v1`, בנפרד מגרסת workflow V1/V2 ומגרסת snapshot. גרסת snapshot מוצעת: 3, מפני שנוספים phase/skill profile/registration metadata. עלייה זו מותנית בהיקף השדות במימוש; גרסאות קיימות לא ישוכתבו.

| kind / גרסה מוצעת | תוכן |
| --- | --- |
| project/2 | בקשה מקורית או ref מזוהה, שפה, פורמט, mode שנבחר, אילוצים, `project_kind`, `didactic_scope`, existing targets אופציונליים ומדיניות רישום |
| intent/2 | החוזה הקצר המפורט להלן; ללא `brief` ובלי beats |
| didactic_plan/1 | starting point, purpose, student route, causal stages, transfer, medium/sources, gate |
| design/2 | narrative, style, logical scenes, walkthrough, objectives coverage, didactic ref או פטור מתועד |
| scene_task/2 | מפרט חזותי מאושר + registration resolved + מקור baseline מאומת + continuity ממוקד |
| production_candidate/1 | לשמר שדות קיימים ככל שניתן: scene/target/path, base checksum, source text, summary, checks ושאלות |

כל schema סגור עם שדות חובה מפורשים, מזהים ייחודיים ו־`additionalProperties:false` לפי המוסכמות הקיימות. null מותר רק לשדה שהיעדרו מוגדר; לא כתחליף למידע מחייב. Python מייצר IDs תפעוליים, refs, schema hashes, provenance ואישורים; המודל אינו מקצה לעצמו אישור.

פלט role נשאר תוצאה יחידה. נשמר המבנה strict-compatible הקיים `outcome`, `proposal`, `context_requests`: הצעה מכילה payload ולא requests; `needs_context` ו־`needs_revision` מכילים requests ו־proposal=null. ה־schema נבחר לפי role **וגם phase**. לא מקבלים הצעה דידקטית ו־storyboard באותה תגובה. בקשת context אחת יכולה לכלול המלצה או חלופות בתוך reason, בלי לחייב סבב שאלות כאשר הקלט מספק.

## Director — אחריות וחוזה Intent / #38

ה־Director אחראי להבנת הבעיה והקהל, מוטיבציה, יעדים מדידים, היקף ומסע קהל ברמה גבוהה. הוא רשאי לאתגר הנחה עם נימוק ולבחון חלופה מהותית; אינו חייב לייצר חלופות מלאכותיות או שאלון. אינו אחראי ל־layout, צבעים מדויקים, beats מלאים, timing, קוד או catalog.

**מקור skill חובה שנבחר:** Director v0.1 מותאם ל־V2. נשמרים intent ledger, פעולות clarify/reflect/challenge/propose/compare/defer/consolidate, הבחנה בין creative uncertainty לאי־ודאות בכוונת המשתמש, עצירה כשיש יישור מספק ואיסור על קידום הנחה לאישור. תקציב 1–4 חילופים נשאר guidance רך מהמקור, לא שאלון מחייב או cutoff. רשאי להציע מושג חזותי ברמה גבוהה כשהוא משנה את הכיוון, ללא storyboard מפורט.

התאמות מכוונות: directorial-brief הופך לחוזה Intent JSON עם תצוגת Markdown למשתמש; handoff פונה ל־Designer דרך הבקר; שאלות, שמירה, מצב ומחקר עוברים למפעיל ולשירותים. opt-in ניסיוני של skill המקור מוחלף בשיוך לתפקיד במסלול V2 שנבחר. רפרנס pilot אינו מוזרק בשגרה, והבקרה על פיילוט עוברת לפרוטוקול האינטגרציה הנוכחי. כך נשמרת האחריות המקצועית של ה־skill בלי דרישות כלים או חוזים סותרים.

מבנה Intent מוצע:

| שדה | תוכן וקריטריון קבלה |
| --- | --- |
| `audience`, `prior_knowledge`, `use_context` | קהל והידע הנדרש, עם הבחנה בין עובדה להנחה |
| `problem`, `motivation`, `message` | מה מנסים לפתור ומה הקהל אמור לקחת |
| `objectives[]` | ID, תיאור observable ו־success evidence ברמה גבוהה |
| `scope` | includes ו־excludes מפורשים |
| `audience_journey[]` | שלבי חוויה כלליים; ללא דרישת מימוש חזותי |
| `decisions[]` | ID, dimension, value, source, status, strength, evidence, supersedes |
| `alternatives[]` | רק חלופות בעלות tradeoff ממשי, בחירה ומצב החלטה |
| `critical_review` | קונפליקטים/הנחות משמעותיות שנבדקו והחלטות שנותרו |
| `constraints`, `acceptance_checks`, `unresolved_questions` | אילוצים, קריטריונים וחסמים |

מקור הבקשה נשמר ב־project; Intent מקשר אליו ומכיל את ההחלטות הנחוצות להעברה, בלי לשכפל transcript. source של החלטה אינו זהה ל־status שלה: הצעת מודל שאושרה נשארת assistant_proposed עם ראיית אישור. סטטוס artifact מאושר נשמר רק בבקר, לא כשדה שהמודל יכול להכריז עליו.

מידע חסר בעל השפעה על כיוון חוזר דרך `needs_context` ו־`supply-context`. הנחה לא חוסמת מותרת רק ככזו ולא כדרישת משתמש. אי־דיוק מהותי או שינוי יעדים אינם נפתרים על ידי בחירה שקטה. תיקון Intent משתמש ב־#41 ומחייב סקירת downstream.

thread אחד למשימת Intent; discovery ותיקון מקומי יכולים לחדש אותו כשמדיניות ותלויות תואמות. שינוי משימה, skill או תלויות upstream מחייב thread חדש. התקציב מודד packet bytes ו־usage נצפה; אין מגבלת טוקנים מומצאת או סבבי exploration אוטומטיים.

**קבלה:** אין brief חזותי חובה; דרישות מפורשות נשמרות; בקשה בשלה לא גוררת בירור מיותר; Designer יכול לפעול על ה־Intent המאושר לבדו.

## Designer — תכנון דידקטי וחזותי / #39

ה־Designer מחליט כיצד להפוך Intent מאושר לחוויה קוהרנטית. הוא אחראי להתקדמות, הערכה, storyboard, סצנות ורציפות. שינוי audience/message/objective או אילוץ מחייב הוא `needs_revision` ל־Intent, לא עריכה חופשית שלו.

### Phase didactic

השלב נדרש ל־`didactic_scope=lesson`. בפרויקט non-educational הוא not_applicable; standalone demo קטן מקבל התייחסות ממוקדת ליעדים בלי תבנית שיעור מלאה. `project_kind` ו־scope הם קלט שנקבע מהבקשה או מבירור; Designer אינו יכול לפטור את עצמו מהשער באמצעות שינוי השדה.

ה־packet כולל project נדרש, Intent מאושר, חומרים שנבחרו ותיאורי מקורות עם provenance, ותיקון מקומי. המפעיל קורא את החומרים ומספק אותם; הסוכן אינו נדרש לסרוק קבצים בעצמו. אם המקור אינו זמין, נרשמת מגבלה, לא ציטוט מומצא.

`didactic_plan` כולל:

- starting point: קהל, זמן, ידע קודם, assumptions, core/extensions;
- purpose: בעיה פותחת, ניסיון ראשון סביר, התנאי שחושף מגבלה ויעד observable;
- student route: מה התלמיד שומע ומנסה להבין, בלי לתת מראש את התשובה;
- stages: לכל שלב ID, incoming question/finding, student move, ראיית הבנה, reveal, misconception, תגובת מורה, exit finding ו־next stage ID;
- transfer: מקרה חדש, prompt מדויק, ראיית הצלחה ו־near miss לכל יעד רלוונטי;
- medium/sources: תפקיד מורה/תלמיד/לוח/אנימציה ומקורות ששינו החלטה;
- gate: READY או NOT_READY, וחמישה checks — purpose, causal_links, student_route, conditions_transfer, classroom_feasibility — עם evidence או broken link.

Validator בודק קישורים, מזהים, מיפוי יעדים וחמשת פריטי השער. הערכה דידקטית דורשת תוכן ונימוק; שדות מלאים אינם הוכחת איכות. READY עם check נכשל נדחה; NOT_READY נשמר כטיוטה אך חוסם visual. תיקון בר־פתרון נשאר באותה משימה; חסר חוסם יוצר בקשת הקשר ממוקדת.

ה־Designer/didactic אינו מפיק תסריט חזותי מלא. בדיקות התנהגות בוחנות גם מקרה NOT_READY שבו רצף שקופיות תקין טכנית אך אין סיבה ללמידה או transfer מתאים.

### Phase visual

לאחר READY מאומת, הבקר מקבע ref של התוכנית ומכין משימת visual. skill binding שלה הוא scene-planner חזותי מותאם עם רפרנס gates תמציתי; אין הזרקה חוזרת של כל חומר ה־Didactics וכל שיחת התכנון.

ה־Design מכיל narrative, shared style, scenes לוגיות ו־walkthrough. לכל scene: scene ID, מטרות ו־didactic stage IDs, beats, אובייקטים ושינויים, טקסט/קריינות, timing, checkpoints, assets/code references, continuity, acceptance ושאלות. typography/RTL/notation מוגדרים ב־style; קריטריוני RTL וקצב מקומיים מצביעים למקומות שבהם נבדקים.

כל walkthrough item מציין scene/beat, מה רואים, מה עושה הקהל, מה המורה מסביר, מה לומדים ומה מצדיק את ההמשך. אין בו קוד. ה־Designer רשאי לאחד beats כאשר נדרש shared visual state; גבולות סצנות נועדו לעצמאות משמעותית, לא להתאמה מלאכותית לשקופיות.

logical scene לא מחייבת source_path/class/target. אפשר לצרף registration hint לסוג scene/renderer ולהתאמה ליעד קיים, אך זה אינו נתיב הרשאה. מפת היעדים הפיזיים היא תוצר השירות.

### thread ואישורים ב־Design

שני phases מנוהלים באותו stage קיים, עם `task.phase`. לכל phase thread נפרד והעברת artifact ממוקדת; תיקון מקומי מחדש את ה־thread של אותו phase. הבחירה מפחיתה ערבוב בין הכרעות דידקטיות ל־visual, אך מוסיפה invocation ו־thread: זו עלות שיש למדוד, לא חיסכון מובטח.

ב־Guided אישור התוכנית הדידקטית ממלא את checkpoint הנרטיב, ואישור Design את checkpoint ה־storyboard. ב־Flexible READY מאפשר מעבר visual מכוח ההתקדמות המורשית, ללא טקס אישור דידקטי חדש; האישור המתועד הוא gate acceptance של שירות, **לא actor=user**. לפני Production עדיין נדרש אישור Design מפורש בהתאם ל־#37. ה־ApprovalView יורחב לבדיקת סוג receipt נדרש לכל תלות, כדי להבחין בין quality acceptance לאישור תוכן אנושי.

ה־Design הסופי מציג גם את ref התוכנית הדידקטית שעליה הסתמך. שינוי שלה פוסל visual תלוי. `Stage.APPROVED` לא יחושב רק מכך שמשימת didactic הסתיימה; רק design bundle סופי עובר לשלב הבא. התיקון נדרש ב־`_approve`, לא רק בפרומפט.

## רישום סצנות לאחר Design / #39, #40

נוסיף לפעולות ה־effects הקיימות `register-scenes`. לאחר אישור Design, השירות מייצר registration plan דטרמיניסטי: logical scene → target/class/source path/base scene/renderer, base catalog checksum ותוצאת bytes צפויה לכל קובץ. הפרטים מוצגים לצד סקירת Design לפני אישור הפעלת הרישום; שינוי חורג מחייב אישור plan חדש.

בפרויקט חדש, naming נגזר ממדיניות פרויקט מאומתת; בפרויקט קיים, existing target נפתר מהקטלוג ונשמר. לכל סצנה עצמאית קובץ נפרד כברירת מחדל. סצנות בקובץ משותף הן group מצומד עם edit scope משותף; אין שתי משימות בלתי תלויות המציעות החלפת קובץ מלאה לאותו source.

כללי effect:

1. לוודא IDs תקינים, יעדים ייחודיים, renderer/base class נתמכים, objective refs קיימים, continuity ללא מעגלים ונתיבים בתוך הפרויקט לאחר resolve/junction checks.
2. לשמור plan ו־expected before/after hashes לפני mutation ולהשתמש בנעילת project קיימת.
3. ליצור baseline skeleton טכני מינימלי ממנגנון התבניות הקיים/מותאם, ללא תוכן לימודי, ולפרסם catalog עקבי. אין להפעיל `project init` על פרויקט קיים.
4. לרשום mapping operational עם `logical_scene_id`, design ref, target/path/class, checksums ו־effect ID. immutable project artifact אינו נכתב מחדש; אין להסתמך על `project.targets` מרוויזיה 1 כמיפוי לכל החיים.
5. ליצור resolved scene_task רק אחרי אימות effect. Creator יקבל מקור baseline מזוהה, כך ש־`ProductionAdapter.prepare` יוכל להמשיך להשתמש ב־staged replacement הקיים.
6. אם הייתה קריסה, קבצים שתואמים לתוצאות הצפויות מאפשרים reconcile; base תואם מאפשר המשך בטוח; ערך אחר מחזיר effect_uncertain. אין למחוק קובץ שאינו מוכח כתוצר ה־effect.

אין transaction אטומי בין כמה קבצים. לפני catalog publication המערכת מתייחסת לרישום כ־pending וחוסמת Production/delivery; אחרי restart היא משלימה או מדווחת אי־ודאות. בדיקות יזריקו קריסה לפני ואחרי כל גבול, כולל בעלות managed targets.

השינוי מגיע גם אל `delivery.register`, שקורא כיום targets מה־project artifact הראשון, אל `_edition`, שמצלם כרגע source לכל scene_task מאושר, ואל `dependencies.graph`, שמניח source_path קיים. גרף logical מתבסס על IDs ו־continuity/assets; גרף production מוסיף resolved source/group edges. edition של Design לפני materialization לא תנסה לקרוא קובץ שטרם נוצר.

מחיקה או שינוי target קיים במסגרת revision מצריכים plan עם impact/baseline/ownership וסקירה. רישום אינו אישור להחלת תוכן Creator, ו־Design approval אינו אישור apply לקוד עתידי.

## Creator לפי סצנה / #40

ה־Creator מקבל משימה מאושרת אחת או group מצומד ומציע Python רגיל. הוא אחראי לדיוק התוכן והדוגמה, readability, indentation, typography/RTL/math לפי המפרט, זהות רישום ו־continuity. הוא מדווח honestly על checks שלא נבדקו. הוא אינו משכתב החלטות Intent/Design ואינו מפעיל קבצים, CLI או render.

ה־packet מכיל project projection, objectives/message רלוונטיים, style שנצרך, scene spec, continuity כניסה/יציאה, assets נדרשים, source checksum וקוד נבחר, conventions ותיקון מקומי. `design.scene_order` יישאר רק אם הסצנה צורכת אותו; אחרת נמסרים adjacent IDs רלוונטיים כדי לא לפסול את כל המצגת בעקבות שינוי סדר בלתי קשור. selectors חדשים יהיו allowlist ממוספרת, לא JSONPath שהמודל ממציא.

פרטי catalog path/root והבקשה המלאה בפרויקט אינם נדרשים בהכרח ל־Creator. כיום project מוזרק כמעט במלואו; נוסיף projection לפי role כדי שלא להדליף דרך project את כל דרישות הסצנות האחרות. מזוהים refs והחלטות מחייבות נשמרים ב־consumption; לא ניתן לטעון ששדה לא נצרך כאשר המסמך המלא עדיין בפקט.

המודל יכול לקבל descriptions של assets טקסטואליים אך אינו נחשב כמי שצפה בתמונה. קובץ עזר חסר יוביל ל־needs_context; הרחבת source selection דורשת allowlist/checksum ואינה מעניקה גישה חופשית.

משימה עצמאית פותחת thread חדש. תיקון מקומי עם dependencies, skill profile ו־policy זהים מחדש את אותו thread. שינוי upstream יוצר משימה/thread חדשים עם packet מעודכן; כשל resume אינו fallback שקט ל־start. ההרצה סדרתית, retry אוטומטי נשאר כבוי לפי מדיניות runner.

**אחריות Python:** syntax/identity/scope validation, staging, draft render, איסוף קבצים ו־checksums, verify ואישור apply, canonical update ו־delivery. מקור שהשתנה מאז packet יידחה. הצלחת render אינה אישור אנושי או הוכחה שאין חפיפה.

## משוב, בדיקה והסלמה / #40, #41

המסלול הוא ראיה → diagnostic/feedback ממוקד → case/route → candidate מתוקן → draft → inspection → אישור גרסה. המפעיל מתאם את הלולאה; אינו מתקן את קוד Creator ידנית כחלק שגרתי מהניסוי.

נשמור `FEEDBACK.actor=user` למשוב שהמשתמש מסר. diagnostics טכניים יעברו ברשומה נפרדת ומוגדרת: ID, producer=service|operator, criterion ID, task/scene/candidate ref, observation, evidence ref/hash ו־requested scope. Operator inspection תסומן כממצא מפעיל, לא כתשובת משתמש ולא כ־Reviewer עצמאי.

ל־case תהיה יכולת להפנות ל־diagnostic IDs בנוסף למשוב אנושי. ניתוב טכני מפורש לסצנה יכול להיעשות מכוח פקודת מפעיל מורשית; פעולה חוצת stage או impact עמום נשארת בשער אישור התוכנית הקיים. שום diagnostic אינו מעניק approve-plan, apply או finish. render failure נקלט גם אם אינו מחזיר preview מוצלח, ומייצר evidence מספק לתיקון במקום task ללא הסבר.

טעות implementation נשארת Production; מפרט שאינו מאפשר הסבר נכון חוזר Design; שינוי קהל/יעדים/היקף חוזר Intent. route מוצע בפלט `needs_revision` ונפתר במנגנון הקיים, לא לפי ניחוש טקסטואלי בבקר.

reuse של סצנה אחרת מחייב before/after consumption תואם והגנות source/edition. unknown אינו pass. יישמרו מקרים שבהם source/group/style משותף מרחיבים impact. הוספת ref דידקטי חדש אינה אמורה לפסול כל Creator אם ה־projection שלו לא השתנה; הוכחה כזו תבוסס על התוכן שנמסר בפועל.

## Skill binding והקצאת כלים / #38–#40

binding ייבחר מתוך profile סגור לפי `(role, phase, mode, contract_set, project_kind, didactic_scope)` ויכלול רשימת skills מסודרת. אין בחירת שם skill חופשית מפלט מודל.

| profile | מסמכי חובה | מסמכים שלא יוזרקו |
| --- | --- | --- |
| director/intent | Director v0.1 מותאם ורפרנסי intent-model/interaction-policy/directorial-brief שנבדקו | scene-planner, pilot protocol בשגרה, תסריט מלא, render logs |
| designer/didactic | Didactics + didactic-brief; הוראות phase/contract | Creator, כל קוד המצגת, pilot-cases בשגרה |
| designer/visual | scene-planner חזותי + visual brief/handoff + תמצית gates | שאלון Director מלא, הוראות research lifecycle |
| creator/production | Creator isolated + implementation references שנבחרו + mode policy מותאם | הוראות המחייבות הרצת shell/render אצל המודל |
| operator | orchestration, mode/approval/research/tool lifecycle | אין להזריק הוראות אלה במלואן לכל role |

הפניות Guided/Flexible יעובדו לסעיפים מתאימים לפי אחריות; מקור מלא יישמר ב־provenance ומפעיל יפעל לפיו. ההנחיה לבחירת מצב/מחקר אינה נשאלת מחדש בכל thread. סדר documents ושדות manifest קבוע; לכל מסמך path, version/source ו־SHA256. fingerprint כולל adapter, profile, schema וכל המסמכים האפקטיביים, ונשמר ב־workflow/task/packet.

ל־Designer יישמרו שני fingerprints לפי phase, במקום ערך יחיד שמסתיר שוני במסמכים. `role_skills.py` וה־store יתמכו בכך במפורש. חסר mandatory skill יפיק skill_missing עם role/profile/path והנחיית התקנה. אין fallback ל־scene-planner או ל־home directory.

resources יארזו ב־wheel; הוראות operator נחוצות ל־external projects יועתקו/ייפתרו דרך package resources כמו Creator כיום. בדיקת wheel נקי לא תטען sources מפרויקט Research או מתיקיית משתמש. README של snapshots יתעד מקור, hashes, גרסת התאמה והשינויים המכוונים; אין להציג התאמה כעותק זהה למקור.

## מצב, אישורים ותאימות

| נתון קיים | התנהגות מוצעת |
| --- | --- |
| artifacts payload/1 | קריאה ואימות עם סכמות היסטוריות מוקפאות; hashes ו־provenance נשארים כפי שהיו |
| workflow snapshot/1 או /2 | זיהוי legacy contract set; פתיחה לא מפעילה התמחות חדשה או שינוי מצב יצירה |
| workflow פעיל במימוש V2 הישן | ממשיך עם profiles והחוזים המוקפאים שלו; אין חידוש thread עם skill חדש |
| migration להתמחות | פעולה מפורשת בנפרד: plan, גיבוי, refs חדשים, impact ותסקיר אישורים; אין התאמה אוטומטית של Intent חזותי ל־Intent קצר |
| approval ישן | תקף רק ל־ref/scope המקורי; המרה אינה מרחיבה אותו לתוכנית או קוד חדשים |
| research/export ישן | נשאר נתמך עם versions המקוריים; אין שינוי bytes של artifacts שנשמרו |
| edition/reuse/rollback | שומר contract set, phase ו־registration refs הרלוונטיים; rollback אינו מוחק מקור חיצוני |

בתחילה נתמוך בביצוע legacy באמצעות snapshot profiles קיימים, לא רק בקריאה. אם מתגלה שילוב ישן שלא ניתן לבצע בבטחה, נעצור עם actionable unsupported_version ונציע migration מפורש; אין מעבר V1 אוטומטי. בדיקות יכסו גם המשך workflow קיים עם resources ישנים, ולא רק טעינת JSON.

אירועי didactic gate ו־registration יתווספו כפעולות תפעוליות בבקר ויחוברו ל־#43: task/phase/request/run/thread/scene/design/effect IDs, skill fingerprints ותוכן שנמסר. שינויים אלה לא ישנו את סמנטיקת consent, epochs, sealing, purge או expected invocation manifest. כל phase הוא invocation נפרדת, גם כאשר role זהה. usage משותף לא יחולק שרירותית לסצנות.

full export ישמר תוכן didactic, Design, registration mapping ו־diagnostics רק בתחום ההסכמה; metadata allowlist לא תחשוף שיחות או נתיבים אישיים. export/integrity schema יעודכן רק במידה הנדרשת על פי שינוי בפועל, עם verifier ממוספר ו־legacy tests. שלמות ZIP וכיסוי מחקר ימשיכו להיות בדיקות נפרדות.

## V2 כברירת מחדל בענף הפיתוח

הפרמטרים העצמאיים הם `workflow_version`, `mode` ו־research consent. ברירת המחדל ליצירה חדשה היא V2; mode נשאר חובה מפורשת ומחקר opt-in. אין בדיקת branch בזמן ריצה. ההתנהגות נובעת מהקוד/תצורת החבילה בענף זה.

`studio workflow start` נשאר כניסת V2 מפורשת. נרחיב את `studio authoring start` לניתוב גרסה עם `--workflow-version {v1,v2}` וברירת מחדל v2. במסלול V2 יידרשו mode, model ונתוני project/request; היעדרם מחזיר actionable setup required לפני כתיבה, ולא פותח בשקט V1. בחירה מפורשת v1 מפעילה את שירות ה־authoring הקיים.

פעולות status/preview/revise/resume על מזהה workflow/session קיים נפתרות לפי זהותו וגרסתו השמורה; שינוי ברירת המחדל לא מנתב session V1 ל־V2. RPC של workflow יקבל start כחלק מהרחבת אותו service; RPC legacy יישאר מזוהה ויתעד בחירה מפורשת V1, בעוד entry point חדש ליצירה יבחר V2. שימוש extension ב־legacy לא ישונה בלא בדיקת חוזה; אין במסגרת זו בניית UI חדשה ל־#44.

יש לעדכן root/generated AGENTS, Creator/operator instructions, `project_builder` resource copying, CLI help ותיעוד. Starter scene שנוצר ב־project init הוא משאב טכני קיים ואינו כופה עליו את כל המצגת. render/validate/build/export עצמאיים נשארים במסלולם, בכפוף ל־managed-target delivery guards שכבר קיימים.

## דוגמת Binary Search — handoffs וחבילות הקשר

זו דוגמת חוזים קונקרטית לתכנון בלבד, לא יצירת deck, לא ריצת מודל ולא טענת אישור משתמש. JSON להלן הוא projection קריא מתוך packet מוצע; ערכי refs/hashes מחושבים בידי השירות במימוש ואינם מומצאים כאן. fixtures מלאים שייבנו במימוש חייבים לעבור את הסכמות החדשות.

**מקור בקשה לדוגמה:** תלמידי תיכון המכירים מערכים, לולאות וחיפוש לינארי; מצגת עברית לשיעור על חיפוש בינארי במערך ממוין. הצעות לפרטי זמן ודוגמה נחשבות assumptions עד שהמשתמש יקבע אותן. לא נקבע כאן Guided/Flexible עבור משימת יצירה אמיתית.

Intent מוצע מכיל מטרות `o-eliminate`: להסביר מדוע השוואה במערך ממוין מאפשרת לפסול טווח, ו־`o-select`: לבחור שיטת חיפוש ולנמק את התנאים. ההיקף אינו כולל מימוש Java מלא או הוכחת סיבוכיות. מסע הקהל: צורך בחיפוש → מה סדר מאפשר להסיק → בחירת בדיקה → יישום והכרעה במקרה חדש. אין בו מיקום תאים, צבעים או עשרה beats.

```json
{
  "role": "designer",
  "phase": "didactic",
  "project": {"language": "he", "format": "slides", "didactic_scope": "lesson"},
  "task": {
    "intent_projection": {
      "audience": "תלמידי תיכון",
      "prior_knowledge": ["מערכים", "לולאות", "חיפוש לינארי"],
      "objectives": ["o-eliminate", "o-select"],
      "scope_excludes": ["מימוש Java מלא", "הוכחת סיבוכיות"]
    },
    "sources": [],
    "required_result": "didactic_plan"
  },
  "local_working": {"feedback": [], "diagnostics": []}
}
```

תוכנית דידקטית לדוגמה: התלמיד מציע חיפוש ברשימה, מקבל את אותו מערך עם הבטחת מיון ומחליט מה השוואה מוכיחה; משווה בדיקת קצה לבדיקה פנימית לפי הטווח שנותר; מבצע צעד נוסף; לבסוף בוחר בין שיטות במקרה שבו משתנה תנאי אחד. הסבר על המחצית מופיע אחרי בחירת התלמיד. לא נאמר שכל צעד חוצה בדיוק גם במספר אי־זוגי. המשימה המסכמת בודקת תנאי בחירה, ולא רק trace נוסף.

Design מציע שתי סצנות לוגיות:

| scene | beats | התקדמות ו־continuity | קבלה |
| --- | --- | --- | --- |
| `ordered-evidence` | `search-task`, `predict-discard`, `show-proof` | דוגמה `[3,7,11,18,25,31,42]`, יעד 25; בסיום נותר `[25,31,42]` אחרי השוואה ל־18 | התלמיד מציע טווח לפני החשיפה; כיוון החץ והפסילה נכונים |
| `probe-and-transfer` | `compare-probes`, `repeat-step`, `choose-method` | משחזר את מצב הכניסה מהחוזה, ללא תלות ב־mobjects חיים מהסצנה הקודמת; סיום בשאלה על תנאי שימוש | לפחות החלטה אחת לפני reveal; transfer מחייב נימוק |

תלות ברציפות הראשונה היא מידע מוגדר; אינה היתר לצרף את כל קוד הסצנה. רישום מוצע לאחר אישור: deck `binary-search`, קבצים נפרדים ו־classes נפרדות. אלה naming proposals, לא רישום שבוצע.

```json
{
  "role": "creator",
  "phase": "production",
  "task": {
    "scene_id": "ordered-evidence",
    "objective_ids": ["o-eliminate"],
    "approved_data": {"array": [3,7,11,18,25,31,42], "target_value": 25},
    "beats": ["search-task", "predict-discard", "show-proof"],
    "continuity": {"entry": "כל המועמדים פעילים", "exit": "נותרו 25,31,42"},
    "style_projection": {"language": "he", "rtl": true, "array_direction": "left-to-right"},
    "acceptance": ["אין reveal לפני pause לחיזוי", "ההשוואה 25>18 פוסלת את ארבעת התאים עד 18 כולל, מכוח הבטחת המיון"]
  },
  "local_working": {"sources": ["resolved baseline source supplied by service"], "diagnostics": []}
}
```

המפרט המקוצר אינו תחליף ל־beats מפורטים ב־Design אמיתי. בפלט יישמר במפורש שהפסילה נובעת מההשוואה לתא שנבדק ומהבטחת המיון, ולא מידיעה מוקדמת של הפתרון.

packet הסצנה השנייה מכיל רק את שלושת ה־beats שלה, חוזה כניסה `[25,31,42]`, יעדים `o-eliminate/o-select`, style רלוונטי ומקור קוד שלה. אין בו מקור הסצנה הראשונה, שיחת Director או משוב מקומי שלה. בתיקון מכוון של תווית עברית בסצנה הראשונה diagnostic מצביע ל־candidate/beat/artifact מדויקים; הוא חוזר ל־thread הראשון, ומקור/refs/packet הסצנה השנייה אינם משתנים אם continuity ו־style לא השתנו.

במימוש יישמרו לצורך בדיקה packet.json מלא לכל phase, manifest כולל bytes ו־fingerprints, לפני/אחרי local revision ו־proof של consumption. קיומם העתידי כאן הוא דרישת קבלה; הם לא הופקו במסגרת הדיזיין.

## מפת שינוי לקוד ול־issues

| שינוי | מודולים קיימים להרחבה | שיוך |
| --- | --- | --- |
| Intent קצר, decision provenance ו־discovery | contracts, controller, resources | #38, יסודות #36/#37 |
| profile מרובה skills ומסמכים ארוזים | role_skills, context, resources, pyproject, project_builder | #38–#40 |
| didactic phase/gate, visual walkthrough | contracts, controller, context, store | #39 |
| logical → resolved scenes ו־registration effect | controller, production, catalog/project services, delivery, revisions | #39/#40 |
| context projections, group policy ו־source selection | context, dependencies, controller | #40/#36 |
| diagnostics עם provenance וניתוב | contracts, controller, revisions, production | #40/#41 |
| גרסאות, legacy approvals ו־reuse | contracts, artifacts, store, dependencies, revisions | #38–#40/#41 |
| phase/registration evidence וכיסוי | telemetry, research_workflow, coverage/export/integrity לפי צורך | #43 |
| ברירת מחדל והמשך V1 מפורש | CLI/RPC, project_builder, AGENTS, operator docs | #34/#37 + דרישת המשתמש |

## אימות וקבלה לפני פיילוט

בדיקות דטרמיניסטיות ירחיבו את suites הקיימים; fixture של מודל אינו ראיה לאיכות מקצועית או להרצה אמיתית.

| תחום | תרחישים נדרשים |
| --- | --- |
| Director | v0.1 עם adapter V2 ו־hashes של המקור וההתאמה אכן מוזרק; incomplete/complete request; שימור דרישה; אין brief חובה; handoff עצמאי |
| Designer | Didactics רק כאשר חל; NOT_READY חוסם visual; gates עם evidence; visual אינו מתחיל מראש; walkthrough ו־objectives coverage |
| Registration | שני יעדים חדשים; zero targets בתחילת משימה; target קיים; קובץ משותף מצומד; התנגשות/escape/cycle; crash/replay בכל גבול |
| Creator | source בחירה נכון; sentinel מסצנה אחרת חסר; thread חדש לכל task; local resume; no unrelated changes; upstream escalation; render recovery |
| Provenance | diagnostic שירות אינו actor=user; gate acceptance אינו human approval; approval stale נדחה |
| Compatibility | artifacts/1, workflow פעיל, legacy resources, migration מפורש, editions/rollback/reuse, research exports והתקנה נקייה |
| Default | new=v2, explicit=v1, mode חובה, research עצמאי, V2 error ללא fallback, maintenance ללא שינוי |

בדיקות packets יבדקו טקסט ו־hashes בפועל, לא רק שמות skills. בדיקות הבדלים יוכיחו שגם מסמך לא רלוונטי, source אחר ו־transcript sentinel אינם מוזרקים. תקציב הקשר ייכשל עם הסבר במקום חיתוך קוד/JSON.

לאחר המימוש והבדיקות, פיילוט אמיתי עם Director, Designer בשני phases ולפחות שני Creator tasks, draft, תיקון מקומי וראיות לשימור הסצנה האחרת. הוא דורש בחירת מצב, budget ואישורי תוכן/סיום/ייצוא. מחקר יתבצע רק בהסכמה ובשיוך מאומת; בלעדיו ניתן לבדוק יצירה אך לא לטעון לקבלת מסלול המחקר.

## תנאי לסקירה ולהתחלת מימוש

ההמלצות המרכזיות לסקירה הן הפרדת Intent מתסריט, פיצול Designer לשני phases באותו בקר, רישום מאוחר דרך effect, ושימור legacy באמצעות חוזים/resources ממוספרים. נדרשת גם סקירת העלות: invocation נוספת ב־Designer ותחזוקת profiles היסטוריים הן בחירות מכוונות.

בחירת המקור ל־Director הוכרעה בשיחה: v0.1 שנמצא, לאחר סקירתו וכל הרפרנסים שלו. אין חסם איתור נוסף. יש להציג את תוצאות הבסיס הסופיות ואת הדיזיין ולקבל אישור משתמש לפני כל שינוי מימוש, בהתאם לבקשה המפורשת ולשער שלב 1 בתוכנית. האישור להשתמש ב־v0.1 אינו אישור לממש את הדיזיין.
