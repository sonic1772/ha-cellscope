# CellScope

<img src="custom_components/cellscope/brand/icon.png" width="96" align="right" alt="CellScope Icon">

CellScope ist eine Home-Assistant-Integration zur Zell- und Alterungsanalyse von Akkus. Sie liest vorhandene Sensoren deines BMS (z. B. Daly über serialbattery, JK, JBD, Seplos über ESPHome) und erkennt, welche Zellen schwächeln, ob Balancing nötig ist und wie stark der Akku altert.

CellScope steuert nichts. Es beobachtet nur und speichert Messereignisse dauerhaft, unabhängig von der Aufbewahrungszeit des Recorders.

## Funktionen (Stufe 1)

- Beliebige Akkugrößen: 4 bis 32 Zellen in Reihe, Kapazität frei einstellbar, Zellchemie LiFePO4, NMC oder LTO.
- Beliebig viele Akkus: jeder Akku ist ein eigener Eintrag mit eigenem Gerät und eigenem Speicher.
- Live-Werte: Zellabweichung, mittlere Zellspannung, höchste und niedrigste Zelle, Abweichung jeder Zelle vom Mittel.
- Ereigniserkennung: Ladungen über das obere Knie und Entladungen unter das untere Knie werden mit dem Verlauf aller Zellen gespeichert, inklusive 10 Minuten Vorlauf.
- Führende Zelle oben und unten aus dem letzten Ereignis.
- Diagnosedaten zum Herunterladen.

## Installation

1. In HACS unter „Benutzerdefinierte Repositories“ dieses Repository als Integration hinzufügen.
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

Für einen weiteren Akku die Integration einfach noch einmal hinzufügen. Akkugröße und Zuordnung lassen sich später über „Neu konfigurieren“ ändern.

### Optionen

| Option | Vorgabe LiFePO4 | Bedeutung |
| --- | --- | --- |
| Oberes Knie | 3,40 V | ab hier wird ein Ladeereignis aufgezeichnet |
| Unteres Knie | 3,10 V | darunter wird ein Entladeereignis aufgezeichnet |
| Ruhestrom-Grenze | 0,5 A | Ströme darunter gelten als Ruhe |
| Mindest-Laststufe | 0,15 C | für die spätere Innenwiderstandsmessung |
| Stromrichtung umkehren | aus | falls dein BMS beim Laden negativen Strom meldet |

## Datenaktualisierung

CellScope fragt nichts ab. Es reagiert auf Zustandsänderungen der gewählten Sensoren und fasst sie in Abständen von 2 Sekunden zusammen.

## Bekannte Einschränkungen

- Die Genauigkeit hängt davon ab, wie oft dein BMS neue Zellwerte liefert.
- Zellspannungen und Strom kommen oft nicht exakt gleichzeitig an.
- Im flachen Bereich der LiFePO4-Kennlinie sagen Zellspannungen wenig über den Zustand aus. Deshalb wertet CellScope vor allem die Knie aus.

## Entfernen

Einstellungen → Geräte & Dienste → CellScope → Eintrag löschen. Der gespeicherte Ereignisspeicher wird mit dem Eintrag entfernt.

## Geplant

Zellranking mit Ursachentrennung, Innenwiderstand, Balancing-Statistik, Selbstentladung, SoH und Prognose, eigene Seitenleisten-Seite, optionale KI-Diagnose über `ai_task`.

## Lizenz

MIT, siehe [LICENSE](LICENSE).
