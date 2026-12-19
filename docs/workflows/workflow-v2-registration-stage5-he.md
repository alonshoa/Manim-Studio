# מסירת שלב 5 — רישום סצנות מתוך Design מאושר

השלב מממש את המעבר מסצנות לוגיות לקטלוג ולמקורות מוחשיים דרך שירות Python, עם plan לאישור ו־effect מתועד בבקר הקיים. המודל אינו מקבל גישת filesystem או כלי רישום. לא נוספו dependencies.

## הפעלה וגבולות אישור

לאחר אישור Design/2 במסלול specialization-v1, מפעילים:

```text
studio workflow plan-registration <workflow-id> --store <store> --command-id <id> --expected-generation <g> --json
studio workflow register-scenes <workflow-id> --store <store> --command-id <new-id> --expected-generation <new-g> --plan-hash <reviewed-plan-hash> --json
```

שתי הפעולות זמינות גם דרך WorkflowController.command ו־workflow.command ב־RPC הקיים. plan-registration אינו יוצר מקור סצנה או משנה catalog. הוא מציג ב־status את ה־Design ref, מיפוי logical scene → target/class/path/base/renderer, קבצים שייווצרו, checksums של לפני/אחרי ותוכן baseline טכני. אישור register-scenes מתייחס ל־plan hash ול־generation מדויקים; Design שונה או שינוי generation מחייבים תכנון מחודש.

אישור Design לבדו אינו מפעיל רישום. אישור רישום נרשם בנפרד, ואינו אישור לתוכן Creator עתידי. baseline השירות מכיל class עם construct ריק ו־pass, ללא הסבר לימודי או אנימציה.

## תכנון ואימות

- Design מאושר ללא targets מוקדמים יכול להפיק כמה סצנות, בקבצים נפרדים כברירת מחדל.
- רשומות חדשות נגזרות ממדיניות deck/source_directory ומהסצנות המאושרות; base scene ו־renderer נבדקים מול רשימה נתמכת.
- existing_target מפורש נפתר דרך קורא הקטלוג הקיים; source, class וזהות הסצנה נשמרים. המקור נבדק באמצעות AST ללא הפעלה של קוד הפרויקט בשלב התכנון.
- נתיבים נפתרים בתוך הפרויקט; private directories, escapes ו־junction/symlink שיוצאים מהפרויקט נדחים. שמות שמייצרים התנגשות case-insensitive נדחים.
- קובץ קיים שלא נבחר כיעד קיים אינו נדרס. קובץ קיים ורשומת catalog שלא משתנים נשמרים ברמת bytes. כשנוספות רשומות, ה־catalog נכתב ב־YAML מסודר מחדש ולכן formatting/comments עלולים להשתנות; כל התוכן המוצע וה־checksum כלולים בתוכנית לסקירה.
- מקור משותף בין existing targets נשמר ומסומן במפורש ב־coupled_groups. אין יצירת משימות Creator עצמאיות לאותו קובץ בשלב זה; תזמון קבוצה כזו דורש טיפול מפורש בשלב 6.

## מימוש עמיד ופעולות שחזור

לפני כתיבה נשמר effect מסוג register-scenes עם תוכנית ה־bytes המאושרת. משתמשים בנעילת project ובנעילת ownership הקיימות; כל קובץ נבדק מול base או result צפוי לפני התחלת mutation. בעלות על targets נשמרת לפני פרסום הקבצים, כך שניתן לזהות גם רישום חלקי.

מקורות חדשים מפורסמים באמצעות hard link של קובץ זמני שנכתב ונעשה לו fsync באותה תיקייה. הפרסום בלעדי ואינו מחליף מקור חיצוני שהופיע בינתיים. catalog קיים מפורסם עם החלפה אטומית לאחר בדיקת base. אין transaction יחיד לכמה קבצים, ואין טענה להגנה מלאה מפני עורך חיצוני שאינו מכבד נעילות.

קריסה משאירה pending effect. `recover-effect` מבצע reconciliation מול before/after checksums וממשיך את אותו אפקט; אין רינדור או invocation של מודל. bytes אחרים גורמים effect_uncertain ונשמרים ללא דריסה. אי אפשר לבצע abandon-effect לרישום חלקי ולבטל בשקט את הבעלות או למחוק קבצים; יש לשחזר או לתקן במפורש את המצב המדווח.

לאחר אימות הקבצים נוצרים scene_task/2 עם design ref, registration effect ID, baseline checksum, target/path/class ו־continuity dependencies מדויקים. פרסום orphan לפני קריסת metadata מנוצל מחדש לאחר בדיקת payload/dependencies, במקום יצירת revision כפול. בסיום נבדקים גם catalog checksum ומהדורה מעודכנת לפני commit של מצב הרישום.

ה־mapping נשמר ב־state וב־edition selection; גרף ההשפעה מוסיף מקורות מוחשיים ותלויות של קבצים משותפים. ownership/delivery guards ומסלול release-management כוללים גם targets שהתגלו אחרי project artifact הראשוני, בלי לשכתב אותו. אירועי registration.planned ו־scenes.registered שומרים plan ומיפוי; refs נגזרים מצורפים לאיסוף המורשה הקיים כאשר יש permit תקף. מחקר נשאר opt-in; אין כאן הפעלת איסוף על שיחת המשתמש.

## גבול השלב

בסיום מתקבלים resolved scene specs ו־status מסוג await-creator-integration. **לא נוצרו Creator tasks ולא הופעל קוד Creator.** stage 6 יחבר הקשר סצנה, ביצוע ותיקונים. rollback של workflows במסלול ההתמחות עדיין חסום במפורש עד שחיבור ההפקה והשחזור יתמוך בו; מסלול legacy נשאר ללא שינוי זה.

הפעלת רישום בסביבה ללא hard-link capability מחזירה כשל מתועד; אין fallback לכתיבה העלולה לדרוס קובץ. בדיקות Windows של symlink תלויות בהרשאת המערכת, ומקרה שאינו יכול לרוץ מסומן skipped ולא passed.

## בדיקות

הרגרסיה המשולבת: **148 passed**, 228.80 שניות ואזהרת audioop deprecation אחת. היא כוללת בקר, מחקר, Director/Designer, חוזים, בדיקות רישום ראשונות והתקנת wheel. בדיקת catalog אמיתית על שני baselines חדשים עברה, ללא render.

הרצה ממוקדת סופית: **16 passed / 1 skipped**, 32.59 שניות. הדילוג הוא הרשאת symlink חסרה. ההרצה כוללת גם CLI ומקור קוד משותף. קבוצות הבדיקות חופפות לרגרסיה ואינן מצטרפות למספר בדיקות ייחודי אחד.

לאחר הוספת אבחון קטלוג YAML פגום וחיזוק בדיקת נתיבים, עברו 5 בדיקות אימות ממוקדות נוספות בהרצה נפרדת (ארבע מהן חוזרות על בדיקות נתיב). קומפילציה ו־`git diff --check` עברו גם לאחר התיקונים האלה.

בדיקות הרישום הראשונות ב־sandbox הסתיימו ב־8 passed / 3 failed עקב Access denied בפרסום hard links. לאחר בקשת הרשאה, אותן בדיקות עברו מחוץ ל־sandbox. בדיקת קומפילציה מוקדמת גילתה handler שהוכנס בטעות מחוץ ללולאת effects; מיקומו תוקן לפני הרצת הבדיקות התקינה. שני assertions של שלב 4 עודכנו מה־placeholder הישן await-scene-registration לפעולה הזמינה כעת plan-registration; יתר דרישות האישורים נשמרו.

ראיות מקומיות: `.manim-studio/specialization-baseline/stage5-regression.xml`, `stage5-registration.xml` ו־`stage5-registration-final.xml`. לא הופעל מודל אמיתי, לא בוצע פיילוט ולא נבדקה איכות חזותית/RTL ברינדור. שלב 6 לא התחיל.
