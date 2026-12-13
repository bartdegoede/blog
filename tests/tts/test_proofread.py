from tts.proofread import differences


def _words(text):
    """[[original, spoken]] with nothing respelled."""
    return [[w, w] for w in text.split()]


def test_same_words_written_differently_are_not_reported():
    words = [["MLX,", "M L X,"], ["0.6B", "zero point six B"], ["Toolshed", "Toolshed"],
             ["won't", "won't"], ["90%", "90 percent"], ["##", "##"], ["2,500", "2,500"]]
    assert differences(words, "MLX 0.6B tool shed won’t 90% 2500") == []


def test_reports_extra_missing_and_different_words():
    words = _words("to the new command. Secrets go in the big keychain")
    heard = "To the new command. Hash secrets go in the key lane."
    assert differences(words, heard) == [
        (4, "", "hash"),
        (8, "big keychain", "key lane"),
    ]


def test_reports_a_dropped_ending():
    assert differences(_words("one two three"), "one two") == [(2, "three", "")]


def test_shows_the_script_as_written_in_the_post():
    assert differences([["use", "use"], ["yaml", "yammel"]], "use camel") == [(1, "yaml", "camel")]


def test_hearing_the_posts_own_spelling_is_right():
    assert differences([["no", "no"], ["PyTorch,", "pie torch,"]], "No PyTorch") == []


def test_symbols_and_file_names_read_aloud_are_right():
    words = [["-1", "-1"], ["recall@3", "recall@3"], ["vs", "vs"],
             ["index.json", "index.Jason"], ["run.py", "run dot pie"]]
    assert differences(words, "minus 1 recall at 3 versus index dot JSON run.py") == []


def test_british_spelling_is_right():
    words = _words("summarises the favourite colour, optimise labelled neighbour")
    assert differences(words, "summarizes the favorite color optimize labeled neighbor") == []
