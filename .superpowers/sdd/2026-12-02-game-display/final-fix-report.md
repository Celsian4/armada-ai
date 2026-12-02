# Final fix report
1. RulesetError: __main__ catches it (clean one-line error, exit 2); server /api/new and /api/load map it to 400; /api/load validates seat names (400). Tests: test_load_rejects_unknown_seat_and_bad_ruleset, test_main_unknown_scenario_is_a_clean_error.
2. saveRecord revokes the object URL via setTimeout(..., 0).
3. server.py: POST needs Content-Type application/json (charset ok) else 415; Host must be 127.0.0.1:<port> or localhost:<port> else 403. Page already sends the JSON header. Tests: test_post_requires_json_content_type, test_post_accepts_json_with_charset, test_foreign_host_header_is_rejected, test_localhost_host_header_is_accepted; the bad-Content-Length test now sends the header.
4. README Save wording: whole timeline incl. steps after the cursor.
5. buildSeatPickers shows a status warning "seat 'x' isn't installed here; using human" and selects human.
6. renderDecision shows "Override: choose for the bot" (#override-note) when the deciding seat is not human.
7. moves.preview returns `differs` (pose comparison, same as scene trace); app.js uses r.differs. test_moves asserts it.
Tests: `.venv/bin/pytest` -> 573 passed, 8 skipped, 7 deselected; slow page tests -> 6 passed. CLI `--scenario nope` -> "armada.display: cannot read scenario: ..." rc=2.
