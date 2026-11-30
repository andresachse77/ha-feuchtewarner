"""Tests für den Feuchtewarner."""
from datetime import datetime, timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory

from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry, async_fire_time_changed, async_mock_service,
)

from custom_components.feuchtewarner import calc
from custom_components.feuchtewarner.const import DOMAIN

T = {"device_class": "temperature", "unit_of_measurement": "°C"}
H = {"device_class": "humidity", "unit_of_measurement": "%"}

OPTIONS = {
    "aussen_temperatur": "sensor.aussen_t", "aussen_luftfeuchte": "sensor.aussen_h",
    "benachrichtigen": ["mobile_app_test"], "ruhe_von": "22:00:00", "ruhe_bis": "07:00:00",
    "verzoegerung_min": 15,
}


def raum(name, slug, modus="lueften"):
    return ConfigSubentryData(
        data={"name": name, "temperatur": f"sensor.{slug}_t", "luftfeuchte": f"sensor.{slug}_h", "modus": modus},
        subentry_type="raum", title=name, unique_id=None)


def setze(hass, slug, t, h):
    hass.states.async_set(f"sensor.{slug}_t", str(t), T)
    hass.states.async_set(f"sensor.{slug}_h", str(h), H)


def eid(hass, platform, unique_id):
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, unique_id)


def sid_von(entry, titel):
    return next(s for s, sub in entry.subentries.items() if sub.title == titel)


@pytest.fixture
async def entry(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    freezer.move_to(dt_util.as_utc(datetime(2026, 11, 30, 12, 0, tzinfo=dt_util.get_default_time_zone())))
    setze(hass, "aussen", 2.6, 85)
    setze(hass, "bad", 24.1, 59)
    setze(hass, "dz", 19.2, 54)
    e = MockConfigEntry(domain=DOMAIN, title="Feuchtewarner", data={}, options=OPTIONS,
                        subentries_data=[raum("Bad", "bad"), raum("Dachzimmer", "dz", "entfeuchter")])
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done()
    return e


# ---------------- Rechenkern ----------------
def test_formeln():
    assert round(calc.taupunkt(20, 50), 1) == 9.3
    assert round(calc.abs_feuchte(20, 50), 1) == 8.6
    assert calc.wandtemp(21, 0, 1.4) == pytest.approx(15.0)


def test_hysterese():
    now = datetime(2026, 11, 30, 12)
    kw = dict(rh_in=62, ah_in=10.69, ah_out=9.98, t_out=15, wand=68, t_wand=18.6, ziel=60, dmin=1.0,
              modus="lueften", ueber_seit=None, grenzwert=60, verz_h=2, now=now)
    assert calc.bewerten(vorher=False, **kw).status == "nicht_lueften"
    assert calc.bewerten(vorher=True, **kw).status == "lueften_empfohlen"


# ---------------- Integration ----------------
async def test_entitaeten_und_werte(hass: HomeAssistant, entry):
    bad = sid_von(entry, "Bad")
    st = hass.states.get(eid(hass, "sensor", f"{bad}_empfehlung"))
    assert st.state == "lueften_empfohlen"
    assert "trockener" in st.attributes["hinweis"]
    assert float(hass.states.get(eid(hass, "sensor", f"{bad}_taupunkt")).state) == pytest.approx(15.6, abs=0.1)
    assert hass.states.get(eid(hass, "sensor", f"{entry.entry_id}_aussen_taupunkt")) is not None
    dz = sid_von(entry, "Dachzimmer")
    assert hass.states.get(eid(hass, "sensor", f"{dz}_empfehlung")).state == "ok"
    assert eid(hass, "number", f"{dz}_grenzwert") is not None
    assert eid(hass, "number", f"{bad}_grenzwert") is None
    # Geräte je Raum
    devs = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert {d.name for d in devs} == {"Feuchtewarner", "Bad", "Dachzimmer"}


async def test_sensor_aenderung_und_ausfall(hass: HomeAssistant, entry):
    bad = sid_von(entry, "Bad")
    e = eid(hass, "sensor", f"{bad}_empfehlung")
    setze(hass, "bad", 21, 40)
    await hass.async_block_till_done()
    assert hass.states.get(e).state == "ok"
    hass.states.async_set("sensor.bad_h", "unavailable", H)
    await hass.async_block_till_done()
    assert hass.states.get(e).state == "unavailable"


async def test_regler_wirkt(hass: HomeAssistant, entry):
    bad = sid_von(entry, "Bad")
    await hass.services.async_call("number", "set_value", {
        "entity_id": eid(hass, "number", f"{bad}_kalibrierung"), "value": 1.6}, blocking=True)
    await hass.async_block_till_done()
    st = hass.states.get(eid(hass, "sensor", f"{bad}_empfehlung"))
    assert st.state == "schimmelgefahr"


async def test_behaelter_voll_und_benachrichtigung(hass: HomeAssistant, entry, freezer):
    calls = async_mock_service(hass, "notify", "mobile_app_test")
    dz = sid_von(entry, "Dachzimmer")
    e = eid(hass, "sensor", f"{dz}_empfehlung")
    setze(hass, "dz", 19.2, 63)
    await hass.async_block_till_done()
    assert hass.states.get(e).state == "feuchte_steigt"
    freezer.tick(timedelta(hours=2, minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(e).state == "behaelter_voll"
    assert hass.states.get(eid(hass, "binary_sensor", f"{dz}_warnung")).state == "on"
    voll = [c for c in calls if "Behälter" in c.data.get("title", "")]
    assert len(voll) == 1 and voll[0].data["data"]["tag"] == f"feuchtewarner_{dz}"
    # Behälter geleert -> Feuchte fällt -> Entwarnung räumt die Nachricht ab
    setze(hass, "dz", 19.2, 52)
    await hass.async_block_till_done()
    assert hass.states.get(e).state == "ok"
    assert calls[-1].data["message"] == "clear_notification"


async def test_ruhezeit_holt_nach(hass: HomeAssistant, entry, freezer):
    calls = async_mock_service(hass, "notify", "mobile_app_test")
    freezer.move_to(dt_util.as_utc(datetime(2026, 11, 30, 23, 0, tzinfo=dt_util.get_default_time_zone())))
    setze(hass, "dz", 19.2, 63)
    await hass.async_block_till_done()
    freezer.tick(timedelta(hours=3))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert not calls  # 02:00 Uhr: Ruhezeit
    freezer.move_to(dt_util.as_utc(datetime(2026, 12, 1, 7, 1, tzinfo=dt_util.get_default_time_zone())))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls) == 1


async def test_raum_benachrichtigung_aus(hass: HomeAssistant, entry, freezer):
    calls = async_mock_service(hass, "notify", "mobile_app_test")
    dz = sid_von(entry, "Dachzimmer")
    await hass.services.async_call("switch", "turn_off", {
        "entity_id": eid(hass, "switch", f"{dz}_benachrichtigung")}, blocking=True)
    setze(hass, "dz", 19.2, 63)
    await hass.async_block_till_done()
    freezer.tick(timedelta(hours=3))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert not calls


# ---------------- Oberfläche (Flows) ----------------
async def test_hub_einrichten(hass: HomeAssistant):
    setze(hass, "aussen", 2.6, 85)
    res = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert res["type"] is FlowResultType.FORM
    res = await hass.config_entries.flow.async_configure(res["flow_id"], {
        "aussen_temperatur": "sensor.aussen_t", "aussen_luftfeuchte": "sensor.aussen_h"})
    assert res["type"] is FlowResultType.CREATE_ENTRY
    assert res["options"]["aussen_temperatur"] == "sensor.aussen_t"


async def test_raum_hinzufuegen_aendern_loeschen(hass: HomeAssistant, entry):
    setze(hass, "kueche", 22, 54)
    res = await hass.config_entries.subentries.async_init((entry.entry_id, "raum"), context={"source": "user"})
    assert res["type"] is FlowResultType.FORM
    res = await hass.config_entries.subentries.async_configure(res["flow_id"], {
        "name": "Küche", "temperatur": "sensor.kueche_t", "luftfeuchte": "sensor.kueche_h", "modus": "lueften"})
    assert res["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    kue = sid_von(entry, "Küche")
    assert hass.states.get(eid(hass, "sensor", f"{kue}_empfehlung")).state in ("ok", "lueften_empfohlen")

    # Sensor tauschen + Modus wechseln
    setze(hass, "neu", 20, 62)  # über Grenzwert 60 %, Wand noch < 80 %
    res = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "raum"), context={"source": "reconfigure", "subentry_id": kue})
    assert res["type"] is FlowResultType.FORM
    res = await hass.config_entries.subentries.async_configure(res["flow_id"], {
        "name": "Küche", "temperatur": "sensor.neu_t", "luftfeuchte": "sensor.neu_h", "modus": "entfeuchter"})
    assert res["type"] is FlowResultType.ABORT and res["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    st = hass.states.get(eid(hass, "sensor", f"{kue}_empfehlung"))
    assert st.attributes["quelle_luftfeuchte"] == "sensor.neu_h"
    assert st.state == "feuchte_steigt"
    assert eid(hass, "number", f"{kue}_grenzwert") is not None

    # zurück auf Lüften -> Entfeuchter-Regler verschwinden
    res = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "raum"), context={"source": "reconfigure", "subentry_id": kue})
    await hass.config_entries.subentries.async_configure(res["flow_id"], {
        "name": "Küche", "temperatur": "sensor.neu_t", "luftfeuchte": "sensor.neu_h", "modus": "lueften"})
    await hass.async_block_till_done()
    assert eid(hass, "number", f"{kue}_grenzwert") is None

    # löschen
    assert hass.config_entries.async_remove_subentry(entry, kue)
    await hass.async_block_till_done()
    assert eid(hass, "sensor", f"{kue}_empfehlung") is None


async def test_optionen_aendern(hass: HomeAssistant, entry):
    setze(hass, "wetter", 10, 50)
    res = await hass.config_entries.options.async_init(entry.entry_id)
    res = await hass.config_entries.options.async_configure(res["flow_id"], {
        **OPTIONS, "aussen_temperatur": "sensor.wetter_t", "aussen_luftfeuchte": "sensor.wetter_h"})
    assert res["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    st = hass.states.get(eid(hass, "sensor", f"{entry.entry_id}_aussen_taupunkt"))
    assert st.attributes["quelle_temperatur"] == "sensor.wetter_t"


# ---------------- Alexa-Ansage ----------------
async def _ansage_entry(hass, freezer, caplog, stunde=12):
    freezer.move_to(dt_util.as_utc(datetime(2026, 11, 30, stunde, 0, tzinfo=dt_util.get_default_time_zone())))
    setze(hass, "aussen", 2.6, 85)
    setze(hass, "az", 23.5, 58)  # Wand ~72 % -> Lüften empfohlen
    hass.states.async_set("binary_sensor.az_fenster", "off", {"device_class": "window"})
    sub = ConfigSubentryData(
        data={"name": "Arbeitszimmer", "temperatur": "sensor.az_t", "luftfeuchte": "sensor.az_h",
              "modus": "lueften", "ansage_geraete": ["media_player.echo_az"],
              "fenster": ["binary_sensor.az_fenster"]},
        subentry_type="raum", title="Arbeitszimmer", unique_id=None)
    e = MockConfigEntry(domain=DOMAIN, title="Feuchtewarner", data={}, options=OPTIONS, subentries_data=[sub])
    e.add_to_hass(hass)
    ok = await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done()
    assert ok, f"Setup fehlgeschlagen: {e.state} {e.reason} | {caplog.text[-1500:]}"
    return e


async def _minuten(hass, freezer, m):
    freezer.tick(timedelta(minutes=m))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_ansage_nach_verzoegerung_einmal(hass: HomeAssistant, freezer, caplog):
    alexa = async_mock_service(hass, "notify", "alexa_media")
    e = await _ansage_entry(hass, freezer, caplog)
    sid = sid_von(e, "Arbeitszimmer")
    assert hass.states.get(eid(hass, "sensor", f"{sid}_empfehlung")).state == "lueften_empfohlen"
    assert eid(hass, "switch", f"{sid}_ansage") is not None
    await _minuten(hass, freezer, 10)
    assert not alexa  # Verzögerung 15 min läuft noch
    await _minuten(hass, freezer, 6)
    assert len(alexa) == 1
    assert alexa[0].data["target"] == ["media_player.echo_az"]
    assert alexa[0].data["data"]["type"] == "announce"
    assert alexa[0].data["message"].startswith("Arbeitszimmer: Bitte lüften")
    await _minuten(hass, freezer, 60)
    assert len(alexa) == 1  # ohne Wiederholung nur einmal
    # Eskalation auf "dringend" -> neue Ansage
    setze(hass, "az", 23.5, 64)  # Wand ~79 % -> dringend
    await hass.async_block_till_done()
    await _minuten(hass, freezer, 1)
    assert len(alexa) == 2 and "sehr feucht" in alexa[1].data["message"]


async def test_ansage_nicht_bei_offenem_fenster_und_schalter(hass: HomeAssistant, freezer, caplog):
    alexa = async_mock_service(hass, "notify", "alexa_media")
    e = await _ansage_entry(hass, freezer, caplog)
    sid = sid_von(e, "Arbeitszimmer")
    hass.states.async_set("binary_sensor.az_fenster", "on", {"device_class": "window"})
    await _minuten(hass, freezer, 20)
    assert not alexa  # Fenster offen
    hass.states.async_set("binary_sensor.az_fenster", "off", {"device_class": "window"})
    await hass.services.async_call("switch", "turn_off", {"entity_id": eid(hass, "switch", f"{sid}_ansage")},
                                   blocking=True)
    await _minuten(hass, freezer, 5)
    assert not alexa  # Ansage abgeschaltet
    await hass.services.async_call("switch", "turn_on", {"entity_id": eid(hass, "switch", f"{sid}_ansage")},
                                   blocking=True)
    await hass.async_block_till_done()
    assert len(alexa) == 1


async def test_ansage_ruhezeit(hass: HomeAssistant, freezer, caplog):
    alexa = async_mock_service(hass, "notify", "alexa_media")
    await _ansage_entry(hass, freezer, caplog, stunde=23)
    await _minuten(hass, freezer, 60)
    assert not alexa


async def test_ansage_entfernen_per_bearbeiten(hass: HomeAssistant, freezer, caplog):
    e = await _ansage_entry(hass, freezer, caplog)
    sid = sid_von(e, "Arbeitszimmer")
    res = await hass.config_entries.subentries.async_init(
        (e.entry_id, "raum"), context={"source": "reconfigure", "subentry_id": sid})
    await hass.config_entries.subentries.async_configure(res["flow_id"], {
        "name": "Arbeitszimmer", "temperatur": "sensor.az_t", "luftfeuchte": "sensor.az_h", "modus": "lueften"})
    await hass.async_block_till_done()
    assert eid(hass, "switch", f"{sid}_ansage") is None
