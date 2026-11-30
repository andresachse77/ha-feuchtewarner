// Feuchtewarner – Dashboard-Strategie.
// Dashboard anlegen mit:  strategy: { type: custom:feuchtewarner }
// Das Dashboard baut sich bei jedem Öffnen aus den angelegten Räumen neu auf.

const ALERT = {
  ok: "success", lueften_empfohlen: "info", lueften_dringend: "warning", nicht_lueften: "warning",
  feuchte_steigt: "warning", schimmelgefahr: "error", behaelter_voll: "error",
};
const ALERT_JINJA = JSON.stringify(ALERT);

const alertBox = (e, titel) =>
  `{% set e = '${e}' %}{% if states(e) in ['unknown','unavailable'] %}` +
  `<ha-alert alert-type="info" title="${titel ? titel + ": " : ""}keine Daten">Sensoren prüfen.</ha-alert>` +
  `{% else %}<ha-alert alert-type="{{ ${ALERT_JINJA}.get(states(e), 'info') }}" ` +
  `title="${titel ? titel + ": " : ""}{{ state_translated(e) }}">{{ state_attr(e, 'hinweis') }}</ha-alert>{% endif %}`;

const tile = (entity, name, extra = {}) => ({ type: "tile", entity, name, ...extra });
const full = { grid_options: { columns: "full" } };

class FeuchtewarnerStrategy extends HTMLElement {
  static async generate(config, hass) {
    const geraete = {};
    for (const ent of Object.values(hass.entities)) {
      if (ent.platform !== "feuchtewarner" || !ent.device_id) continue;
      (geraete[ent.device_id] ??= {})[ent.translation_key] = ent.entity_id;
    }
    const name = (id) => hass.devices[id]?.name_by_user || hass.devices[id]?.name || "?";
    const hubId = Object.keys(geraete).find((id) => geraete[id].aussen_taupunkt);
    const hub = hubId ? geraete[hubId] : null;
    const raeume = Object.keys(geraete)
      .filter((id) => geraete[id].empfehlung)
      .sort((a, b) => name(a).localeCompare(name(b), "de"));

    if (!hub) {
      return { title: "Feuchtewarner", views: [{ title: "Feuchtewarner", cards: [{
        type: "markdown",
        content: "Der Feuchtewarner ist noch nicht eingerichtet: **Einstellungen → Geräte & Dienste → Integration hinzufügen → Feuchtewarner**.",
      }] }] };
    }

    const sections = [];
    // Übersicht
    sections.push({ type: "grid", cards: [
      { type: "heading", heading: "Übersicht", icon: "mdi:home-thermometer" },
      { type: "markdown", ...full, content: raeume.length
          ? raeume.map((id) => alertBox(geraete[id].empfehlung, name(id))).join("\n")
          : "Noch keine Räume. **Einstellungen → Geräte & Dienste → Feuchtewarner → Raum hinzufügen**." },
    ] });

    // Außen & Einstellungen
    const ha = hass.states[hub.aussen_taupunkt]?.attributes || {};
    sections.push({ type: "grid", cards: [
      { type: "heading", heading: "Außen", icon: "mdi:weather-partly-cloudy" },
      ...(ha.quelle_temperatur ? [tile(ha.quelle_temperatur, "Temperatur")] : []),
      ...(ha.quelle_luftfeuchte ? [tile(ha.quelle_luftfeuchte, "rel. Feuchte")] : []),
      tile(hub.aussen_taupunkt, "Taupunkt"),
      tile(hub.aussen_absolute_feuchte, "abs. Feuchte"),
      { type: "heading", heading: "Einstellungen", heading_style: "subtitle" },
      { type: "entities", ...full, entities: [hub.benachrichtigung, hub.ziel_rf, hub.min_differenz] },
      { type: "markdown", ...full,
        content: "[Räume & Sensoren verwalten](/config/integrations/integration/feuchtewarner)" },
    ] });

    // Ein Abschnitt je Raum
    for (const id of raeume) {
      const g = geraete[id];
      const a = hass.states[g.empfehlung]?.attributes || {};
      const entf = a.modus === "entfeuchter";
      const cards = [
        { type: "heading", heading: name(id), icon: entf ? "mdi:air-humidifier" : "mdi:window-open-variant" },
        { type: "markdown", ...full, content: alertBox(g.empfehlung) },
      ];
      if (a.quelle_temperatur) cards.push(tile(a.quelle_temperatur, "Temperatur"));
      if (a.quelle_luftfeuchte) cards.push(tile(a.quelle_luftfeuchte, "rel. Feuchte"));
      cards.push(tile(g.taupunkt, "Taupunkt"), tile(g.absolute_feuchte, "abs. Feuchte"));
      cards.push(tile(g.wandfeuchte, "Wandfeuchte · Wand °C", { state_content: ["state", "wandtemperatur"], ...full }));
      cards.push({
        type: "history-graph", hours_to_show: 48, ...full,
        entities: entf
          ? [{ entity: a.quelle_luftfeuchte, name: "rel. Feuchte" }]
          : [{ entity: g.absolute_feuchte, name: "innen" }, { entity: hub.aussen_absolute_feuchte, name: "außen" }],
      });
      cards.push({ type: "entities", ...full, state_color: true,
        entities: [g.benachrichtigung, g.ansage, g.kalibrierung, g.grenzwert, g.verzoegerung].filter(Boolean) });
      sections.push({ type: "grid", cards });
    }

    return {
      title: "Feuchtewarner",
      views: [{ title: "Feuchtewarner", path: "feuchte", icon: "mdi:water-percent-alert",
                type: "sections", max_columns: 4, sections }],
    };
  }
}

if (!customElements.get("ll-strategy-dashboard-feuchtewarner")) {
  customElements.define("ll-strategy-dashboard-feuchtewarner", FeuchtewarnerStrategy);
}
