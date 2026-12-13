# דיזיין #36: חוזי סוכנים ובניית הקשר

תאריך: 13.12.2026. סטטוס: מומש מקומית; ראו [תיעוד ההפעלה והאימות](../workflows/experimental-workflow-v2.md). מסלול היצירה הקיים נשמר.

Issue: [#36](https://github.com/alonshoa/Manim-Studio/issues/36), הורה [#34](https://github.com/alonshoa/Manim-Studio/issues/34), תלות [#35](https://github.com/alonshoa/Manim-Studio/issues/35). המשך: [דיזיין #37](workflow-v2-37-controller-he.md).

## ההחלטה והבסיס

נוסיף חבילת `manim_studio.workflow_v2` עם חוזי JSON Schema, מאגר revisions בלתי משתנים ו־ContextBuilder דטרמיניסטי. סוכן מקבל packet מפורש של תוצרים נבחרים, הוראות תפקיד ומידע מקומי נחוץ. אין העברת תמלילים בין תפקידים. Python בודק זהות, תלות, תקפות ומדיניות; המודל מציע תוכן או מבקש מידע חסר. אישור משתמש ומעברי workflow הם באחריות #37.

הבסיס שנבדק הוא המימוש המקומי ב־`C:/Users/shoaa/.codex/worktrees/workflow-v2/Manim-Studio`, commit ‏`5a671f2`, ענף `codex/workflow-v2-agent-runner`. בעת התכנון ה־checkout הראשי היה ב־`06af198`; לפני המימוש עודכן באישור המשתמש ל־`5a671f2`, כולל #35. לא שינינו את ה־worktree הנפרד של #35.

| עובדה במימוש #35 | משמעות ל־#36 |
| --- | --- |
| `RunRequest.input_packet: str`, ‏`output_schema: dict`, ‏`schema_version=1` | מסדרים packet ל־JSON יציב בתוך string; אין שינוי בחתימת runner |
| `resume(request: RunRequest, thread_ref: str)` | לא מוסיפים `ResumeRequest` כפי שהוצע בדיזיין הישן |
| `RunStore.publish` מקפיא תוצאת run עם manifest ו־hash | פרסום זה אינו אישור אנושי ואינו בודק גרף תלויות |
| המדיניות היא read-only/never, ללא MCP, shell, hooks או nested agents | packet חייב להכיל קטעי קוד ומידע נחוצים; אין להניח שהסוכן יקרא פרויקט או ירנדר |
| cwd ריק לכל task חדש; נראות הקלט חלקית ואין בידוד filesystem מוכח | כמות מוזרקת ניתנת למדידה; אין טענה לחסימת כל קריאה |
| `jsonschema` ו־`digest` כבר קיימים בענף | משתמשים בהם; לא מוסיפים מנוע סכמות שני |

דוח #35 ב־`docs/workflows/experimental-agent-runner.md` בענף הנבדק מתעד Go ל־#36/#37 עם מגבלות נראות. הוא גם מתעד כשלי regression קיימים, ולכן אינו ראיה שכל ה־suite ירוק. במסגרת הכנת דיזיין זה לא הורצו מודלים או בדיקות runtime מחדש.

## החוזה המשותף לתוצרים

כל תוצר הוא envelope עם payload מטיפוס ידוע. שמות השדות והמודולים להלן מוצעים, פרט לממשקי #35 המפורטים לעיל.

| שדה | כלל |
| --- | --- |
| `schema_version` | גרסת envelope מספרית; מתחילים ב־1 |
| `kind`, ‏`payload_version` | למשל `intent`, גרסה 1; schema מקומי מתאים, ללא references חיצוניים |
| `project_id`, ‏`workflow_id`, ‏`artifact_id`, ‏`revision` | מזהים יציבים; revision מספר שלם חיובי שנקבע במאגר |
| `payload` | תוכן לפי kind; שדות חובה ו־`additionalProperties: false` בכל מבנה סגור |
| `dependencies` | רשימת ArtifactRef מדויקים; אין הפניה ל־latest |
| `provenance` | role/task/run/thread של המקור, packet hash, schema hash, זמן וגרסת builder; מקור אנושי מסומן במפורש |
| `payload_hash` | `agents.store.digest(payload)`; checksum אינו הוכחת אישור |

`ArtifactRef = {artifact_id, revision, payload_hash}`. הפניות נפתרות רק בתוך אותו project/workflow. שם נתיב שמגיע מהמודל אינו סמכות לקרוא קובץ. המודל מחזיר payload ותלויות מוצעות בלבד; Python קובע מעטפת, מזהים ו־provenance מתוך בקשת המקור. ניסיון לזייף מזהה run או אישור נדחה.

אימות כולל schema וגם כללים סמנטיים: IDs ייחודיים, refs פתירים, סוגי תלות נכונים, גרף ללא מעגלים, יעדים ונתיבים רשומים, קישורי מטרות/קריטריונים קיימים ורציפות סצנות. `schema_version` לא מוכר נדחה. שינוי גרסה אינו המרה שקטה: migration מפורש יוצר revision חדש ושומר מקור; הדור הראשון אינו מבצע migration אוטומטי.

## סוגי payload ותפקידי הסוכנים

| סוג | תוכן מחייב |
| --- | --- |
| `project` | שם, שפה, פורמט פלט, project root מאומת, catalog path, אילוצי זמן/רזולוציה, קהל ומדיניות mode נבחרת |
| `intent` | קהל וידע קודם, מטרות עם IDs, מסר, היקף, outline, אילוצים, שאלות פתוחות וקריטריוני קבלה |
| `style` | צבעים, טיפוגרפיה ו־RTL, notation, תבניות פריסה, asset refs עם hash, API/code refs נבחרים ל־Manim Kit |
| `design` | script ונרטיב, רשימת scene IDs מסודרת, קישור למטרות, storyboard, תזמון, מעברים, תלויות style/intent |
| `scene_task` | scene/target/class/source refs, beats עם IDs, פעולות וקצב, acceptance checks, scope עריכה, assets, code refs, continuity |
| `production_candidate` | task/design refs, patch או מקור Python מוצע, base checksum, target, סיכום שינוי וקריטריונים שהסוכן בדק/לא בדק |

`scene_task.continuity` כולל כניסה ויציאה: מצב אובייקטים, שמות סמלים, מיקום/מצלמה, ערכים ודוגמה נוכחית, והנחות לסצנה הבאה. הוא מפנה ל־scene IDs ול־revisions הרלוונטיים. אין להזין לכל Creator את כל קוד המצגת; מספקים את חוזה הרציפות ואת קטעי הקוד הנחוצים. שינוי ביציאה של סצנה מסמן את התלויות שלה לבדיקה חוזרת.

| תפקיד | קלט | פלט מותר |
| --- | --- | --- |
| Director | project, בקשת המשתמש ותשובות נבחרות, intent קודם במשימת תיקון | intent או context request |
| Designer | project, intent מאושר, style, נכסים והגבלות רלוונטיים, feedback ממוקד | design ו־scene tasks, או context request |
| Creator | scene task מ־design מאושר, style, assets, קוד בסיס מזוהה, continuity, feedback מקומי | production candidate או context request |

כל פלט הוא tagged union עם `outcome=proposal|needs_context`. להצעה מצורפים `acceptance_checks` עם evidence refs או `not_checked`, וכן `unresolved_questions`. שאלות חוסמות מונעות אישור. הצהרת המודל על בדיקה אינה תוצאת validator/render. ‏`needs_context` מחזיר רשימת requests עם ID, סיבה, היקף נחוץ, סוג המידע והאם הוא חוסם. אין בו פקודת shell או הרשאה להרחיב גישה.

Feedback הוא רשומה מובנית: מזהה, actor, artifact/scene/beat ref מדויק, observation, שינוי מבוקש, severity וקריטריון קבלה. #36 מגדיר פורמט; #37 בוחר משימה לתיקון מפורש. ניתוב משוב אוטומטי חוצה שלבים שייך ל־#41. פרומפטים מקצועיים והערכת איכות פדגוגית מלאה שייכים ל־#38–#40.

## טיוטות ואישורים

נשמור ב־`.manim-studio/workflow-v2/workflows/<workflow-id>/artifacts/<artifact-id>/<revision>/` את `artifact.json`. כל revision בלתי משתנה, כולל טיוטה. תוצר חלקי שלא פורסם אינו פתיר. המאגר יכתוב temp, יבצע fsync, ויחליף אטומית לתיקיית revision מוכנה באותו volume; נדרשת נעילת metadata קצרה למניעת הקצאת revision כפולה.

טיוטות ואישורים נפרדים לוגית: רשימת ההצעות ומפת `approved_refs` נשמרות ב־snapshot של #37. קיום קובץ או `validated=true` של #35 אינו הופך תוצר למאושר. `ArtifactRepository.get(ref)` בודק תוכן; `ApprovalView.require(ref)` בודק שה־snapshot הנוכחי עדיין מאשר אותו ואת תלויותיו. אין קובץ mutable בשם latest שמוזרק לסוכן.

פרסום payload לפני snapshot מאפשר orphan אחרי קריסה; הוא נשאר טיוטה בלתי פעילה. snapshot רשאי להפנות רק לתוצר שכבר פורסם. כך שינוי אחד ב־snapshot הוא נקודת הפרסום של אישור, בלי עסקה אטומית בין כמה קבצים. #35 ממשיך לשמור run/result/usage; אין שכפול שלהם לתיקיות החוזים. אפשר להשאיר את `RunStore.publish` לניסויי ה־PoC, ולייבא תוצאת run מאומתת דרך repository החדש.

## ContextBuilder

ממשק מוצע:

```python
build_context(selection: ContextSelection,
              approvals: ApprovalView,
              policy: RoleContextPolicy) -> ContextPacket
```

`ContextSelection` מציין project/workflow/task/role, refs מדויקים, feedback IDs ו־source refs. ה־builder אינו קורא היסטוריית שיחות, אינו קורא rollout ואינו מפעיל מודל. הפונקציה פותרת רק selections מאושרים על ידי הבקר ומחזירה גם manifest של כל מה שסופק ומה שהושמט.

ארבע שכבות, בסדר serialization קבוע:

1. `global`: חוזה תפקיד, גרסת skill נבחרת, כללי פלט ומדיניות. skills נבחרים מקומית ומזוהים ב־hash; לא נטענים כל ה־skills המותקנים.
2. `project`: תמצית project, mode מפורש, style וכללי שפה/Manim רלוונטיים.
3. `task`: intent/design/scene refs ותוכן נבחר לפי תפקיד, acceptance ו־continuity.
4. `local_working`: הצעה קודמת באותה משימה, feedback נוכחי, קטעי קוד ו־diagnostics ממוקדים.

אלגוריתם: validate selection → resolve refs ו־hashes → בדיקת approval/dependencies → אימות source checksums ונתיבים → בחירת שדות לפי allowlist תפקיד → בדיקת missing context → החלת תקציב → serialization ו־manifest. אותם קלטים וגרסת builder מפיקים אותם bytes/hash; timestamps תפעוליים נשמרים מחוץ ל־packet.

לא חותכים JSON או code באמצע כדי לעמוד בתקציב. רשומות אופציונליות מוסרות לפי סדר עדיפות קבוע ונרשמות. מידע מחייב שחורג מהתקציב מחזיר `context_budget_exceeded` עם פירוט; הבקר מבקש פיצול משימה/בחירה מצומצמת. תמצות סמנטי דורש תוצר חדש וולידציה, ואינו פעולה סמויה של ה־builder.

Context request נעצר ב־#37 במצב `WAITING_CONTEXT`. מפעיל יכול לספק תשובה מובנית או לאשר source ref נוסף; policy נבדקת שוב. החידוש מוגבל לאותה משימה כאשר dependency fingerprint לא השתנה. שינוי upstream יוצר task/thread חדש כדי לא לשמר בטעות הנחות ישנות בהיסטוריה.

## מדיניות גישה וכמות הקשר

| רכיב | מה נאכף כעת | מה אינו מובטח |
| --- | --- | --- |
| שדות packet | allowlists לתפקיד; drafts upstream ותמלילים אינם נבחרים | זיכרון קודם בתוך resume של אותה משימה |
| קבצים | נתיבים יחסיים, resolve ובדיקת containment אחרי symlinks/junctions; hash לפני שימוש; אין secrets/auth home ב־source selection | filesystem sandbox עוין בין threads |
| כלים | מדיניות #35 ללא כלים; source ו־assets מקבלים refs ותוכן טקסטואלי נחוץ | גישת MCP, shell, עריכה או צפייה בתמונה אצל הסוכן |
| skills | הזרקה מפורשת של גרסאות רלוונטיות; skill ה־Creator וה־reference של mode עבור Creator | טעינה אוטומטית דרך AGENTS ב־cwd הריק של runner |

תמונות נשמרות כ־asset refs עם hash ותיאור מאושר. אין להציג תיאור כראיה שהמודל ראה תמונה. אם נדרשת ראייה אמיתית, התפקיד מחזיר capability חסרה; הרחבת runner נבדקת בנפרד.

manifest מכיל bytes ב־UTF-8 לכל שכבה ולכל רכיב, מספר refs וקטעי קוד, omitted items, `packet_hash`, policy/skill fingerprints ו־token estimate עם שם estimator וגרסתו. ברירת המחדל היא מגבלות bytes לכל role; אין המרת bytes לטוקנים שמוצגת כמדידה. אומדן שאינו זמין נשמר null. usage בפועל נלקח מ־#35 לפי run וכולל overhead/היסטוריה/cache שאינם חלק מ־packet; לא מחברים אותו שוב למדידת גודל ההזרקה.

## דוגמת handoff ובדיקת תאימות

fixture סינתטי ל־head insertion, ללא יצירת סצנה ממשית:

```text
project p1/r1 → Director → intent i1/r1 (טיוטה)
אישור מפורש i1/r1 → Designer → design d1/r1 + scene task s1/r1
אישור bundle של d1/r1 ו־s1/r1 → Creator packet:
  project p1/r1, intent i1/r1 objectives [o1], style st1/r1
  scene s1/r1: new.next=old_head ואז head=new
  continuity: כניסה head=A; יציאה head=N, N.next=A
  assets [nodes/r1], code refs [source checksum, Manim Kit refs]
  acceptance [סדר ההשמות, שימור A, RTL אם יש כיתוב עברי]
```

כל החצים ייפתרו ל־ArtifactRef מלא, לא למחרוזת המקוצרת בדוגמה. הכניסה ל־Creator אינה כוללת שיחת Director/Designer או לוגי render לא רלוונטיים. שינוי intent ל־r2 משאיר את d1/r1 זמין לעיון אך לא מתאים ל־handoff חדש.

ה־payload מתאר החלטות ותלויות, לא DSL לאנימציה. `production_candidate` נשאר Python/patch רגיל. לא משנים catalog YAML, source class names, beat markers או פורמט פרויקט. `project_builder` ממשיך להעתיק את Creator skill באותו אופן. #36 בודק source refs וקטלוג קיים; הוא אינו יוצר target או מפעיל `apply_scene_patch`.

## תוכנית מימוש וקריטריוני מסירה

| שלב | קבצים מוצעים |
| --- | --- |
| 1 | `workflow_v2/contracts.py`, ‏`schemas/*.json`: envelopes, refs, תוצרים, feedback ו־context requests |
| 2 | `artifacts.py`: immutable repository, semantic validation ו־ApprovalView לקריאה |
| 3 | `context.py`, ‏`role_policy.py`: builder, budgets, skills ו־manifest |
| 4 | `tests/test_workflow_contracts.py`, ‏`test_workflow_context.py` ו־fixtures של השרשרת המלאה |

| דרישת Issue | הוכחה נדרשת במימוש |
| --- | --- |
| Round-trip ו־versioned handoff | encode/decode בעברית, unknown version, שדות חסרים, dangling refs, hash שגוי, dependency stale ומעגל נדחים |
| Intent → Design → Scene ללא תמלילים | fixture מלא, בדיקת packet bytes ו־allowlist, sentinel בשיחה/לוג לא נבחר אינו מופיע |
| הקשר Creator שלם | style/assets/source checksum/continuity/acceptance; שדה מחייב חסר עוצר build |
| מדיניות ומדידה | foreign project, draft upstream, path escape ו־junction נדחים; budget/omission ומדידת UTF-8 דטרמיניסטיים |
| תאימות קיימת | בדיקות project_builder, project_verifier, catalog, staged_edits ו־Creator initialization הקיימות; אין שינוי ב־default CLI |

בדיקות אלה אינן צורכות מודל. #36 נמסר כאשר schemas, דוגמת packet ו־manifest עוברים את הבדיקות; בדיקות מכונת האישורים וה־restart מתבצעות ב־#37. סדר המימוש: שילוב #35 → #36 → #37 → מימוש התפקידים ב־#38–#40.
