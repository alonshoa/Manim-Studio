# מסירת שלב 4 — Designer דידקטי וחזותי

מימוש שלב 4 על בסיס הדיזיין שאושר בשיחה. ה־Designer מחובר לבקר הקיים בשתי משימות בעלות threads נפרדים. לא נוספו runner, סוכן Reviewer או מערכת אישורים מקבילה.

## זרימת העבודה

לאחר אישור Intent, פרויקט lesson עובר ל־designer/didactic. ה־skill הדידקטי וה־brief מוזרקים לתכנון בעיה מניעה, מסלול תלמיד, רצף סיבתי, תפיסות שגויות, העברה והערכה. החוזה בודק IDs, קישורים, חמישה תנאי READY ומיפוי למטרות Intent המאושר. אין להסיק מכך בדיקת איכות הוראה עצמאית: הראיות והתוכן הם דיווח המודל, ובדיקות השירות מאמתות מבנה ועקביות מוגדרים.

- NOT_READY נשמר כטיוטה וניתן לתיקון, אך אינו ניתן לאישור ואינו פותח משימה חזותית.
- ב־Guided נדרש אישור מפורש של תוכנית READY, כחלק משער הנרטיב.
- ב־Flexible תוכנית READY ללא שאלות חוסמות מתקבלת בשער האיכות ופותחת visual בלי אישור משתמש חדש.
- קבלת השער נרשמת כ־`didactic.accepted`, actor=orchestrator, ו־quality receipt עם ref/dependencies/task/proof מדויקים. היא אינה רשומת actor=user ברשימת approvals. ב־Guided נשמר בנוסף האישור האנושי בפועל.
- שינוי מ־Flexible ל־Guided מחזיר תוכנית שהתקבלה אוטומטית לסקירת משתמש, ומבטל את ההמשך התלוי בה עד לאישור; אין אישור בדיעבד מכוח החלפת מצב.

פרויקטי demo ו־creative עוברים ישירות ל־visual, בלי תבנית שיעור מלאה. העיצוב חייב לנמק את הפטור הדידקטי. ב־lesson חייבים לצרוך את ה־ref המדויק של התוכנית שהתקבלה; receipt חסר/משובש, תוכנית NOT_READY או ref שגוי חוסמים את ההמשך.

## עיצוב חזותי ו־walkthrough

משימת visual מקבלת project, Intent מאושר ותוכנית דידקטית רלוונטית, בלי שיחת התכנון או הצעה מקומית של המשימה הקודמת. skill scene-planner המותאם ותמצית gates מוזרקים לפי פרופיל הפרויקט.

Design/2 כולל narrative, shared style, סצנות לוגיות, beats, timing/checkpoints, טקסט/קריינות, דרישות RTL ומתמטיקה, continuity, acceptance checks ו־walkthrough של מה רואים, עושים ולומדים. הקבלה בודקת כיסוי של כל יעדי Intent, stage IDs מוכרים, walkthrough שמצביע לסצנות/beats קיימים ותלויות ללא מעגלים. שינוי audience/goals מחייב escalation ולא שינוי upstream בקוד.

ה־Design נשמר עם style כ־artifacts ממוספרים. נדרש אישור משתמש לפני מעבר להפקה גם ב־Flexible. הגרף והמהדורות יכולים לתאר כמה סצנות ללא source_path, target או class רשומים. היעדר source_path אינו יוצר תלות שגויה בין כל הסצנות. נכסים שהסצנות הלוגיות צורכות נבדקים ונשמרים במהדורה.

**גבול שלב 4:** אחרי אישור Design מוצג `await-scene-registration`. לא נוצרים scene_task פתורים, קובצי Python, קטלוג או Creator tasks. רישום/materialization יבוצע בשלב 5. rollback של מהדורה לוגית ללא משימות הפקה חסום במפורש; אפשר להשתמש בלולאת Intent/Design revision. אין fallback למסלול הישן.

## תיקונים והתאוששות

- תיקון מקומי של didactic או visual מחדש את thread אותה משימה כאשר dependencies ומדיניות תואמים.
- תיקון visual משמר את התוכנית הדידקטית המקובעת ואת receipt הקבלה שלה.
- תיקון didactic פוסל downstream ופותח משימת visual חדשה לאחר קבלת הגרסה החדשה; הגרסאות הישנות נשמרות.
- בקשת הקשר עוברת דרך WAITING_CONTEXT/supply-context, לרבות restart. פלט מעורב נשאר אסור לפי חוזי שלב 2.
- needs_revision נשאר במנגנון cases/routing הקיים; מודל אינו מאשר לעצמו שינוי Intent או impact plan.
- snapshots קיימים ו־bindings היסטוריים לא מוסבים. שדה quality_acceptances נוסף באופן תואם ל־snapshot/3, ונשמר גם בבחירת המהדורה.

## קבצים עיקריים

controller.py מחבר phases, שערים, אישורים, תיקונים וגבול registration. artifacts.py מרחיב ApprovalView לאימות קבלת תוכנית דידקטית בנפרד מאישור אנושי. store.py תומך בנתוני הקבלה. dependencies.py תומך בגרף לוגי לצד הגרף הישן. revisions.py שומר קבלת איכות ונכסי סצנות לוגיות ומונע rollback לא נתמך. עזרת CLI מתארת כעת תמיכה ב־Intent וב־logical Design.

## בדיקות וראיות

43 בדיקות ממוקדות עברו: Designer, Director וחוזי ההתמחות. הבדיקות מכסות את שני מצבי העבודה, NOT_READY ותיקונו, בדיקת receipt, כיסוי יעדים, כמה סצנות לוגיות, walkthrough, scope guard, שינוי מצב, thread resume ופסילת downstream אחרי תיקון דידקטי. תשובות הסוכנים הן fixtures דטרמיניסטיים, לא ראיות לאיכות תוכן של מודל אמיתי.

בהרצה הסופית של Designer עברו **13 בדיקות** ב־13.39 שניות, כולל בדיקת escalation ל־Intent ללא שינוי האישור המקורי וחסימת rollback שאינו נתמך עדיין. קומפילציית Python, קישורי התיעוד ו־`git diff --check` עברו.

רגרסיית הבקר/מחקר/חוזים/התקנת wheel הסתיימה ב־**132 passed**, 206.06 שניות ואזהרת audioop deprecation אחת. היא כוללת את 8 מקרי Designer שהיו קיימים בעת איסוף הבדיקות; הבדיקות הממוקדות וההרצה הסופית של Designer מרחיבות חלק מהם ואינן קבוצות זרות שיש לחבר לסכום אחד. דוחות JUnit מקומיים: `.manim-studio/specialization-baseline/stage4-focused.xml`, `stage4-designer.xml` ו־`stage4-regression.xml`.

לא הופעל מודל אמיתי, לא בוצע render או פיילוט משתמש ולא הופעל מחקר עבור השיחה הזו. אימות חזותי של RTL ומתמטיקה ואיכות דידקטית בפועל נשאר לפיילוט המורשה. שלב 5 לא התחיל.
