from datetime import date

import pytest
from fastapi.testclient import TestClient

import bot
import health
import storage

TODAY = date.today().isoformat()


@pytest.fixture(autouse=True)
def separate_files(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "FOLDER", tmp_path)
    bot.codes.clear()


def test_sync():
    client = TestClient(bot.app)
    url = "/api/health/sync"
    headers = {"X-Sync-Code": bot.answer(1, "/sync")[0][0]}
    body = {"date": TODAY, "steps": "4 251", "energy": 0}
    assert client.post(url, json=body).status_code == 401
    assert client.post(url, json={}, headers=headers).status_code == 422
    assert client.post(url, json=body, headers=headers).status_code == 200
    assert client.post(url, json=body, headers=headers).status_code == 401
    assert "4251" in bot.answer(1, "Сегодня")[0][0]
    assert "4251" not in bot.answer(2, "Сегодня")[0][0]


@pytest.mark.parametrize("text", ["/stats завтра", "/goal steps -1",
                                  "/diary 2026-02-30", "/food яблоко -10",
                                  "шаги: 2.5", "шаги: -1", "энергия: nan"])
def test_errors(text):
    with pytest.raises(ValueError):
        bot.answer(1, text)


def test_statistics():
    day = health.period(["вчера"])[0].isoformat()
    data = storage.load(1)
    health.record(data, day, {"steps": 500, "distance": 1})
    health.record(data, day, {"steps": 100})
    health.record(data, TODAY, {"steps": 200})
    assert "50%" in health.goals(data, ["steps", "400"])
    text = health.report(data, [day, TODAY])
    assert "среднее 150.00" in text and "среднее 1.00" in text
    assert day in health.report(data, ["вчера"], history=True)


def test_food():
    bot.answer(1, "/food яблоко 150", "photo_id")
    bot.answer(1, "/food суп")
    diary = bot.answer(1, "Дневник")
    assert diary[0][1] == "photo_id"
    assert "1 из 2" in diary[-1][0] and "78 ккал" in diary[-1][0]
    bot.answer(1, "/delete YES")
    assert storage.load(1)["food"] == []


def test_bad_file(tmp_path):
    (tmp_path / "1.json").write_text("{}", encoding="utf-8")
    with pytest.raises(OSError):
        storage.load(1)
