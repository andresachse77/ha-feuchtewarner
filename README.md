# Feuchtewarner für Home Assistant

Raumklima-Wächter im Stil des alten Windows-„Feuchtewarners“: Taupunkt, absolute Feuchte innen und außen,
**Lüften ja/nein**, **Schimmelwarnung** und **Entfeuchter-Überwachung („Behälter voll?“)**.
Alles wird in der Home-Assistant-Oberfläche eingerichtet und gepflegt, YAML ist nicht nötig.

## Funktionen

- **Pro Raum** ein Gerät mit Taupunkt, absoluter Feuchte (g/m³), Wandfeuchte (Schimmelindikator) und Empfehlung.
- **Lüftungsempfehlung** über den Vergleich der absoluten Feuchte innen/außen. Die Hysterese verhindert Flattern.
  Die Stoßlüftdauer richtet sich nach der Außentemperatur.
- **Schimmelwarnung** über die geschätzte Feuchte an der kältesten Wandstelle (Prinzip wie der HA-„Mold Indicator“),
  kalibrierbar pro Raum.
- **Entfeuchter-Modus**: Für Räume, die nicht gelüftet, sondern entfeuchtet werden. Liegt die Feuchte länger als
  die eingestellte Zeit über dem Grenzwert, meldet der Feuchtewarner „Behälter voll?“. Das funktioniert auch,
  wenn das Gerät selbst nicht in HA eingebunden ist.
- **Push-Benachrichtigungen** (Companion-App o. ä.) mit Ruhezeit und Verzögerung. Bei Entwarnung wird die Nachricht
  vom Handy entfernt. Benachrichtigungen lassen sich gesamt und pro Raum abschalten.
- **Alexa-Ansage** (optional, über [Alexa Media Player](https://github.com/alandtse/alexa_media_player)):
  Der Echo im Raum sagt an, wenn gelüftet werden soll, bei Schimmelgefahr oder wenn der Entfeuchter-Behälter
  voll ist, z. B. „Adrian: Bitte lüften. Etwa 10 Minuten stoßlüften, Fenster ganz auf.“
  Es gibt keine Ansage in der Ruhezeit und keine, solange ein Fenster des Raums offen ist.
  Standardmäßig wird einmal pro Anlass angesagt, optional mit Wiederholung.
- **Automatisches Dashboard**: Neue Räume erscheinen von selbst.

## Installation

1. **Marketplace / HACS** → ⋮ → *Benutzerdefinierte Repositories* → URL dieses Repositories, Typ *Integration*.
2. „Feuchtewarner“ installieren und Home Assistant neu starten.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen → Feuchtewarner**: Außensensoren und Benachrichtigung wählen.
4. Auf der Integrationsseite **„Raum hinzufügen“**: Name, Temperatur- und Feuchtesensor sowie Modus (Lüften / Entfeuchter).

### Dashboard

*Einstellungen → Dashboards → Dashboard hinzufügen → Neu von Grund auf*, dann im Raw-Konfigurationseditor:

```yaml
strategy:
  type: custom:feuchtewarner
```

## Pflege

| Was | Wo |
|---|---|
| Raum hinzufügen | Geräte & Dienste → Feuchtewarner → *Raum hinzufügen* |
| Sensor tauschen, umbenennen, Modus ändern | beim Raum ⋮ → *Neu konfigurieren* |
| Raum entfernen | beim Raum ⋮ → *Löschen* |
| Raum vorübergehend abschalten | Gerät deaktivieren oder Benachrichtigung des Raums aus |
| Alexa-Ansage einrichten (Echos, Fenster) | beim Raum ⋮ → *Neu konfigurieren* |
| Alexa-Ansage vorübergehend aus | Schalter „Alexa-Ansage“ am Raum bzw. im Dashboard |
| Außensensor, Push-Ziele, Ruhezeit, Ansage-Wiederholung | Feuchtewarner → *Konfigurieren* |
| Zielwert, Mindestdifferenz, Kalibrierung, Grenzwert, Verzögerung | Regler am jeweiligen Gerät bzw. im Dashboard |

## Logik

| Status | Bedingung |
|---|---|
| Schimmelgefahr | Wandfeuchte ≥ 80 % |
| Lüften dringend | (rel. Feuchte ≥ Ziel + 10 oder Wandfeuchte ≥ 75 %) und außen trockener |
| Lüften empfohlen | (rel. Feuchte ≥ Ziel oder Wandfeuchte ≥ 70 %) und außen trockener |
| Nicht lüften | Lüftungsbedarf, aber außen nicht trockener → heizen/entfeuchten |
| Feuchte steigt | Entfeuchter-Raum: über Grenzwert, Verzögerung läuft noch |
| Behälter voll? | Entfeuchter-Raum: länger als die Verzögerung über dem Grenzwert |
| OK | kein Handlungsbedarf |

„Außen trockener“ heißt: Die absolute Feuchte ist außen um mindestens die *Mindestdifferenz* (Standard 1,0 g/m³)
niedriger. Die Empfehlung endet erst, wenn die Differenz unter die Hälfte davon fällt.

**Wand-Kalibrierung k:** `T_wand = T_außen + (T_innen − T_außen) / k`. Standard 1,2 (normal gedämmt).
1,4 entspricht dem Mindestwärmeschutz nach DIN 4108-2, Altbau-Außenwandecken liegen eher bei 1,4–2,0.
Genau bestimmen lässt sich k mit einem Oberflächenthermometer in der Außenwandecke:
`k = (T_innen − T_außen) / (T_wand − T_außen)`.

Formeln: Magnus (Sättigungsdampfdruck über Wasser), absolute Feuchte nach der Gasgleichung für Wasserdampf.
