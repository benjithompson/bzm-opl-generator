import requests


def test_home():
    r = requests.get("https://blazedemo.com/", timeout=10)
    assert r.status_code == 200
    assert "Welcome to the Simple Travel Agency!" in r.text


def test_find_flights():
    r = requests.post("https://blazedemo.com/reserve.php",
                      data={"fromPort": "Paris", "toPort": "London"}, timeout=10)
    assert "Flights from Paris to London" in r.text
