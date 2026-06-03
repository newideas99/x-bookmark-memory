from x_bookmark_memory.vector_store import point_id_for_tweet


def test_point_id_for_tweet_is_stable_uuid() -> None:
    first = point_id_for_tweet("1346889436626259968")
    second = point_id_for_tweet("1346889436626259968")
    assert first == second
    assert len(first) == 36
