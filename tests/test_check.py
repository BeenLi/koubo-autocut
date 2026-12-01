from check import compare, norm


def test_norm():
    assert norm("Hello,") == "hello" and norm("that's") == "that's"


def test_compare():
    want = "I want to see the world".split()
    assert compare(want, "I want to see the world.".split()) == []
    assert compare(want, "I want to uh see the world".split()) == [("extra", "", "uh")]
    assert compare(want, "I want to see world".split()) == [("missing", "the", "")]
    assert compare(want, "I want to sea the world".split()) == [("differ", "see", "sea")]
