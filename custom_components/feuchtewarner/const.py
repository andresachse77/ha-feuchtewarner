"""Konstanten für den Feuchtewarner."""

DOMAIN = "feuchtewarner"
VERSION = "1.1.0"

# Hub-Optionen
CONF_AUSSEN_TEMP = "aussen_temperatur"
CONF_AUSSEN_FEUCHTE = "aussen_luftfeuchte"
CONF_NOTIFY = "benachrichtigen"
CONF_RUHE_VON = "ruhe_von"
CONF_RUHE_BIS = "ruhe_bis"
CONF_VERZOEGERUNG = "verzoegerung_min"
CONF_WIEDERHOLEN = "ansage_wiederholen_min"

# Raum (Subentry)
SUBENTRY_RAUM = "raum"
CONF_NAME = "name"
CONF_TEMP = "temperatur"
CONF_FEUCHTE = "luftfeuchte"
CONF_MODUS = "modus"
CONF_ANSAGE = "ansage_geraete"   # Alexa-Echos (media_player) für Sprachansagen
CONF_FENSTER = "fenster"         # Fenster-/Türsensoren: offen = keine Ansage
MODUS_LUEFTEN = "lueften"
MODUS_ENTFEUCHTER = "entfeuchter"
MODI = [MODUS_LUEFTEN, MODUS_ENTFEUCHTER]

# Status der Empfehlung
ST_OK = "ok"
ST_EMPFOHLEN = "lueften_empfohlen"
ST_DRINGEND = "lueften_dringend"
ST_NICHT = "nicht_lueften"
ST_SCHIMMEL = "schimmelgefahr"
ST_STEIGT = "feuchte_steigt"
ST_VOLL = "behaelter_voll"
STATUS = [ST_OK, ST_EMPFOHLEN, ST_DRINGEND, ST_NICHT, ST_SCHIMMEL, ST_STEIGT, ST_VOLL]
ALARM = {ST_DRINGEND, ST_SCHIMMEL, ST_VOLL}
ANSAGE = {ST_EMPFOHLEN, ST_DRINGEND, ST_SCHIMMEL, ST_VOLL}
STATUS_TEXT = {
    ST_OK: "OK",
    ST_EMPFOHLEN: "Lüften empfohlen",
    ST_DRINGEND: "Lüften dringend",
    ST_NICHT: "Nicht lüften",
    ST_SCHIMMEL: "Schimmelgefahr",
    ST_STEIGT: "Feuchte steigt",
    ST_VOLL: "Behälter voll?",
}

# Standardwerte der Regler
STD_ZIEL_RF = 60.0
STD_MIN_DIFF = 1.0
STD_KALIBRIERUNG = 1.2
STD_GRENZWERT = 60.0
STD_VERZ_H = 2.0
STD_VERZ_MIN = 15
