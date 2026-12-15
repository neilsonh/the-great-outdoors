def status(conn):
    q = lambda sql, *a: conn.execute(sql, a).fetchall()
    print(
        "facilities by provider/tier:",
        [
            tuple(r)
            for r in q("SELECT provider_id, tier, COUNT(*) FROM facilities WHERE active=1 GROUP BY 1, 2 ORDER BY 1, 2")
        ],
    )
    print("places:", q("SELECT COUNT(*) FROM places")[0][0], " units:", q("SELECT COUNT(*) FROM units")[0][0])
    print("availability rows (current):", q("SELECT COUNT(*) FROM availability")[0][0])
    print("availability by status:", [tuple(r) for r in q("SELECT status, COUNT(*) FROM availability GROUP BY 1")])
    print("changes recorded:", q("SELECT COUNT(*) FROM changes")[0][0])
    print(
        "facility-months fetched:",
        q("SELECT COUNT(*) FROM fetch_plan WHERE last_fetched IS NOT NULL")[0][0],
        "of",
        q("SELECT COUNT(*) FROM fetch_plan")[0][0],
    )
    print("active watches:", q("SELECT COUNT(*) FROM watches WHERE active=1")[0][0])
    print("history facility-months:", q("SELECT COUNT(*) FROM history_monthly")[0][0])
    for r in q("SELECT * FROM crawl_runs ORDER BY id DESC LIMIT 8"):
        print(
            f"run {r['id']} {r['source']} {r['status']}: {r['started_at']} -> {r['finished_at'] or '…'}"
            f" req={r['requests']} same={r['unchanged']} nights={r['nights_seen']} changes={r['changes']}"
            f" err={r['errors']} {r['note'] or ''}"
        )
    for r in q("SELECT * FROM source_state WHERE failures > 0 OR paused_until IS NOT NULL"):
        print(
            f"source {r['source']}: failures={r['failures']} paused_until={r['paused_until']} {r['last_error'] or ''}"
        )
    return 0
