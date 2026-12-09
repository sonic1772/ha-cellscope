<p align="center"><img src="assets/social-preview.png" width="640" alt="CellScope"></p>

# CellScope

[![HACS](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)
[![Release](https://img.shields.io/github/v/release/sonic1772/ha-cellscope)](https://github.com/sonic1772/ha-cellscope/releases)
[![Validate](https://github.com/sonic1772/ha-cellscope/actions/workflows/validate.yml/badge.svg)](https://github.com/sonic1772/ha-cellscope/actions/workflows/validate.yml)

CellScope ist eine Home-Assistant-Integration zur Zell- und Alterungsanalyse von Akkus. Sie liest vorhandene Sensoren deines BMS (z. B. Daly über serialbattery, JK, JBD, Seplos über ESPHome) und erkennt, welche Zellen schwächeln, ob Balancing nötig ist und wie stark der Akku altert.

CellScope steuert nichts. Es beobachtet nur und speichert Messereignisse dauerhaft, unabhängig von der Aufbewahrungszeit des Recorders.

## Funktionen

- Beliebige Akkugrößen: 4 bis 32 Zellen in Reihe, Kapazität frei einstellbar, Zellchemie LiFePO4, NMC oder LTO.
- Beliebig viele Akkus: jeder Akku ist ein eigener Eintrag mit eigenem Gerät und eigenem Speicher.
- Live-Werte: Zellabweichung, mittlere Zellspannung, höchste und niedrigste Zelle, Abweichung jeder Zelle vom Mittel.
- Ereigniserkennung: Ladungen über das obere Knie und Entladungen unter das untere Knie werden mit dem Verlauf aller Zellen gespeichert, inklusive 10 Minuten Vorlauf.
- Führende Zelle oben und unten aus dem letzten Ereignis.
- Zellranking oben und unten über die letzten Ereignisse (Fenster einstellbar).
- Ursachentrennung pro Zelle: Läuft eine Zelle oben vor **und** fällt unten zuerst ab, hat sie weniger Kapazität. Tut sie nur eins von beiden, ist nur der Ladestand verschoben und Balancing hilft.
- Status pro Zelle: unauffällig, beobachten, auffällig. Dazu „Auffälligste Zelle“ und ein Problem-Sensor pro Akku.
- Eintrag unter Reparaturen, solange eine Zelle auffällig ist.
- Ereignis `cellscope_event_recorded` nach jeder Ladung über das obere Knie und Entladung unter das untere Knie, z. B. für eine Push-Zusammenfassung.
- Innenwiderstand pro Zelle und für den ganzen Akku, gemessen an Laststufen ab der Mindest-Laststufe (Vorgabe 0,15 C, bei 105 Ah also gut 15 A). Ausgegeben wird der Median der letzten 10 Messungen.
- Selbstentladung pro Zelle: Drift gegenüber dem Zellmittel in mV pro Tag, gemessen in Ruhephasen ab 6 Stunden.
- Balancing-Bedarf aus der Zellabweichung der letzten Vollladung. Mit einer Balancer-Entität zusätzlich Balancing-Zeit, Anzahl der Phasen und die Wirkung der letzten Phase in mV.
- Kapazität und SoH: CellScope zählt die Ah vom Ende einer Vollladung bis zum unteren Knie und rechnet daraus die gemessene Kapazität und den SoH in % der Nennkapazität (Median der letzten 3 Messungen). Liegen mindestens zwei Messungen über 30 Tage auseinander und fällt der SoH, gibt es eine Prognose, wann 80 % erreicht sind.
- SoC-Fehler: Sprung des BMS-Ladestands bei der Vollmeldung, also wie weit die Ah-Zählung des BMS danebenlag (nur mit Ladestand-Entität).
- Belastung: geladene und entladene Ah, äquivalente Vollzyklen, Zeit über 90 % Ladestand und Laden unter 5 °C (je nach vorhandenen Entitäten).
- Begleiteter Kapazitätstest, siehe unten.
- Empfehlung „Vollladung sinnvoll“ als Binärsensor mit Begründung, siehe unten.
- Eigene Seite „CellScope“ in der Seitenleiste, siehe unten.
- Lokale Anomalie-Erkennung: lernt das normale Verhalten jeder Zelle und meldet, wenn sie sich anders verhält als bisher, siehe unten.
- Optionale KI-Diagnose über die AI-Task-Funktion von Home Assistant, mit jedem lokalen oder Cloud-Modell, siehe unten.
- Diagnosedaten zum Herunterladen.

## Installation

[![In HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=sonic1772&repository=ha-cellscope&category=integration)

1. In HACS unter „Benutzerdefinierte Repositories“ dieses Repository als Integration hinzufügen (oder den Knopf oben nutzen).
2. CellScope installieren und Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → CellScope.

## Einrichtung

| Schritt | Feld | Beschreibung |
| --- | --- | --- |
| 1 | Name | Name des Akkus, wird zum Gerätenamen |
| 1 | Zellchemie | setzt die Vorgabeschwellen |
| 1 | Zellen in Reihe | 4 bis 32 |
| 1 | Nennkapazität | in Ah, Bezugswert für SoH und C-Raten |
| 2 | Zellspannungen | genau so viele Sensoren wie Zellen, in der Reihenfolge Zelle 1 bis N (V oder mV) |
| 2 | Strom | Akkustrom, positiv beim Laden (A oder mA) |
| 2 | Ladestand, Temperaturen, Balancer | optional |

Im zweiten Schritt schlägt CellScope passende Sensoren vor, wenn es eine vollständige Gruppe von Zellspannungen findet (serialbattery wird bevorzugt, ESPHome, JK, JBD, Seplos und andere funktionieren genauso). Die Auswahl lässt sich jederzeit ändern.

Für einen weiteren Akku die Integration einfach noch einmal hinzufügen. Akkugröße und Zuordnung lassen sich später über „Neu konfigurieren“ ändern.

### Optionen

| Option | Vorgabe LiFePO4 | Bedeutung |
| --- | --- | --- |
| Oberes Knie | 3,40 V | ab hier wird ein Ladeereignis aufgezeichnet |
| Unteres Knie | 3,10 V | darunter wird ein Entladeereignis aufgezeichnet |
| Ruhestrom-Grenze | 0,5 A | Ströme darunter gelten als Ruhe |
| Mindest-Laststufe | 0,15 C | für die spätere Innenwiderstandsmessung |
| Ruhestrom | 0 A (aus) | wird als Entladung verbucht, solange der Stromsensor genau 0 A meldet, siehe „Ruhestrom“ |
| Stromrichtung umkehren | aus | falls dein BMS beim Laden negativen Strom meldet |
| Kapazitätstest ab/bis Monat | 4 bis 9 | erlaubte Monate für den Kapazitätstest, auch über den Jahreswechsel möglich (z. B. 10 bis 3) |
| Auswertungsfenster | 5 Ereignisse | so viele Ereignisse je Rand fließen ins Zellranking |
| Schwelle Zellabweichung | 15 mV | ab hier „beobachten“, ab dem Doppelten „auffällig“ |
| Intervall für Vollladung | 14 Tage | danach schaltet „Vollladung sinnvoll“ spätestens ein |
| KI-Aufgabe für die Diagnose | leer (aus) | beliebige AI-Task-Entität, siehe „KI-Diagnose“ |
| Automatisch nach Ereignissen diagnostizieren | an | neue Diagnose nach Vollladung und tiefer Entladung, höchstens einmal pro Stunde |

## Entitäten

| Ebene | Entität | Hinweis |
| --- | --- | --- |
| Akku | Zellabweichung, mittlere Zellspannung, höchste/niedrigste Zelle | live |
| Akku | Letztes Lade-/Entladeereignis, führende Zelle oben/unten | aus dem letzten Ereignis |
| Akku | Auffälligste Zelle, Zellproblem (binär) | aus dem Zellranking |
| Akku | Innenwiderstand Akku, Balancing-Bedarf | aus Laststufen bzw. der letzten Vollladung |
| Akku | Balancing-Zeit, Balancing-Phasen, Balancing-Wirkung | nur mit Balancer-Entität |
| Akku | SoH, gemessene Kapazität, Prognose 80 % SoH, äquivalente Vollzyklen | aus Kapazitätsmessungen |
| Akku | Ruhestrom-Vorschlag | aus der Bilanz zwischen zwei Vollladungen |
| Akku | SoC-Fehler bei Vollmeldung, Zeit bei hohem Ladestand | nur mit Ladestand-Entität |
| Akku | Laden bei Kälte | nur mit Temperatur-Entitäten |
| Akku | Vollladung sinnvoll (binär) | Attribute `reasons`, `blocked_by`, `days_since_full`, `due` |
| Akku | Anomalie-Erkennung (lernt noch/normal/Anomalie), Anomalie (binär) | lokal, siehe unten |
| Akku | KI-Diagnose, Knopf „KI-Diagnose erstellen“ | nur mit gewählter KI-Aufgabe |
| Akku | Kapazitätstest (Status), Kapazitätstest möglich (binär), Knöpfe Starten/Abbrechen | begleiteter Test |
| Zelle | Abweichung vom Mittel, Status, Ursache, Innenwiderstand, Selbstentladung | pro Zelle |
| Zelle | Rang oben/unten, Vorsprung oben, Abstand unten | standardmäßig deaktiviert |

## Begleiteter Kapazitätstest

CellScope steuert nichts am Wechselrichter. Der Test läuft so:

1. Der Binärsensor „Kapazitätstest möglich“ ist an, wenn alle Bedingungen erfüllt sind: erlaubter Monat (Vorgabe April bis September), Akku mindestens 15 °C (nur geprüft, wenn Temperaturfühler zugeordnet sind) und eine Vollladung in den letzten 24 Stunden. Das Attribut `blocked_by` nennt, was fehlt.
2. Du drückst „Kapazitätstest starten“. Sind die Bedingungen nicht erfüllt, lehnt CellScope ab und sagt warum.
3. Dein eigenes Skript oder deine Automation entlädt den Akku gleichmäßig bis zum unteren Knie.
4. CellScope wertet die Strecke aus, speichert das Ergebnis als Test und löst `cellscope_capacity_measured` aus. Ein vorgemerkter Test verfällt nach 36 Stunden.

Im Sommer ist der Akku warm und wird von der PV am selben oder nächsten Tag wieder voll geladen. Deshalb ist der Test standardmäßig auf diese Monate begrenzt.

## Vollladung sinnvoll

Der Binärsensor „Vollladung sinnvoll“ sagt, wann die nächste Vollladung für Messung und Balancing nützt. CellScope lädt selbst nicht; deine Automation kann auf den Sensor reagieren und entscheidet, ob und wann sie lädt.

| Grund (`reasons`) | Wann |
| --- | --- |
| `never_full` | es wurde noch keine Vollladung aufgezeichnet |
| `balancing` | Balancing-Bedarf „empfohlen“ oder „dringend“ (Zellabweichung am oberen Knie mindestens doppelte Schwelle) |
| `interval` | die letzte Vollladung ist länger her als das Intervall (Vorgabe 14 Tage) |
| `soc_drift` | die Ladestandsanzeige lag bei der letzten Vollladung mindestens 5 % daneben und das halbe Intervall ist vorbei |

Ist der Akku kälter als 5 °C, bleibt der Sensor aus und `blocked_by` enthält `temperature`. Die Gründe stehen trotzdem im Attribut.

Beispiel-Bedingung für eine bestehende Vollladungs-Automation:

```yaml
condition:
  - condition: state
    entity_id: binary_sensor.garage_akku_1_vollladung_sinnvoll
    state: "on"
```

## Ruhestrom

Viele BMS (z. B. Daly) haben eine Totzone und melden kleine Ströme als genau 0 A. Der Eigenverbrauch von Wechselrichter, Laderegler und BMS in der Nacht fehlt dann in der Ah-Zählung, und die gemessene Kapazität fällt zu niedrig aus.

CellScope schätzt diesen Ruhestrom selbst: Zwischen zwei Vollladungen ist der Akku beide Male gleich voll. Die geladene Menge (mal 99 % Coulomb-Wirkungsgrad) muss also der entladenen entsprechen. Was fehlt, wird auf die Zeit mit genau 0 A verteilt. Gezählt wird eine Schätzung nur, wenn der Abstand höchstens 7 Tage beträgt, mindestens 6 Stunden mit 0 A darin liegen und das Ergebnis zwischen 0 und 0,05 C liegt. Der Sensor „Ruhestrom-Vorschlag“ zeigt den Median der letzten fünf Schätzungen, ebenso die Beschreibung im Optionsdialog.

Den Wert übernimmst du selbst in die Option „Ruhestrom“. CellScope verbucht ihn dann nur, solange der Sensor genau 0 A meldet. Gemessene Ströme bleiben unverändert. Die Schätzung enthält auch einen Kalibrierfehler des Stromsensors beim Laden, sie ist also eine Näherung. Ein Shunt (z. B. Victron SmartShunt) als Stromquelle ist genauer.

## Seite in der Seitenleiste

Sobald ein Akku eingerichtet ist, erscheint „CellScope“ in der Seitenleiste. Die Seite zeigt alle Akkus mit Auswahl oben und liest nur:

- Kennzahlen: SoH, aktuelle Zellabweichung, Innenwiderstand, Balancing-Bedarf, auffälligste Zelle, Prognose 80 % SoH.
- Hinweis „Vollladung sinnvoll“ mit Begründung.
- Zellkarte mit einer Kachel pro Zelle (Spannung, Abweichung, Innenwiderstand, Trend über 30 Tage, Status). Ein Tippen zeigt Details und eine Erklärung der Ursache.
- Heatmap des Vorsprungs jeder Zelle bei den letzten 10 Vollladungen.
- Verläufe für Innenwiderstand (Median je Woche), SoH und Zellabweichung am oberen Knie.
- Ereignisliste mit Vollladungen, tiefen Entladungen, Laststufen und Kapazitätsmessungen.

Die Seite aktualisiert sich alle 30 Sekunden und folgt dem hellen oder dunklen Design von Home Assistant.

## Anomalie-Erkennung

Die Regeln oben arbeiten mit festen Schwellen. Die Anomalie-Erkennung ergänzt sie: Sie lernt, wie sich jede Zelle dieses Akkus normalerweise verhält, und meldet, wenn eine Zelle davon abweicht, auch wenn noch keine Schwelle überschritten ist. Sie läuft vollständig lokal, ohne Cloud und ohne zusätzliche Bibliotheken.

Je Zelle werden vier Merkmale verfolgt: Vorsprung am oberen Knie, Abstand am unteren Knie, Innenwiderstand im Vergleich zur mittleren Zelle derselben Messung (so fallen Temperatur und Laststufe heraus) und Selbstentladung. Die letzten 3 Beobachtungen werden mit allen älteren verglichen, über robuste z-Werte (Median und mittlere absolute Abweichung). Ab einem Wert von 3,5 gilt das als Anomalie.

- Bis 11 Vollladungen aufgezeichnet sind, steht der Sensor auf „Lernt noch“ (Attribut `progress_percent`) und der Binärsensor „Anomalie“ auf unbekannt. Es gibt keine Meldungen.
- Danach zeigt der Sensor „Normal“ oder „Anomalie“, das Attribut `anomalies` nennt Zelle, Merkmal, Richtung, alten und neuen Wert.
- Jede neu gefundene Anomalie löst einmal das Ereignis `cellscope_anomaly_detected` aus.
- Auf der Seite gibt es eine eigene Karte, betroffene Zellen sind in der Zellkarte markiert. Die KI-Diagnose bekommt die Befunde mit.

Eine Anomalie ist ein Hinweis, kein Defekt: Nach einem Umbau, einer neuen Zuordnung der Sensoren oder geänderten Schwellen verhält sich der Akku zwangsläufig anders. Die Meldung verschwindet von selbst, sobald das neue Verhalten zur Gewohnheit geworden ist.

## KI-Diagnose

CellScope legt sich auf kein Sprachmodell fest. Es nutzt die AI-Task-Funktion von Home Assistant (`ai_task`), du wählst in den Optionen des Akkus eine beliebige AI-Task-Entität. Ohne gewählte Entität bleibt die KI-Diagnose aus, alles andere läuft mit den Regeln weiter.

Das Sprachmodell bekommt nur verdichtete Kennzahlen, keine Rohdaten: Zellranking und Ursache je Zelle, Innenwiderstand mit Trend, Selbstentladung, Balancing-Bedarf, SoH, SoC-Fehler und die letzten Ereignisse. Zurück kommen eine Kurzfassung, eine Diagnose mit Begründung, eine Empfehlung und die Angabe, ob es einen echten Befund gibt. Das Modell entscheidet nichts und schaltet nichts. Die Antwort kommt in der Sprache deiner Home-Assistant-Installation.

### Einrichten

1. Eine KI-Integration hinzufügen: Einstellungen → Geräte & Dienste → Integration hinzufügen, z. B.
   - lokal: **Ollama** (eigener Ollama-Server im Netz, z. B. mit einem Modell wie Llama oder Qwen),
   - Cloud: **OpenAI**, **Google Generative AI** (Gemini) oder **Anthropic** (API-Schlüssel nötig).
2. Prüfen, dass die Integration eine AI-Task-Entität (`ai_task.…`) anlegt. Falls nicht, auf der Seite der Integration einen Dienst vom Typ „AI Task“ hinzufügen.
3. CellScope → Konfigurieren → „KI-Aufgabe für die Diagnose“ wählen.
4. Mit dem Knopf „KI-Diagnose erstellen“ oder auf der Seite mit „Jetzt erstellen“ die erste Diagnose anstoßen.

Kleine lokale Modelle liefern manchmal keine saubere Struktur. CellScope übernimmt dann den Text als Diagnose ohne Befund-Angabe.

### Ausgaben

- Sensor „KI-Diagnose“: Zustand ist die Kurzfassung, der volle Text, die Empfehlung, `finding`, `severity` und der Zeitpunkt stehen in den Attributen.
- Ereignis `cellscope_ai_diagnosis` nach jeder Diagnose, z. B. für eine Push-Meldung nur bei echten Befunden:

```yaml
triggers:
  - trigger: event
    event_type: cellscope_ai_diagnosis
    event_data:
      finding: true
actions:
  - action: notify.mobile_app_mein_handy
    data:
      title: "{{ trigger.event.data.name }}: KI-Diagnose"
      message: "{{ trigger.event.data.summary }} {{ trigger.event.data.recommendation }}"
```

- Auf der Seite: eigene Karte mit Diagnose, Empfehlung und den Daten, auf denen sie beruht. Admins können dort eine neue Diagnose anstoßen.

Bei einem Cloud-Modell verursacht jede Diagnose Kosten beim Anbieter. Die automatische Diagnose läuft deshalb höchstens einmal pro Stunde und lässt sich in den Optionen abschalten.

## Beispiel: Zusammenfassung nach der Vollladung

```yaml
automation:
  - alias: "CellScope – Zusammenfassung nach Vollladung"
    triggers:
      - trigger: event
        event_type: cellscope_event_recorded
        event_data:
          type: upper_knee
    actions:
      - action: notify.notify
        data:
          title: "{{ trigger.event.data.name }}: Vollladung ausgewertet"
          message: >
            Zelle {{ trigger.event.data.first_cell }} lag vorn,
            Abweichung {{ trigger.event.data.peak_spread_mv }} mV.
            {% if trigger.event.data.conspicuous_cells %}
            Auffällig: Zelle {{ trigger.event.data.conspicuous_cells | join(', ') }}
            ({{ trigger.event.data.most_conspicuous_cause }}).
            {% endif %}
```

Das Ereignis enthält `config_entry_id`, `name`, `type` (`upper_knee` oder `lower_knee`), `start`, `end`, `first_cell`, `ranking` (die ersten drei Zellen), `peak_spread_mv`, `most_conspicuous_cell`, `most_conspicuous_cause` und `conspicuous_cells`.

## Datenaktualisierung

CellScope fragt keine Geräte ab. Es reagiert auf Zustandsänderungen der gewählten Sensoren, fasst sie in Abständen von 2 Sekunden zusammen und liest die Werte zusätzlich alle 30 Sekunden, damit ruhige Abschnitte genug Messpunkte haben.

## Bekannte Einschränkungen

- Die Genauigkeit hängt davon ab, wie oft dein BMS neue Zellwerte liefert.
- Zellspannungen und Strom kommen oft nicht exakt gleichzeitig an. Die Innenwiderstandsmessung mittelt deshalb je 60 Sekunden vor und nach einer Laststufe und lässt 45 Sekunden Einschwingzeit aus. Sie braucht Laststufen, bei denen der Strom davor und danach ruhig bleibt, z. B. wenn der Wechselrichter zu- oder abschaltet.
- Der gemessene Innenwiderstand enthält Verbinder und Polarisation. Er taugt für den Vergleich der Zellen und den Trend, nicht als Datenblattwert.
- Die Selbstentladung zeigt sich im flachen Bereich der LiFePO4-Kennlinie kaum in der Spannung. Am aussagekräftigsten sind Ruhephasen bei hohem Ladestand.
- Das untere Knie (Vorgabe 3,10 V) liegt nicht exakt bei 0 %. Die gemessene Kapazität liegt deshalb etwas unter der wahren. Für den Trend zählt, dass die Schwellen gleich bleiben.
- Die Ah-Zählung summiert den Fehler des Stromsensors. Strecken über 7 Tage werden verworfen, Lücken über 5 Minuten nicht mitgezählt.
- Im flachen Bereich der LiFePO4-Kennlinie sagen Zellspannungen wenig über den Zustand aus. Deshalb wertet CellScope vor allem die Knie aus.

## Fehlerbehebung

| Problem | Ursache und Lösung |
| --- | --- |
| Sensoren zeigen „Unbekannt“ | Mindestens eine Zellspannung oder der Strom ist unbekannt. Im Protokoll steht dann „Quellwerte für … fehlen“. Prüfe die Quell-Entitäten, z. B. ob die BMS-Verbindung steht. |
| Es werden keine Ereignisse aufgezeichnet | Das obere Knie wird nicht erreicht. Prüfe die Schwelle in den Optionen (LiFePO4: 3,40 V) und ob der Akku wirklich voll geladen wird. |
| Kein Innenwiderstand | Es gab noch keine Laststufe über der Mindest-Laststufe mit ruhigem Strom davor und danach. Senke die Mindest-Laststufe in den Optionen, z. B. auf 0,1 C. |
| Strom hat das falsche Vorzeichen | Option „Stromrichtung umkehren“ einschalten. Laden muss positiv sein. |
| Seite fehlt in der Seitenleiste | Nach dem Update Home Assistant neu starten und den Browser neu laden. Die Seite erscheint erst, wenn mindestens ein Akku eingerichtet ist. |
| KI-Diagnose meldet „nicht geladen“ | Es ist keine KI-Integration eingerichtet oder ihre AI-Task-Entität fehlt, siehe „KI-Diagnose“. |
| Ein Zellwert im BMS bricht kurz ein, CellScope zeigt ihn nicht | Gewollt. Einzelne Ausreißer einer Zelle, die sich nicht 90 s lang bestätigen, werden verworfen. Anzahl und letzter Ausreißer stehen in den Diagnosedaten. |
| Strom zeigt in Ruhe genau 0 A, obwohl die Spannung fällt | Totzone des BMS. Option „Ruhestrom“ setzen, siehe „Ruhestrom“, oder einen Shunt als Stromquelle verwenden. |
| Anomalie-Erkennung lernt sehr lange | Sie braucht 11 Vollladungen über das obere Knie. |

Für weitere Hilfe die Diagnosedaten herunterladen (Gerät → Diagnose herunterladen) und mit dem Protokoll in einem [Issue](https://github.com/sonic1772/ha-cellscope/issues) anhängen. Für ausführliche Protokolle in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.cellscope: debug
```

## Entfernen

Einstellungen → Geräte & Dienste → CellScope → Eintrag löschen. Der gespeicherte Ereignisspeicher wird mit dem Eintrag entfernt.

## Geplant

Aufnahme in die Standardliste von HACS.

## Lizenz

MIT, siehe [LICENSE](LICENSE).
