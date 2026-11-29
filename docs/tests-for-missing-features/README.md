# Tests for code that is not in this repository

These tests came with the project, but they call modules or endpoints that were never in the upload
(for example `app.routers.interviews`, `app.routers.orgs`, `app.routers.socratic`, `app.services.billing`,
`app.services.throttle`). They could not run, so they were taken out of `backend/tests/`. Nothing was
thrown away: each file below is the original, saved as `.txt` so pytest does not collect it. If you find
the missing code, move the tests back.

Tests no longer run from their original file:

- `test_games.py`: `test_interview_flow`, `test_interview_improvement`, `test_offline_gap_interview`, `test_question_bank_runs_out`
- `test_learning_and_orgs.py`: `test_quiz_errors`, `test_scripted_lesson_edges`, `test_lesson_voice_follows_user_consent`, `test_repeated_trap_moves_on`, `test_advice_rules`, `test_example_and_offline_advice`, `test_module_limits`, `test_organisation_rules`, `test_billing_rules`, `test_stripe_check`, `test_lecturer_dashboard`, `test_lecturer_advice_wording`
- `test_participation.py`: `test_interview_answers_arriving_together_stay_in_order`
- `test_regressions.py`: `test_offline_rooms_never_reach_the_model`, `test_offline_games_never_reach_the_model`, `test_quiz_answers_count_only_while_shared`, `test_boss_turns_are_matched_by_player_id`, `test_an_interview_gap_is_limited`
- `test_throttle_and_detection.py`: `test_limiter_expires_old_failures_and_prunes`, `test_attempts_are_counted_before_any_lookup_and_refunded`, `test_wrong_codes_sent_all_at_once_are_still_limited`

The agent server's `mastra/test/tools.test.ts` and `app.test.ts` expected an `interviewer` agent and the tools
`startInterview`, `answerInterview` and `endInterview`, which are not in the upload either. Those expectations were
removed; the originals are saved here as `mastra-*.txt`.
