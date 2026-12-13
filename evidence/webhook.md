# Callback
test_lost_reply_and_partial_file discards the first committed HTTP response in the ASGI transport. The real callback client retained the JSON on disk. Its second attempt returned duplicate and SQL contained one event. test_webhook_excel_recovery also verified 409, 422, temporary 503, stale and changed responses.
