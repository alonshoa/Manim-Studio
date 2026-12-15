# דוח קבלה למימוש #41 ו־#43

תאריך: 15.12.2026. בראנץ׳: `codex/workflow-v2-contracts-controller`.

המימוש המשותף וההשלמות נשמרים מקומית. הפיילוט האמיתי ואישור המשתמש נשארים תנאי לסגירת שני ה־issues. לא הופעל מודל אמיתי, לא נטען שאיסוף השיחה הזו מאומת, ולא בוצעה דחיפה ל־GitHub.

## בסיס ותכולה

בסיס התכנון הוא `4368202`; לפני ההשלמה נשמרו manifest של HEAD, שינויי העבודה ו־hashes בתיקיית runtime המקומית `.manim-studio/completion-baseline`. בדיקות הבסיס החדשות היו 20 passed / 2 failed. שתי ההתנגשויות בארכוב תוקנו באמצעות הפרדה בין bytes משותפים ובין association של ref/edition/build/path. המחיקה המבוקשת של מסמך #43 הנפרד נשמרה.

נוספו מכנה requests עצמאי, reconciliation וכיסוי רב־ממדי; outbox חתום לפקודות ו־ack ללא איסוף תוכן עתידי; קיבוע גבולות pause/finish/disable; גרף dependency ו־packet consumption ממוספרים; אישורי reuse עם proof hash; הגנת נכסים/config ב־plan/rollback; וקבלת delivery שמאפשרת התאוששות מתוצר ידוע ללא רינדור חוזר.

## מפת קבלה

| דרישה | ראיה אוטומטית | מצב |
| --- | --- | --- |
| תיקון Production מקומי משמר סצנה אחרת ואת thread המשימה | `test_local_revision_preserves_other_scene_and_thread` — refs, קוד ומספר קריאות | עבר |
| שינוי Design משמר עבודה בלתי מושפעת | `test_design_change_reuses_unaffected_scene`; השוואת טביעות packet ב־`reuse_consumption` | עבר |
| Intent מחייב Design review; שינוי בפועל מרחיב plan | `test_intent_revision_blocks_delivery_and_requires_design`, `test_expanded_actual_impact_requires_another_plan` | עבר |
| עמימות, משוב היסטורי, scope ו־plan stale אינם אישור לשינוי | `test_ambiguity_stale_plan_and_blocking_feedback`; בדיקות generation/dependencies ב־`test_workflow_v2.py` | עבר במסלולים שנבדקו |
| shared/continuity/helper לא מאומת מרחיבים scope או חוסמים | `test_shared_dependencies_and_actual_diff`, `test_unknown_local_dependencies_require_checksum_confirmation` | עבר |
| consumption מתאר את מה שהוזרק, ואינו מקבל JSONPath חופשי | `test_packet_selectors_match_actual_payload_and_reject_spoofing` | עבר |
| restart/replay אינם יוצרים ניסיון נוסף | `test_restart_and_command_replay_do_not_duplicate_revision`, בדיקות lost handle/cancel/apply ב־`test_workflow_v2.py` | עבר |
| rollback משמר היסטוריה, משחזר קוד/נכסים וחוסם שינוי חיצוני | בדיקות rollback בשני קובצי הבדיקות המשותפים; `test_rollback_rejects_external_config_even_when_changed_before_plan` | עבר |
| מסירה מחייבת edition תקפה, catalog/source/preview תואמים | `test_managed_target_requires_explicit_context_and_release`, `test_corrupt_edition_and_changed_preview_are_rejected`, `test_delivery_effect_pins_edition_and_hashes_output` | עבר |
| קריסה אחרי delivery שהסתיים אינה גורמת לרינדור נוסף | `test_controller_recovers_completed_delivery_without_second_render` — רינדור אחד, restart ו־recover; בדיקת שינוי bytes בקבלה | עבר |
| ניסוי ללא איסוף אינו יוצר ledger | `test_research_off_creates_no_ledger` | עבר |
| ארכוב חוזר אינו מתנגש; purge אינו מתבטל ב־retry | בדיקת archive עצמאית הכוללת כמה editions; `test_purged_association_is_never_revived_by_retry` | עבר |
| run חסר לחלוטין אינו נעלם מהמכנה | `test_missing_run_is_in_denominator_and_metadata_replays`, `test_lost_dispatch_handle_remains_expected_after_error` | עבר |
| ריק אינו כיסוי מלא; מקור מפעיל ו־stream נשארים ממדים נפרדים | `test_empty_unknown_and_proven_not_started`, `test_stale_checkpoint_cannot_erase_terminal_usage_or_operator_gap` | עבר |
| usage כפול/conflicting נשאר מזוהה, וחסר אינו אפס | `test_usage_duplicates_conflicts_and_missing_stay_visible`; suite של runner usage | עבר |
| output כושל ו־stream נשמרים ללא hooks של המודל | `test_worker_observer_keeps_failed_output_without_hook` עם worker אמיתי ומודל fixture מקומי | עבר |
| pause/resume אינם מייבאים תשובה מאוחרת | `test_pause_does_not_backfill_content`, `test_run_crossing_collection_epoch_does_not_import_late_response` | עבר |
| payload חתום לפני הגבול ניתן למסירה מאוחרת; שינוי payload נדחה | `test_sealed_delivery_after_pause_is_exact_and_unsealed_content_is_rejected` | עבר |
| כשל seal אינו שומר פקודה; commit ללא sync ניתן ל־reconcile | `test_command_outbox_survives_crash_before_sync_and_rejects_failed_seal` — כשל אחסון, pause, integrity dispatch וללא קריאת מודל | עבר |
| JSON/CSV/export ניתנים ל־replay ושחזור עצמאי; metadata מסונן | בדיקות standalone ו־quality בשילוב suites של `test_research_export.py` ו־`test_research_integrity.py` | עבר |
| export מקובע, pins מונעים purge וקריסת publish מתאוששת | בדיקות cutoff/pins/mid-write/process-crash ב־`test_research_export.py` | עבר |
| שיחה אמיתית, threads אמיתיים, איכות/RTL/מתמטיקה ומשוב משתמש | הפיילוט המשותף `scripts/workflow_v2_pilot.py --joint` | ממתין לשיחה החדשה |

שמות הבדיקות מפנים אל `tests/test_workflow_revisions_research.py`, ‏`tests/test_workflow_completion.py` ואל suites התשתית שצוינו. זו מפת המסלולים שנבדקו, ולא טענה שכל שילוב אפשרי של קריסות נבחן.

## גרסאות וגבולות ההבטחה

- Workflow state הוא v2, עם גיבוי ל־v1 לפני שמירה ראשונה; assembly/graph הם v2, ו־consumption/reuse proof הם v1. נתונים היסטוריים אינם מקבלים בדיעבד ראיות הזרקה שלא נאספו.
- Research DB הוא v8; חבילת workflow היא export v2 עם aggregation v3. אימות קורא גם export v1 ו־aggregation v2.
- packet מסביר את הקלט שהוזרק. הוא אינו מוכיח בידוד filesystem. קוד מיובא/ישן ללא packet מטופל באמצעות גרף שמרני ומסומן כראיה declared.
- outbox משמר את ה־payload המדויק של פקודה לפני commit. seal שלא הגיע ל־commit אינו אירוע שהתרחש. איסוף מאוחר של stream או קובץ חי אינו מורשה מכוח permit ישן; ראיה שלא נחתמה נשארת gap גלוי.
- אין transaction משותף ל־SQLite ולקובץ workflow. הייצוא שומר generation, expected manifest, pending ו־watermarks כדי לתאר אי־התאמה; ZIP תקין אינו מעיד על כיסוי ניסוי מלא.
- קבלת delivery חסרה או תוצר שהשתנה נשארים uncertain. התאוששות אינה מחפשת build לפי דמיון או מפעילה render מחדש.

## תוצאות הרצה

הרצת הבקר והמחקר הראשונית לאחר התיקונים: **43 passed**. בדיקות ההשלמה וה־worker: **12 passed**. רגרסיה ממוקדת של lifecycle/integrity/export: **75 passed**. הרגרסיה המלאה האחרונה: **433 passed, ‏3 failed, ‏1 skipped**. לאחריה הורחבה התאוששות ה־outbox גם ל־binding שנסגר והוחלף, והורצו מחדש בדיקות ההשלמה, integrity ו־export: **49 passed**. קומפילציה נבדקה שוב לאחר התיקון הזה.

ברגרסיה המלאה הקודמת באותו תהליך עבודה התקבלו 428 passed / 4 failed / 1 skipped. שלושה כשלים תואמים לכשלי הבסיס: השוואת bytes של Creator עם CRLF מול LF, הרשאת symlink חסרה ב־Windows (`WinError 1314`), וסביבת Git שבה חסר `GIT_CONFIG_VALUE_0` אחרי שחזור environment בבדיקות. כשל רביעי בבדיקת worker החדשה נבע מאותה סביבת Git; הבדיקה בודדה את הגדרת Git של ה־probe הזמני ונבדקה מחדש בהצלחה. הציפיות התפקודיות לא הוחלשו.

קומפילציה, עזרת CLI/סקריפט, בניית docs strict ו־`git diff --check` עברו. כשלי הבסיס אינם מוצגים כהרצה ירוקה. אין להסיק מהתוצאות שהפיילוט בוצע או ששני ה־issues סגורים.

## ההפעלה שנותרה בשיחה החדשה

הבחירה הקיימת היא Flexible עם הסכמה למחקר. יש לאמת את השיחה החדשה כמקור בפועל, להגדיר model ותקציב, לבצע את לולאות התיקון וה־rollback, לקבל אישורי תוכן/סיום/ייצוא, ולסקור delivery ו־full research export יחד. אין צורך לבחור מחדש mode או לתת שוב אותה הסכמה; מקור האיסוף וה־readiness עדיין מחייבים אימות.
