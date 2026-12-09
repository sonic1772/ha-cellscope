/*
 * CellScope – Seitenleisten-Seite.
 *
 * Ein Web Component ohne Build-Schritt und ohne fremde Bibliotheken.
 * Die Seite liest nur: Sie holt alle Werte eines Akkus über den
 * WebSocket-Befehl "cellscope/battery" und zeichnet Zellkarte, Heatmap,
 * Verläufe und Ereignisliste. Farben kommen aus dem HA-Theme, damit die
 * Seite auch im dunklen Design lesbar bleibt.
 */

const REFRESH_MS = 30000;
const STORAGE_KEY = "cellscope-selected-battery";

const TEXT = {
  de: {
    choose: "Akku wählen",
    noBattery: "Noch kein Akku eingerichtet. Füge CellScope unter Einstellungen → Geräte & Dienste hinzu.",
    loadError: "Die Daten konnten nicht geladen werden.",
    cells: "Zellen",
    kpis: "Kennzahlen",
    soh: "SoH",
    sohNote: "Messung vom {date}",
    sohNone: "noch keine Messung",
    spread: "Zellabweichung",
    spreadNote: "jetzt, {min} bis {max} V",
    spreadNone: "keine aktuellen Werte",
    resistance: "Innenwiderstand",
    resistanceNote: "Akku gesamt, Median",
    resistanceNone: "noch keine Laststufe gemessen",
    balancing: "Balancing-Bedarf",
    balancingNote: "letzte Vollladung {mv} mV",
    balancingNone: "noch keine Vollladung",
    need: { none: "Kein", recommended: "Empfohlen", urgent: "Dringend" },
    worst: "Auffälligste Zelle",
    worstNone: "alle unauffällig",
    forecast: "Prognose 80 % SoH",
    forecastNote: "aus {n} Messungen",
    forecastNone: "zu wenig Messungen",
    fullTitle: "Vollladung sinnvoll",
    fullBlockedTitle: "Vollladung wäre sinnvoll",
    fullOkTitle: "Keine Vollladung nötig",
    fullSensorOn: "Sensor „Vollladung sinnvoll“ = an",
    fullSensorOff: "Sensor „Vollladung sinnvoll“ = aus",
    fullDue: "Die nächste ist spätestens am {date} sinnvoll.",
    fullLast: "Letzte Vollladung vor {days} Tagen.",
    reason: {
      never_full: "Es wurde noch keine Vollladung aufgezeichnet. Die erste liefert die Startwerte für Zellranking und Kapazität.",
      balancing: "Die Zellabweichung am oberen Knie war zuletzt {mv} mV. Eine Vollladung mit Balancing bringt die Zellen wieder zusammen.",
      interval: "Die letzte Vollladung ist {days} Tage her, Messwerte und Ladestandsanzeige veralten.",
      soc_drift: "Bei der letzten Vollladung lag die Ladestandsanzeige {pct} % daneben.",
    },
    blocked: { temperature: "Der Akku ist unter 5 °C, deshalb wird die Empfehlung zurückgehalten." },
    cellMap: "Zellkarte",
    cellHint: "Zelle antippen für Details",
    cell: "Zelle",
    status: { ok: "Unauffällig", watch: "Beobachten", conspicuous: "Auffällig", none: "Noch keine Bewertung" },
    cause: {
      none: "keine Ursache",
      imbalance: "Ungleichgewicht",
      capacity: "Kapazität schwach",
      undetermined: "Ursache noch offen",
    },
    trendLegend: "↑ ↓ → Trend Innenwiderstand über 30 Tage",
    voltage: "Spannung",
    deviation: "Abweichung",
    rankTop: "Rang oben",
    rankBottom: "Rang unten",
    selfDischarge: "Selbstentladung",
    perDay: "mV/Tag",
    explain: {
      none: "Noch keine Lade- oder Entladeereignisse für eine Bewertung.",
      ok: "Keine Auffälligkeiten an beiden Rändern.",
      capacity: "Läuft oben vor (Ø {top} mV) und fällt unten zuerst ab (Ø {bottom} mV). Das spricht für weniger Kapazität als die anderen Zellen.",
      imbalanceTop: "Läuft oben vor (Ø {top} mV), fällt beim Entladen aber nicht zuerst ab. Das spricht für einen verschobenen Ladestand, nicht für weniger Kapazität. Balancing hilft.",
      imbalanceBottom: "Fällt unten zuerst ab (Ø {bottom} mV), läuft oben aber nicht vor. Das spricht für einen verschobenen Ladestand. Balancing hilft.",
      undeterminedTop: "Läuft oben vor (Ø {top} mV). Für die Ursache fehlt noch eine Entladung bis zum unteren Knie.",
      undeterminedBottom: "Fällt unten zuerst ab (Ø {bottom} mV). Für die Ursache fehlt noch eine Vollladung.",
      mild: "Leichte Abweichung (Ø oben {top} mV, unten {bottom} mV), noch unter der Schwelle.",
    },
    heatmap: "Heatmap oberes Knie",
    heatmapSub: "Vorsprung jeder Zelle zum Mittel bei den letzten {n} Vollladungen",
    heatmapNone: "Noch keine Vollladung aufgezeichnet.",
    lags: "hängt nach",
    leads: "läuft vor",
    chartResistance: "Innenwiderstand Akku",
    chartResistanceSub: "{min} bis {max} mΩ, Median je Woche",
    chartSoh: "SoH",
    chartSohSub: "{min} % bis {max} %, je Kapazitätsmessung",
    chartSpread: "Zellabweichung am oberen Knie",
    chartSpreadSub: "mV bei jeder Vollladung",
    chartNone: "Noch zu wenig Messungen für einen Verlauf.",
    events: "Ereignisse",
    eventsNone: "Noch keine Ereignisse aufgezeichnet.",
    showAll: "Alle anzeigen",
    colTime: "Zeitpunkt",
    colEvent: "Ereignis",
    colCell: "Führende Zelle",
    colSpread: "Abweichung",
    colNote: "Hinweis",
    type: {
      upper_knee: "Vollladung",
      lower_knee: "Tiefe Entladung",
      load_step: "Laststufe",
      capacity: "Kapazitätsmessung",
      capacity_test: "Kapazitätstest",
    },
    noteSoc: "Ladestand sprang um {pct} %",
    noteLower: "unteres Knie erreicht",
    noteLoad: "Innenwiderstand gemessen, ΔI {a} A",
    noteCapacity: "{ah} Ah, SoH {soh} %",
    anomaly: "Anomalie-Erkennung",
    anomalySub: "lokal, vergleicht jede Zelle mit ihrem eigenen bisherigen Verhalten",
    anomalyLearning: "Lernt noch: {n} von {needed} Vollladungen gesammelt. Bis dahin gibt es keine Meldungen.",
    anomalyNormal: "Alle Zellen verhalten sich wie bisher.",
    anomalyFound: "{cell} {n}: {feature} {direction} als bisher (jetzt {recent}, bisher {baseline}, z = {z})",
    feature: { lead_top: "Vorsprung oben", lag_bottom: "Abstand unten", resistance: "Innenwiderstand im Vergleich", self_discharge: "Selbstentladung" },
    unit: { lead_top: " mV", lag_bottom: " mV", resistance: " × Median", self_discharge: " mV/Tag" },
    direction: { up: "höher", down: "niedriger" },
    anomalyBadge: "Anomalie",
    ai: "KI-Diagnose",
    aiOff: "nicht eingerichtet",
    aiOffText: "Eine KI kann aus den Kennzahlen dieser Seite eine kurze Diagnose in Worten schreiben. Wähle dazu in den Optionen des Akkus eine KI-Aufgabe, lokal (z. B. Ollama) oder in der Cloud. Sie entscheidet und schaltet nichts.",
    aiNone: "Noch keine Diagnose erstellt.",
    aiCreate: "Jetzt erstellen",
    aiRecreate: "Neu erstellen",
    aiRunning: "Diagnose wird erstellt …",
    aiRecommendation: "Empfehlung",
    aiCreated: "erstellt {time} mit {entity}",
    aiBasis: "Beruht auf {upper} Vollladungen, {lower} tiefen Entladungen, {ir} Widerstandsmessungen und {cap} Kapazitätsmessungen.",
    aiError: "Letzter Fehler: {error}",
    severity: { none: "Kein Befund", info: "Hinweis", warning: "Warnung", critical: "Kritisch" },
    updated: "Stand {time}",
  },
  en: {
    choose: "Choose battery",
    noBattery: "No battery set up yet. Add CellScope under Settings → Devices & services.",
    loadError: "Could not load the data.",
    cells: "cells",
    kpis: "Key figures",
    soh: "SoH",
    sohNote: "measured {date}",
    sohNone: "no measurement yet",
    spread: "Cell deviation",
    spreadNote: "now, {min} to {max} V",
    spreadNone: "no current values",
    resistance: "Internal resistance",
    resistanceNote: "whole pack, median",
    resistanceNone: "no load step measured yet",
    balancing: "Balancing need",
    balancingNote: "last full charge {mv} mV",
    balancingNone: "no full charge yet",
    need: { none: "None", recommended: "Recommended", urgent: "Urgent" },
    worst: "Most conspicuous cell",
    worstNone: "all inconspicuous",
    forecast: "Forecast 80 % SoH",
    forecastNote: "from {n} measurements",
    forecastNone: "not enough measurements",
    fullTitle: "Full charge recommended",
    fullBlockedTitle: "Full charge would help",
    fullOkTitle: "No full charge needed",
    fullSensorOn: "Sensor “Full charge recommended” = on",
    fullSensorOff: "Sensor “Full charge recommended” = off",
    fullDue: "The next one is useful by {date} at the latest.",
    fullLast: "Last full charge {days} days ago.",
    reason: {
      never_full: "No full charge has been recorded yet. The first one provides the baseline for cell ranking and capacity.",
      balancing: "The cell deviation at the upper knee was {mv} mV last time. A full charge with balancing brings the cells back together.",
      interval: "The last full charge was {days} days ago; measurements and the state of charge display are getting stale.",
      soc_drift: "At the last full charge the state of charge display was off by {pct} %.",
    },
    blocked: { temperature: "The battery is below 5 °C, so the recommendation is held back." },
    cellMap: "Cell map",
    cellHint: "Tap a cell for details",
    cell: "Cell",
    status: { ok: "Inconspicuous", watch: "Watch", conspicuous: "Conspicuous", none: "Not rated yet" },
    cause: {
      none: "no cause",
      imbalance: "Imbalance",
      capacity: "Weak capacity",
      undetermined: "Cause still open",
    },
    trendLegend: "↑ ↓ → internal resistance trend over 30 days",
    voltage: "Voltage",
    deviation: "Deviation",
    rankTop: "Rank top",
    rankBottom: "Rank bottom",
    selfDischarge: "Self-discharge",
    perDay: "mV/day",
    explain: {
      none: "No charge or discharge events to rate yet.",
      ok: "Nothing conspicuous at either edge.",
      capacity: "Leads at the top (avg {top} mV) and drops first at the bottom (avg {bottom} mV). This points to less capacity than the other cells.",
      imbalanceTop: "Leads at the top (avg {top} mV) but does not drop first when discharging. This points to a shifted state of charge, not less capacity. Balancing helps.",
      imbalanceBottom: "Drops first at the bottom (avg {bottom} mV) but does not lead at the top. This points to a shifted state of charge. Balancing helps.",
      undeterminedTop: "Leads at the top (avg {top} mV). A discharge to the lower knee is still needed to tell the cause.",
      undeterminedBottom: "Drops first at the bottom (avg {bottom} mV). A full charge is still needed to tell the cause.",
      mild: "Slight deviation (avg top {top} mV, bottom {bottom} mV), still below the threshold.",
    },
    heatmap: "Upper knee heatmap",
    heatmapSub: "Lead of each cell over the mean in the last {n} full charges",
    heatmapNone: "No full charge recorded yet.",
    lags: "lags",
    leads: "leads",
    chartResistance: "Pack internal resistance",
    chartResistanceSub: "{min} to {max} mΩ, weekly median",
    chartSoh: "SoH",
    chartSohSub: "{min} % to {max} %, per capacity measurement",
    chartSpread: "Cell deviation at the upper knee",
    chartSpreadSub: "mV at each full charge",
    chartNone: "Not enough measurements for a trend yet.",
    events: "Events",
    eventsNone: "No events recorded yet.",
    showAll: "Show all",
    colTime: "Time",
    colEvent: "Event",
    colCell: "Leading cell",
    colSpread: "Deviation",
    colNote: "Note",
    type: {
      upper_knee: "Full charge",
      lower_knee: "Deep discharge",
      load_step: "Load step",
      capacity: "Capacity measurement",
      capacity_test: "Capacity test",
    },
    noteSoc: "State of charge jumped by {pct} %",
    noteLower: "lower knee reached",
    noteLoad: "internal resistance measured, ΔI {a} A",
    noteCapacity: "{ah} Ah, SoH {soh} %",
    anomaly: "Anomaly detection",
    anomalySub: "local, compares each cell with its own past behaviour",
    anomalyLearning: "Still learning: {n} of {needed} full charges collected. No alerts until then.",
    anomalyNormal: "All cells behave as before.",
    anomalyFound: "{cell} {n}: {feature} {direction} than before (now {recent}, before {baseline}, z = {z})",
    feature: { lead_top: "lead at the top", lag_bottom: "offset at the bottom", resistance: "relative internal resistance", self_discharge: "self-discharge" },
    unit: { lead_top: " mV", lag_bottom: " mV", resistance: " × median", self_discharge: " mV/day" },
    direction: { up: "higher", down: "lower" },
    anomalyBadge: "Anomaly",
    ai: "AI diagnosis",
    aiOff: "not set up",
    aiOffText: "An AI can write a short diagnosis in words from the figures on this page. Choose an AI task in the battery options, local (e.g. Ollama) or cloud. It decides and switches nothing.",
    aiNone: "No diagnosis created yet.",
    aiCreate: "Create now",
    aiRecreate: "Create again",
    aiRunning: "Creating diagnosis …",
    aiRecommendation: "Recommendation",
    aiCreated: "created {time} with {entity}",
    aiBasis: "Based on {upper} full charges, {lower} deep discharges, {ir} resistance measurements and {cap} capacity measurements.",
    aiError: "Last error: {error}",
    severity: { none: "No finding", info: "Info", warning: "Warning", critical: "Critical" },
    updated: "As of {time}",
  },
};

const STATUS_LOOK = {
  ok: { fg: "var(--cs-green)", bg: "var(--cs-green-bg)", border: "var(--cs-green-border)" },
  watch: { fg: "var(--cs-orange)", bg: "var(--cs-orange-bg)", border: "var(--cs-orange-border)" },
  conspicuous: { fg: "var(--cs-red)", bg: "var(--cs-red-bg)", border: "var(--cs-red-border)" },
  none: { fg: "var(--secondary-text-color)", bg: "var(--cs-card-alt)", border: "var(--divider-color)" },
};

const STYLE = `
:host {
  display: block;
  min-height: 100%;
  background: var(--primary-background-color);
  color: var(--primary-text-color);
  font-family: var(--paper-font-body1_-_font-family, Roboto, system-ui, sans-serif);
  --cs-card: var(--card-background-color, #fff);
  --cs-card-alt: var(--secondary-background-color, #f5f5f5);
  --cs-muted: var(--secondary-text-color, #5f6368);
  --cs-radius: var(--ha-card-border-radius, 12px);
  --cs-shadow: var(--ha-card-box-shadow, 0 1px 2px rgba(0,0,0,0.08));
  --cs-accent: var(--primary-color, #0277bd);
  --cs-green: #2e7d32; --cs-green-bg: rgba(46,125,50,0.10); --cs-green-border: rgba(46,125,50,0.45);
  --cs-orange: #b26a00; --cs-orange-bg: rgba(255,152,0,0.14); --cs-orange-border: rgba(255,152,0,0.65);
  --cs-red: #c62828; --cs-red-bg: rgba(198,40,40,0.10); --cs-red-border: rgba(198,40,40,0.55);
  --cs-lead: 230,81,0; --cs-lag: 21,101,192;
}
:host([dark]) { --cs-green: #81c784; --cs-orange: #ffb74d; --cs-red: #ef9a9a; }
* { box-sizing: border-box; }
header {
  background: var(--app-header-background-color, var(--primary-color));
  color: var(--app-header-text-color, #fff);
  min-height: 56px; padding: 0 16px 0 4px;
  display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px;
  position: sticky; top: 0; z-index: 2;
}
header h1 { margin: 0; font-size: 20px; font-weight: 400; flex: 1 1 auto; display: flex; align-items: center; gap: 10px; padding-left: 8px; }
.switcher { display: flex; gap: 8px; flex-wrap: wrap; padding: 8px 0; }
.switcher button {
  font: inherit; font-size: 14px; min-height: 36px; padding: 6px 14px; border-radius: 999px; cursor: pointer;
  border: 1px solid currentColor; background: transparent; color: inherit;
}
.switcher button[aria-pressed="true"] { background: var(--app-header-text-color, #fff); color: var(--app-header-background-color, var(--primary-color)); font-weight: 500; }
main { max-width: 1240px; margin: 0 auto; padding: 24px 16px 48px; display: flex; flex-direction: column; gap: 20px; }
.title { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; }
.title h2 { margin: 0; font-size: 26px; font-weight: 400; }
.muted { color: var(--cs-muted); }
.small { font-size: 13px; }
.card { background: var(--cs-card); border-radius: var(--cs-radius); box-shadow: var(--cs-shadow); padding: 20px; display: flex; flex-direction: column; gap: 12px; min-width: 0; }
.card h3 { margin: 0; font-size: 18px; font-weight: 500; }
.card-head { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 12px; align-items: baseline; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
.kpi { background: var(--cs-card); border-radius: var(--cs-radius); box-shadow: var(--cs-shadow); padding: 16px; display: flex; flex-direction: column; gap: 6px; }
.kpi .label { font-size: 13px; color: var(--cs-muted); }
.kpi .value { font-size: 28px; font-weight: 500; }
.kpi .note { font-size: 12px; color: var(--cs-muted); }
.banner { border-radius: var(--cs-radius); padding: 16px 20px; display: flex; flex-wrap: wrap; gap: 8px 20px; align-items: center; }
.banner.on { background: var(--cs-orange-bg); border: 1px solid var(--cs-orange-border); }
.banner.blocked { background: var(--cs-card-alt); border: 1px solid var(--divider-color); }
.banner.off { background: var(--cs-green-bg); border: 1px solid var(--cs-green-border); }
.banner .text { flex: 1 1 420px; display: flex; flex-direction: column; gap: 4px; font-size: 14px; line-height: 1.45; }
.banner strong { font-size: 15px; }
.row { display: flex; flex-wrap: wrap; gap: 20px; align-items: flex-start; }
.row > .cellmap { flex: 999 1 560px; }
.row > .detail { flex: 1 1 300px; }
.tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(118px, 1fr)); gap: 10px; }
.tile {
  font: inherit; color: var(--primary-text-color); text-align: left; cursor: pointer; border-radius: 10px; padding: 10px;
  display: flex; flex-direction: column; gap: 4px; min-height: 96px;
}
.tile:hover, .tile:focus-visible { outline: 2px solid var(--cs-accent); outline-offset: 1px; }
.tile .top { display: flex; justify-content: space-between; align-items: center; width: 100%; font-size: 13px; font-weight: 700; }
.tile .volt { font-family: "Roboto Mono", ui-monospace, monospace; font-size: 17px; }
.tile .sub { font-size: 12px; color: var(--cs-muted); }
.tile .st { font-size: 12px; font-weight: 500; }
.legend { display: flex; flex-wrap: wrap; gap: 8px 16px; font-size: 12px; color: var(--cs-muted); }
.legend span { display: inline-flex; gap: 6px; align-items: center; }
.swatch { width: 12px; height: 12px; border-radius: 3px; display: inline-block; }
.pill { align-self: flex-start; font-size: 13px; font-weight: 500; padding: 4px 10px; border-radius: 999px; }
dl { margin: 0; display: grid; grid-template-columns: auto 1fr; gap: 8px 16px; font-size: 14px; }
dt { color: var(--cs-muted); }
dd { margin: 0; }
p { margin: 0; font-size: 14px; line-height: 1.5; }
.heat-wrap { overflow-x: auto; }
.heat { display: flex; flex-direction: column; gap: 3px; }
.heat .hrow { display: grid; gap: 3px; }
.heat .hhead { font-size: 11px; color: var(--cs-muted); text-align: center; }
.heat .date { font-size: 12px; color: var(--cs-muted); align-self: center; text-align: left; white-space: nowrap; }
.heat .hc { height: 26px; border-radius: 4px; font-size: 11px; display: flex; align-items: center; justify-content: center; }
.scale { display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--cs-muted); }
.scale .bar { width: 160px; height: 10px; border-radius: 5px; background: linear-gradient(90deg, rgb(var(--cs-lag)), var(--cs-card-alt), rgb(var(--cs-lead))); }
.charts { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 20px; }
.charts h3 { font-size: 16px; }
.charts svg { width: 100%; height: 130px; overflow: visible; }
.axis { display: flex; justify-content: space-between; font-size: 11px; color: var(--cs-muted); }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 14px; min-width: 620px; }
th { text-align: left; color: var(--cs-muted); font-size: 12px; font-weight: 500; padding: 8px; }
td { padding: 10px 8px; border-top: 1px solid var(--divider-color); }
td.note { color: var(--cs-muted); }
.link:disabled { color: var(--cs-muted); cursor: default; }
.link { font: inherit; font-size: 14px; background: none; border: none; color: var(--cs-accent); cursor: pointer; padding: 4px 0; align-self: flex-start; }
.ai { border: 1px dashed var(--divider-color); }
@media (max-width: 600px) { .kpi .value { font-size: 22px; } .title h2 { font-size: 22px; } main { padding: 16px 12px 40px; } }
.progress { height: 8px; border-radius: 4px; background: var(--cs-card-alt); overflow: hidden; }
.progress span { display: block; height: 100%; background: var(--cs-accent); }
.anomalies { margin: 0; padding-left: 20px; display: flex; flex-direction: column; gap: 6px; font-size: 14px; color: var(--cs-red); }
.badge { display: inline-flex; align-items: center; justify-content: center; width: 16px; height: 16px; border-radius: 50%; background: var(--cs-red); color: #fff; font-size: 11px; vertical-align: 1px; }
.empty { padding: 32px 0; text-align: center; color: var(--cs-muted); }
`;

const ICON = `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><rect x="5" y="4" width="9" height="17" rx="2"></rect><path d="M8 2h3"></path><path d="M14 13c3 0 5-2 5-5V5"></path><circle cx="19" cy="4" r="1"></circle></svg>`;

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function fill(template, values) {
  return template.replace(/\{(\w+)\}/g, (_, key) => (values[key] ?? ""));
}

function median(values) {
  const s = [...values].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

class CellScopePanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._batteries = null;
    this._data = null;
    this._dataKey = "";
    this._selected = localStorage.getItem(STORAGE_KEY);
    this._cell = null;
    this._showAllEvents = false;
    this._error = null;
    this._timer = null;
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    this.toggleAttribute("dark", Boolean(hass.themes && hass.themes.darkMode));
    if (first) {
      this._load();
    }
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) menu.hass = hass;
  }

  get hass() {
    return this._hass;
  }

  set narrow(value) {
    this._narrow = value;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) menu.narrow = value;
  }

  set panel(value) {
    this._panel = value;
  }

  connectedCallback() {
    this._timer = setInterval(() => this._loadBattery(), REFRESH_MS);
    if (this._hass) this._load();
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    this._timer = null;
  }

  get _t() {
    const lang = (this._hass?.locale?.language || this._hass?.language || "en").toLowerCase();
    return lang.startsWith("de") ? TEXT.de : TEXT.en;
  }

  get _lang() {
    return this._hass?.locale?.language || this._hass?.language || "en";
  }

  _num(value, digits = 0, signed = false) {
    if (value === null || value === undefined || Number.isNaN(value)) return "–";
    const text = new Intl.NumberFormat(this._lang, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value);
    return signed && value > 0 ? `+${text}` : text;
  }

  _date(iso, withTime = false) {
    if (!iso) return "–";
    const options = withTime
      ? { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }
      : { day: "2-digit", month: "2-digit", year: "numeric" };
    return new Date(iso).toLocaleString(this._lang, options);
  }

  async _load() {
    try {
      const result = await this._hass.callWS({ type: "cellscope/batteries" });
      this._batteries = result.batteries;
      if (!this._batteries.some((b) => b.entry_id === this._selected)) {
        this._selected = this._batteries.length ? this._batteries[0].entry_id : null;
      }
      this._error = null;
    } catch (err) {
      this._error = err;
    }
    await this._loadBattery(true);
  }

  async _loadBattery(force = false) {
    if (!this._hass || !this._selected) {
      this._data = null;
      this._render();
      return;
    }
    try {
      const data = await this._hass.callWS({ type: "cellscope/battery", entry_id: this._selected });
      const { updated, ...rest } = data;
      const key = JSON.stringify(rest);
      this._error = null;
      if (!force && key === this._dataKey) return;
      this._dataKey = key;
      this._data = data;
      if (this._cell === null || this._cell > data.cell_count) {
        this._cell = data.kpi.most_conspicuous_cell || 1;
      }
    } catch (err) {
      // Akku wurde entfernt oder neu geladen: Liste neu holen
      if (err && err.code === "not_found" && !force) {
        this._load();
        return;
      }
      this._error = err;
    }
    this._render();
  }

  _onClick(ev) {
    const target = ev.target.closest("[data-action]");
    if (!target) return;
    const { action, value } = target.dataset;
    if (action === "battery" && value !== this._selected) {
      this._selected = value;
      localStorage.setItem(STORAGE_KEY, value);
      this._cell = null;
      this._data = null;
      this._dataKey = "";
      this._showAllEvents = false;
      this._render();
      this._loadBattery(true);
    } else if (action === "cell") {
      this._cell = Number(value);
      this._render();
    } else if (action === "diagnose") {
      this._diagnose();
    } else if (action === "all-events") {
      this._showAllEvents = true;
      this._render();
    }
  }

  _render() {
    const t = this._t;
    const batteries = this._batteries || [];
    const switcher = batteries.length > 1
      ? `<div class="switcher" role="group" aria-label="${esc(t.choose)}">${batteries
          .map((b) => `<button data-action="battery" data-value="${esc(b.entry_id)}" aria-pressed="${b.entry_id === this._selected}">${esc(b.title)}</button>`)
          .join("")}</div>`
      : "";
    let body;
    if (this._error && !this._data) {
      body = `<div class="empty">${esc(t.loadError)} ${esc(this._error.message || "")}</div>`;
    } else if (this._batteries && !batteries.length) {
      body = `<div class="empty">${esc(t.noBattery)}</div>`;
    } else if (!this._data) {
      body = `<div class="empty">…</div>`;
    } else {
      body = this._renderBattery(this._data);
    }
    this.shadowRoot.innerHTML = `<style>${STYLE}</style>
      <header>
        <ha-menu-button></ha-menu-button>
        <h1>${ICON}<span>CellScope</span></h1>
        ${switcher}
      </header>
      <main>${body}</main>`;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) {
      menu.hass = this._hass;
      menu.narrow = this._narrow;
    }
  }

  _renderBattery(d) {
    const t = this._t;
    const battery = (this._batteries || []).find((b) => b.entry_id === d.entry_id) || {};
    const chem = { lifepo4: "LiFePO4", nmc: "NMC", lto: "LTO" }[d.chemistry] || d.chemistry || "";
    const subtitle = [
      `${d.cell_count} ${t.cells}${chem ? ` ${chem}` : ""}`,
      `${this._num(d.capacity_ah, 0)} Ah`,
      battery.source || null,
    ].filter(Boolean).join(" · ");
    return `
      <div class="title">
        <h2>${esc(d.title)}</h2>
        <span class="muted small">${esc(subtitle)}</span>
        <span class="muted small" style="margin-left:auto">${esc(fill(t.updated, { time: this._date(d.updated, true) }))}</span>
      </div>
      <section class="kpis" aria-label="${esc(t.kpis)}">${this._renderKpis(d)}</section>
      ${this._renderBanner(d)}
      <div class="row">
        <section class="card cellmap">${this._renderCellMap(d)}</section>
        <aside class="card detail">${this._renderDetail(d)}</aside>
      </div>
      ${this._renderAnomaly(d)}
      <section class="card">${this._renderHeatmap(d)}</section>
      <div class="charts">${this._renderCharts(d)}</div>
      <section class="card">${this._renderEvents(d)}</section>
      ${this._renderAi(d)}`;
  }

  _anomalyText(a) {
    const t = this._t;
    const digits = a.feature === "resistance" ? 2 : 1;
    return fill(t.anomalyFound, {
      cell: t.cell,
      n: a.cell,
      feature: t.feature[a.feature] || a.feature,
      direction: t.direction[a.direction],
      recent: this._num(a.recent, digits) + t.unit[a.feature],
      baseline: this._num(a.baseline, digits) + t.unit[a.feature],
      z: this._num(a.z, 1),
    });
  }

  _renderAnomaly(d) {
    const t = this._t;
    const a = d.anomaly;
    if (!a) return "";
    let body;
    if (a.state === "learning") {
      body = `<p class="muted">${esc(fill(t.anomalyLearning, { n: Math.min(a.observations, a.needed), needed: a.needed }))}</p>
        <div class="progress"><span style="width:${a.progress_percent}%"></span></div>`;
    } else if (!a.anomalies.length) {
      body = `<p>${esc(t.anomalyNormal)}</p>`;
    } else {
      body = `<ul class="anomalies">${a.anomalies.map((x) => `<li>${esc(this._anomalyText(x))}</li>`).join("")}</ul>`;
    }
    return `<section class="card">
      <div class="card-head"><h3>${esc(t.anomaly)}</h3><span class="muted small">${esc(t.anomalySub)}</span></div>
      ${body}
    </section>`;
  }

  _renderAi(d) {
    const t = this._t;
    const ai = d.ai;
    if (!ai || !ai.configured) {
      return `<section class="card ai">
        <div class="card-head"><h3>${esc(t.ai)}</h3><span class="muted small">${esc(t.aiOff)}</span></div>
        <p class="muted">${esc(t.aiOffText)}</p>
      </section>`;
    }
    const running = ai.running || this._aiBusy;
    const admin = this._hass?.user?.is_admin;
    const diag = ai.diagnosis;
    const button = admin
      ? `<button class="link" data-action="diagnose" ${running ? "disabled" : ""}>${esc(running ? t.aiRunning : diag ? t.aiRecreate : t.aiCreate)}</button>`
      : running ? `<span class="muted small">${esc(t.aiRunning)}</span>` : "";
    const error = ai.last_error || this._aiError;
    const errorLine = error ? `<span class="small" style="color:var(--cs-red)">${esc(fill(t.aiError, { error }))}</span>` : "";
    if (!diag) {
      return `<section class="card ai">
        <div class="card-head"><h3>${esc(t.ai)}</h3><span class="muted small">${esc(ai.entity_id)}</span></div>
        <p class="muted">${esc(t.aiNone)}</p>${errorLine}${button}
      </section>`;
    }
    const sev = diag.severity || (diag.finding ? "warning" : diag.finding === false ? "none" : null);
    const look = { none: STATUS_LOOK.ok, info: STATUS_LOOK.none, warning: STATUS_LOOK.watch, critical: STATUS_LOOK.conspicuous }[sev];
    const pill = sev ? `<span class="pill" style="background:${look.bg};color:${look.fg}">${esc(t.severity[sev])}</span>` : "";
    const b = diag.basis || {};
    const basis = fill(t.aiBasis, { upper: b.upper_events ?? 0, lower: b.lower_events ?? 0, ir: b.resistance_measurements ?? 0, cap: b.capacity_measurements ?? 0 });
    return `<section class="card">
      <div class="card-head"><h3>${esc(t.ai)}</h3><span class="muted small">${esc(fill(t.aiCreated, { time: this._date(diag.created, true), entity: diag.ai_task_entity || ai.entity_id }))}</span></div>
      ${pill}
      <p><strong>${esc(diag.summary)}</strong></p>
      ${diag.diagnosis && diag.diagnosis !== diag.summary ? `<p>${esc(diag.diagnosis)}</p>` : ""}
      ${diag.recommendation ? `<p><span class="muted">${esc(t.aiRecommendation)}:</span> ${esc(diag.recommendation)}</p>` : ""}
      <span class="muted small">${esc(basis)}</span>
      ${errorLine}${button}
    </section>`;
  }

  async _diagnose() {
    if (this._aiBusy) return;
    this._aiBusy = true;
    this._aiError = null;
    this._render();
    try {
      await this._hass.callWS({ type: "cellscope/diagnose", entry_id: this._selected });
    } catch (err) {
      this._aiError = err.message || String(err);
    }
    this._aiBusy = false;
    await this._loadBattery(true);
  }

  _renderKpis(d) {
    const t = this._t;
    const k = d.kpi;
    const n = d.now;
    const sohColor = k.soh_percent === null ? "inherit" : k.soh_percent >= 90 ? "var(--cs-green)" : k.soh_percent >= 80 ? "var(--cs-orange)" : "var(--cs-red)";
    const needColor = { none: "var(--cs-green)", recommended: "var(--cs-orange)", urgent: "var(--cs-red)" }[k.balancing_need] || "inherit";
    const worstCell = k.most_conspicuous_cell ? d.cells[k.most_conspicuous_cell - 1] : null;
    const worstColor = worstCell ? STATUS_LOOK[worstCell.status || "none"].fg : "inherit";
    const spreadColor = n.spread_mv === null ? "inherit" : n.spread_mv >= 2 * d.threshold_mv ? "var(--cs-orange)" : "inherit";
    const items = [
      [t.soh, k.soh_percent === null ? "–" : `${this._num(k.soh_percent, 1)} %`, sohColor,
        k.soh_time ? fill(t.sohNote, { date: this._date(k.soh_time) }) : t.sohNone],
      [t.spread, n.spread_mv === null ? "–" : `${this._num(n.spread_mv, 0)} mV`, spreadColor,
        n.min_v === null ? t.spreadNone : fill(t.spreadNote, { min: this._num(n.min_v, 3), max: this._num(n.max_v, 3) })],
      [t.resistance, k.pack_resistance_mohm === null ? "–" : `${this._num(k.pack_resistance_mohm, 1)} mΩ`, "inherit",
        k.pack_resistance_mohm === null ? t.resistanceNone : t.resistanceNote],
      [t.balancing, k.balancing_need ? t.need[k.balancing_need] : "–", needColor,
        k.last_upper_spread_mv === null ? t.balancingNone : fill(t.balancingNote, { mv: this._num(k.last_upper_spread_mv, 0) })],
      [t.worst, k.most_conspicuous_cell ? String(k.most_conspicuous_cell) : "–", worstColor,
        k.most_conspicuous_cause ? t.cause[k.most_conspicuous_cause] : t.worstNone],
      [t.forecast, k.soh_80_forecast ? String(new Date(k.soh_80_forecast).getFullYear()) : "–", "inherit",
        k.soh_80_forecast ? fill(t.forecastNote, { n: k.capacity_measurements }) : t.forecastNone],
    ];
    return items.map(([label, value, color, note]) => `
      <div class="kpi">
        <span class="label">${esc(label)}</span>
        <span class="value" style="color:${color}">${esc(value)}</span>
        <span class="note">${esc(note)}</span>
      </div>`).join("");
  }

  _renderBanner(d) {
    const t = this._t;
    const f = d.full_charge;
    if (!f) return "";
    const days = f.days_since_full === null ? "–" : this._num(f.days_since_full, 0);
    const reasons = f.reasons.map((r) => fill(t.reason[r] || r, {
      mv: this._num(d.kpi.last_upper_spread_mv, 0),
      days,
      pct: this._num(d.kpi.soc_error_pct, 1),
    }));
    let cls;
    let title;
    let lines;
    if (f.recommended) {
      cls = "on";
      title = t.fullTitle;
      lines = reasons;
    } else if (f.reasons.length) {
      cls = "blocked";
      title = t.fullBlockedTitle;
      lines = [...reasons, ...f.blocked_by.map((b) => t.blocked[b] || b)];
    } else {
      cls = "off";
      title = t.fullOkTitle;
      lines = [
        f.days_since_full === null ? "" : fill(t.fullLast, { days }),
        f.due ? fill(t.fullDue, { date: this._date(f.due) }) : "",
      ].filter(Boolean);
    }
    const icon = `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M12 3v10"></path><path d="M8 9l4 4 4-4"></path><rect x="4" y="15" width="16" height="6" rx="2"></rect></svg>`;
    return `<section class="banner ${cls}">
      ${icon}
      <div class="text"><strong>${esc(title)}</strong>${lines.map((l) => `<span>${esc(l)}</span>`).join("")}</div>
      <span class="muted small">${esc(f.recommended ? t.fullSensorOn : t.fullSensorOff)}</span>
    </section>`;
  }

  _renderCellMap(d) {
    const t = this._t;
    const anomalous = new Set((d.anomaly?.anomalies || []).map((a) => a.cell));
    const tiles = d.cells.map((c) => {
      const look = STATUS_LOOK[c.status || "none"];
      const selected = c.n === this._cell;
      const trend = { up: "↑", down: "↓", flat: "→" }[c.resistance_trend] || "";
      const trendColor = c.resistance_trend === "up" ? "var(--cs-orange)" : "var(--cs-muted)";
      const statusText = t.status[c.status || "none"];
      const border = selected ? "2px solid var(--cs-accent)" : `1px solid ${look.border}`;
      return `<button class="tile" data-action="cell" data-value="${c.n}" aria-pressed="${selected}"
          aria-label="${esc(`${t.cell} ${c.n}, ${statusText}`)}" style="background:${look.bg};border:${border}">
        <span class="top"><span>${esc(t.cell)} ${c.n}${anomalous.has(c.n) ? ` <span class="badge" title="${esc(t.anomalyBadge)}">!</span>` : ""}</span><span style="color:${trendColor};font-size:14px">${trend}</span></span>
        <span class="volt">${this._num(c.v, 3)} V</span>
        <span class="sub">${this._num(c.deviation_mv, 0, true)} mV · ${this._num(c.resistance_mohm, 2)} mΩ</span>
        <span class="st" style="color:${look.fg}">${esc(statusText)}</span>
      </button>`;
    }).join("");
    const legend = ["ok", "watch", "conspicuous"].map((s) =>
      `<span><span class="swatch" style="background:${STATUS_LOOK[s].bg};border:1px solid ${STATUS_LOOK[s].border}"></span>${esc(t.status[s])}</span>`
    ).join("");
    return `<div class="card-head"><h3>${esc(t.cellMap)}</h3><span class="muted small">${esc(t.cellHint)}</span></div>
      <div class="tiles">${tiles}</div>
      <div class="legend">${legend}<span>${esc(t.trendLegend)}</span></div>`;
  }

  _explain(c, threshold) {
    const e = this._t.explain;
    const values = { top: this._num(c.lead_top_mv, 0, true), bottom: this._num(c.lag_bottom_mv, 0, true) };
    const highTop = c.lead_top_mv !== null && c.lead_top_mv >= threshold;
    const lowBottom = c.lag_bottom_mv !== null && c.lag_bottom_mv <= -threshold;
    if (!c.status) return e.none;
    if (c.cause === "capacity") return fill(e.capacity, values);
    if (c.cause === "imbalance") return fill(highTop ? e.imbalanceTop : e.imbalanceBottom, values);
    if (c.cause === "undetermined") return fill(highTop ? e.undeterminedTop : e.undeterminedBottom, values);
    if (c.status === "ok" && !highTop && !lowBottom && (Math.abs(c.lead_top_mv || 0) >= threshold / 2 || Math.abs(c.lag_bottom_mv || 0) >= threshold / 2)) {
      return fill(e.mild, values);
    }
    return e.ok;
  }

  _renderDetail(d) {
    const t = this._t;
    const c = d.cells[(this._cell || 1) - 1];
    if (!c) return "";
    const look = STATUS_LOOK[c.status || "none"];
    const pill = [t.status[c.status || "none"], c.cause ? t.cause[c.cause] : null].filter(Boolean).join(" · ");
    return `<h3>${esc(t.cell)} ${c.n}</h3>
      <span class="pill" style="background:${look.bg};color:${look.fg}">${esc(pill)}</span>
      <dl>
        <dt>${esc(t.voltage)}</dt><dd>${this._num(c.v, 3)} V</dd>
        <dt>${esc(t.deviation)}</dt><dd>${this._num(c.deviation_mv, 0, true)} mV</dd>
        <dt>${esc(t.rankTop)}</dt><dd>${this._num(c.rank_top, 1)}</dd>
        <dt>${esc(t.rankBottom)}</dt><dd>${this._num(c.rank_bottom, 1)}</dd>
        <dt>${esc(t.resistance)}</dt><dd>${this._num(c.resistance_mohm, 2)} mΩ</dd>
        <dt>${esc(t.selfDischarge)}</dt><dd>${this._num(c.self_discharge_mv_day, 1, true)} ${esc(t.perDay)}</dd>
      </dl>
      <p>${esc(this._explain(c, d.threshold_mv))}</p>
      ${(d.anomaly?.anomalies || []).filter((a) => a.cell === c.n).map((a) => `<p style="color:var(--cs-red)">${esc(this._anomalyText(a))}</p>`).join("")}`;
  }

  _renderHeatmap(d) {
    const t = this._t;
    const rows = d.heatmap;
    const head = `<div class="card-head"><h3>${esc(t.heatmap)}</h3><span class="muted small">${esc(fill(t.heatmapSub, { n: rows.length || 10 }))}</span></div>`;
    if (!rows.length) return `${head}<div class="empty">${esc(t.heatmapNone)}</div>`;
    const scale = Math.max(3 * d.threshold_mv, 10);
    const cols = `grid-template-columns: 72px repeat(${d.cell_count}, minmax(0, 1fr))`;
    const minWidth = 72 + d.cell_count * 34;
    const header = `<div class="hrow hhead" style="${cols}"><span></span>${d.cells.map((c) => `<span>${c.n}</span>`).join("")}</div>`;
    const body = rows.map((r) => {
      const date = new Date(r.time).toLocaleDateString(this._lang, { day: "2-digit", month: "2-digit" });
      const cells = r.deviation_mv.map((mv, i) => {
        const x = Math.max(-1, Math.min(1, mv / scale));
        const rgb = x >= 0 ? "var(--cs-lead)" : "var(--cs-lag)";
        const alpha = (0.08 + Math.abs(x) * 0.85).toFixed(2);
        const color = Math.abs(x) > 0.5 ? "#fff" : "var(--primary-text-color)";
        const label = Math.abs(mv) >= d.threshold_mv * 0.66 ? this._num(mv, 0) : "";
        return `<span class="hc" title="${esc(`${t.cell} ${i + 1}: ${this._num(mv, 1, true)} mV`)}" style="background:rgba(${rgb},${alpha});color:${color}">${label}</span>`;
      }).join("");
      return `<div class="hrow" style="${cols}"><span class="date">${esc(date)}</span>${cells}</div>`;
    }).join("");
    return `${head}
      <div class="heat-wrap"><div class="heat" style="min-width:${minWidth}px">${header}${body}</div></div>
      <div class="scale"><span>${esc(t.lags)}</span><span class="bar"></span><span>${esc(t.leads)}</span></div>`;
  }

  _weekly(points) {
    const groups = new Map();
    for (const p of points) {
      const date = new Date(p.time);
      const monday = new Date(date);
      monday.setHours(0, 0, 0, 0);
      monday.setDate(monday.getDate() - ((monday.getDay() + 6) % 7));
      const key = monday.toISOString();
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(p.value);
    }
    return [...groups.entries()].sort().map(([time, values]) => ({ time, value: median(values) }));
  }

  _chart(title, sub, points, color, digits) {
    const t = this._t;
    if (points.length < 2) {
      return `<section class="card"><h3>${esc(title)}</h3><div class="empty">${esc(t.chartNone)}</div></section>`;
    }
    const values = points.map((p) => p.value);
    let lo = Math.min(...values);
    let hi = Math.max(...values);
    const pad = (hi - lo) * 0.15 || Math.abs(hi) * 0.05 || 1;
    const t0 = new Date(points[0].time).getTime();
    const t1 = new Date(points[points.length - 1].time).getTime();
    const span = t1 - t0 || 1;
    const line = points.map((p) => {
      const x = ((new Date(p.time).getTime() - t0) / span) * 300;
      const y = 110 - ((p.value - (lo - pad)) / (hi - lo + 2 * pad)) * 100;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");
    const subtitle = fill(sub, { min: this._num(lo, digits), max: this._num(hi, digits) });
    const month = (ms) => new Date(ms).toLocaleDateString(this._lang, { month: "short", year: "numeric" });
    return `<section class="card">
      <h3>${esc(title)}</h3>
      <span class="muted small">${esc(subtitle)}</span>
      <svg viewBox="0 0 300 120" preserveAspectRatio="none" role="img" aria-label="${esc(title)}">
        <line x1="0" y1="110" x2="300" y2="110" stroke="var(--divider-color)" stroke-width="1"></line>
        <line x1="0" y1="60" x2="300" y2="60" stroke="var(--divider-color)" stroke-width="0.5" opacity="0.5"></line>
        <line x1="0" y1="10" x2="300" y2="10" stroke="var(--divider-color)" stroke-width="0.5" opacity="0.5"></line>
        <polyline points="${line}" fill="none" stroke="${color}" stroke-width="2.5" stroke-linejoin="round" vector-effect="non-scaling-stroke"></polyline>
      </svg>
      <div class="axis"><span>${esc(month(t0))}</span><span>${esc(month(t1))}</span></div>
    </section>`;
  }

  _renderCharts(d) {
    const t = this._t;
    const h = d.history;
    return [
      this._chart(t.chartResistance, t.chartResistanceSub,
        this._weekly(h.resistance.map((r) => ({ time: r.time, value: r.pack_mohm }))), "var(--cs-accent)", 1),
      this._chart(t.chartSoh, t.chartSohSub,
        h.soh.map((s) => ({ time: s.time, value: s.soh_percent })), "var(--cs-green)", 1),
      this._chart(t.chartSpread, t.chartSpreadSub,
        h.spread.map((s) => ({ time: s.time, value: s.spread_mv })), "rgb(var(--cs-lead))", 0),
    ].join("");
  }

  _renderEvents(d) {
    const t = this._t;
    const all = d.events;
    const head = `<h3>${esc(t.events)}</h3>`;
    if (!all.length) return `${head}<div class="empty">${esc(t.eventsNone)}</div>`;
    const shown = this._showAllEvents ? all : all.slice(0, 15);
    const rows = shown.map((e) => {
      let type = t.type[e.type] || e.type;
      let cell = "–";
      let spread = "–";
      let note = "";
      if (e.type === "upper_knee" || e.type === "lower_knee") {
        cell = e.first_cell ? `${t.cell} ${e.first_cell}` : "–";
        spread = `${this._num(e.spread_mv, 0)} mV`;
        if (e.type === "upper_knee" && e.soc_jump_pct) note = fill(t.noteSoc, { pct: this._num(e.soc_jump_pct, 1) });
        if (e.type === "lower_knee") note = t.noteLower;
      } else if (e.type === "load_step") {
        note = fill(t.noteLoad, { a: this._num(e.delta_i, 1, true) });
      } else if (e.type === "capacity") {
        if (e.test) type = t.type.capacity_test;
        note = fill(t.noteCapacity, { ah: this._num(e.capacity_ah, 1), soh: this._num(e.soh_percent, 1) });
      }
      return `<tr><td>${esc(this._date(e.time, true))}</td><td>${esc(type)}</td><td>${esc(cell)}</td><td>${esc(spread)}</td><td class="note">${esc(note)}</td></tr>`;
    }).join("");
    const more = !this._showAllEvents && all.length > shown.length
      ? `<button class="link" data-action="all-events">${esc(t.showAll)} (${all.length})</button>` : "";
    return `${head}
      <div class="table-wrap"><table>
        <thead><tr><th>${esc(t.colTime)}</th><th>${esc(t.colEvent)}</th><th>${esc(t.colCell)}</th><th>${esc(t.colSpread)}</th><th>${esc(t.colNote)}</th></tr></thead>
        <tbody>${rows}</tbody>
      </table></div>${more}`;
  }
}

if (!customElements.get("cellscope-panel")) {
  customElements.define("cellscope-panel", CellScopePanel);
}
