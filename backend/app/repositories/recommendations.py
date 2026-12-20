CACHE_HOURS = 24


def find_cached(cur, user_id: int, setup_id: int | None) -> dict | None:
    # `<=>` is MySQL's NULL-safe equals: NULL <=> NULL is true, so the same
    # query finds both the all-setups tip (setup_id NULL) and a setup's tip.
    cur.execute(
        """
        SELECT content, created_at FROM recommendations
        WHERE user_id = %s AND setup_id <=> %s
          AND created_at >= UTC_TIMESTAMP(3) - INTERVAL %s HOUR
        ORDER BY created_at DESC LIMIT 1
        """,
        (user_id, setup_id, CACHE_HOURS),
    )
    return cur.fetchone()


def save(cur, user_id: int, setup_id: int | None, content: str, model: str, period_days: int) -> None:
    cur.execute(
        "INSERT INTO recommendations (user_id, setup_id, period_days, content, model) VALUES (%s, %s, %s, %s, %s)",
        (user_id, setup_id, period_days, content, model),
    )
