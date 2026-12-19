# התמחות Workflow V2 — מסירת שלב 2

בסיס: `2d1d8d0`. [הדיזיין המשותף](../design/workflow-v2-38-40-specialization-he.md) אושר בשיחה; המשתמש אישר מימוש שלב 2 בלבד וביקש עדכון לפני המעבר לשלב הבא. מקור Director הוא v0.1 שנבחר במפורש. לא הופעל מודל אמיתי או פיילוט.

## מה מומש

- ממשקי `contracts.py` מקבלים payload version מפורש. ברירת המחדל נשארת 1, עם hashes היסטוריים מאומתים. registry ההתמחות נמצא ב־`specialization_contracts.py` ונגיש דרך אותם ממשקים קיימים, ללא מנגנון artifacts נוסף.
- נוספו project/2, Intent/2 ללא storyboard חובה, didactic_plan/1, Design/2 עם סצנות לוגיות ו־walkthrough, ו־scene_task/2 עם רישום פתור. production_candidate/1 ו־style/1 נשמרו.
- בדיקות סמנטיות כוללות decision provenance/evidence, supersedes ללא מעגלים, מפת יעדים, רצף סצנות/שלבים, walkthrough, ושער READY/NOT_READY עם חמשת התנאים וראיות. אלה guardrails למבנה ולסתירות, לא הוכחה לאיכות הוראה.
- ArtifactRepository קורא ומפרסם גרסאות שונות, מאמת schema hash לגרסה הנכונה ומשמר bytes/provenance של גרסה ישנה. Design חדש מקושר ל־didactic ref המדויק, דורש READY אם התוכנית קיימת, ו־scene_task פתור מקושר לעיצוב הלוגי שלו.
- `binding` תומך בבחירה מפורשת `specialization-v1`, role/phase, mode ו־project kind/didactic scope. ההזרקה מבוססת מסמכים ארוזים לפי תפקיד; visual מקבל skill נוסף עם תמצית gates עבור שיעורים. חסר או שינוי במקורות הארוזים מחזיר שגיאה; אין קריאה מתיקיית הבית או fallback לסוכן אחר.
- manifest כולל גרסת מקור/התאמה, hashes של מקורות, המסמכים שהוזרקו בפועל וסכמת הפלט. נשמרים fingerprints דטרמיניסטיים. source snapshots המקוריים נשמרים בנפרד ואינם מוזרקים אוטומטית.
- ContextSelection ו־ContextBuilder תומכים בחוזה וב־phase המפורשים. נבדקים התאמת פרויקט/פרופיל, גרסאות artifacts, תלות דידקטית נדרשת ו־READY לפני visual. הקשר didactic אינו מקבל Design חזותי. אישורים נשארים דרך ApprovalView הקיים.
- ה־wheel כולל את המקורות, ההתאמות, הרפרנסים ו־provenance JSON. בדיקה בונה ממקור נקי, מתקינה לתיקייה נפרדת ובודקת את שמונת צירופי profiles ומצבי העבודה מתוך ההתקנה.

## Skills לפי profile

| profile | המקור וההתאמה |
| --- | --- |
| director/intent | Director v0.1, עם intent-model, interaction-policy ו־directorial-brief מותאמים ל־JSON ול־Designer handoff |
| designer/didactic | Didactics v0.1 ו־didactic-brief; פעולות חיפוש ושאלות מועברות למפעיל ולבקשות הקשר |
| designer/visual | scene-planner מותאם לסצנות לוגיות; תמצית gates נוספת רק לשיעור |
| creator/production | Creator מבודד, רפרנס מימוש ורפרנס Guided/Flexible מותאם |
| operator | מסמך נפרד לאחריות כלים, אישורים ומחקר; אינו מוזרק במלואו לסוכני התוכן |

תיעוד מקור, התאמות ואריזה נמצא גם ב־`workflow_v2/resources/README.md`. המקור המדויק של Director מסומן v0.1, ללא טענה שאותר v0.2.

## אופן שימוש בתשתית

דוגמה ל־API, לא פקודת CLI חדשה:

```python
binding("director", "guided", contract_set="specialization-v1",
        phase="intent", project_kind="educational", didactic_scope="lesson")
payload_schema("intent", 2)
output_schema("designer", contract_set="specialization-v1", phase="didactic")
```

`ContextSelection` נושא אותם שדות לבניית packet. פרסום artifact בגרסה חדשה נעשה עם `payload_version=2` במאגר הקיים. בחירת mode בדוגמת API היא fixture מפורש בלבד, לא בחירת מצב למשימת יצירה חדשה של המשתמש.

## גבול השלב ותאימות

לא שונו `WorkflowController`, `WorkflowStore`, CLI, AGENTS או ברירות המחדל. הקריאות הקיימות `binding(role, mode)` והחוזים ללא version מפורש נשארים במסלול legacy המוקפא. binding fingerprints לשלושת התפקידים ו־schema hashes לכל סוגי ה־envelopes הישנים נבדקים מול fixture שנגזר מקוד HEAD ו־packets של שלב 0.

אין migration אוטומטי, שינוי snapshot או חידוש thread תחת skill חדש. שילוב artifact ישן ב־packet התמחות חדש נעצר עם דרישת migration מפורש. חיבור Director לבקר ייעשה בשלב 3; מימוש phases, quality acceptance שאינו human approval ורישום סצנות בבקר ייעשו בשלבים הבאים. מנגנון שלב 2 אינו מציג READY כאישור משתמש.

## בדיקות ותוצאות

- 21 בדיקות חדשות עברו, כולל התקנת wheel, מסמכים מוזרקים, גרסאות/hash preservation, תוצאה יחידה, שערים, מקור חסר, packets לפי phase ו־source selection.
- 3 בדיקות legacy ממוקדות עברו אחרי עדכון בדיקות התלויות האחרונות: roundtrip artifact, ContextBuilder ו־skill-change guard; 18 מקרים אחרים באותו קובץ לא נבחרו בהרצה זו.
- רגרסיית workflow/revisions/completion/research integrity/export: **92 passed**, 201.64 שניות, ואזהרת audioop deprecation אחת. אלה בדיקות המימוש הקיים מול השינוי המשותף; שלוש בדיקות ה־legacy הממוקדות לעיל הן חזרה על חלק מקבוצה זו ואינן נספרות כתרחישים ייחודיים נוספים.
- קומפילציית Python ו־`git diff --check` עברו. אזהרות Git על המרת LF ל־CRLF אינן שינוי של מקורות ה־skills ההיסטוריים.

במהלך בניית בדיקת ה־wheel, build ראשון נתקל ב־WinError 183 בגלל תיקיית build קיימת. בדיקת ההפצה עודכנה לבנות מהעתק מקור נקי, ללא מחיקה או שינוי בתיקיית build הקיימת, ועברה. לא הוחלשו assertions ולא נוספו dependencies.

ראיות JUnit מקומיות: `.manim-studio/specialization-baseline/stage2-new.xml`, `stage2-legacy-final.xml` ו־`stage2-regression.xml`. הבדיקות החדשות הורצו ב־sandbox; הרגרסיה הורצה מחוצה לו בעקבות Access denied בארכוב שאומת בשלב 0. חוסר נראות filesystem והיעדר מודל אמיתי נשארים מגבלות מפורשות. אין טענת חיסכון בטוקנים או שיפור באיכות.

שלב 3 לא התחיל. זהו checkpoint למסירת תוצאות שלב 2 לפני ההמשך.
