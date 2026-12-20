from app.errors import not_found

DEFAULT_TITLE = "New conversation"
HISTORY_MESSAGES = 20


def create(cur, user_id: int) -> dict:
    cur.execute("INSERT INTO assistant_conversations (user_id, title) VALUES (%s, %s)", (user_id, DEFAULT_TITLE))
    return get(cur, user_id, cur.lastrowid)


def get(cur, user_id: int, conversation_id: int) -> dict:
    cur.execute(
        "SELECT id, title, created_at, updated_at FROM assistant_conversations WHERE id = %s AND user_id = %s",
        (conversation_id, user_id),
    )
    row = cur.fetchone()
    if row is None:
        raise not_found("conversation")
    return row


def list_for_user(cur, user_id: int, limit: int = 50) -> list[dict]:
    cur.execute(
        "SELECT id, title, created_at, updated_at FROM assistant_conversations "
        "WHERE user_id = %s ORDER BY updated_at DESC, id DESC LIMIT %s",
        (user_id, limit),
    )
    return cur.fetchall()


def messages(cur, user_id: int, conversation_id: int) -> list[dict]:
    cur.execute(
        "SELECT id, role, content, created_at FROM assistant_messages "
        "WHERE conversation_id = %s AND user_id = %s ORDER BY id",
        (conversation_id, user_id),
    )
    return cur.fetchall()


def recent_history(cur, user_id: int, conversation_id: int) -> list[dict]:
    """The last HISTORY_MESSAGES messages, oldest first (the order the model reads)."""
    cur.execute(
        """
        SELECT role, content FROM (
          SELECT id, role, content FROM assistant_messages
          WHERE conversation_id = %s AND user_id = %s
          ORDER BY id DESC LIMIT %s
        ) recent ORDER BY id
        """,
        (conversation_id, user_id, HISTORY_MESSAGES),
    )
    return cur.fetchall()


def add_turn(cur, user_id: int, conversation_id: int, question: str, answer: str) -> list[dict]:
    """Saves the question and the answer together, in one transaction."""
    get(cur, user_id, conversation_id)  # still exists and is the user's
    cur.executemany(
        "INSERT INTO assistant_messages (conversation_id, user_id, role, content) VALUES (%s, %s, %s, %s)",
        [(conversation_id, user_id, "user", question), (conversation_id, user_id, "model", answer)],
    )
    title = " ".join(question.split())[:60] + ("…" if len(question) > 60 else "")
    cur.execute(
        """
        UPDATE assistant_conversations
        SET updated_at = UTC_TIMESTAMP(3), title = IF(title = %s, %s, title)
        WHERE id = %s AND user_id = %s
        """,
        (DEFAULT_TITLE, title, conversation_id, user_id),
    )
    cur.execute(
        "SELECT id, role, content, created_at FROM assistant_messages "
        "WHERE conversation_id = %s AND user_id = %s ORDER BY id DESC LIMIT 2",
        (conversation_id, user_id),
    )
    return list(reversed(cur.fetchall()))


def delete(cur, user_id: int, conversation_id: int) -> None:
    cur.execute("DELETE FROM assistant_conversations WHERE id = %s AND user_id = %s", (conversation_id, user_id))
    if cur.rowcount == 0:
        raise not_found("conversation")
