# Changelog

## 0.7.0 – erster Release (Vorabversion)

CellScope analysiert Zellen und Alterung beliebiger Akkus aus vorhandenen BMS-Sensoren. Es steuert nichts.

### Stufe 7: Anomalie-Erkennung und Release
- Lokale Anomalie-Erkennung mit robusten z-Werten je Zelle (Vorsprung oben, Abstand unten, relativer Innenwiderstand, Selbstentladung), Lernphase bis 11 Vollladungen
- Sensor „Anomalie-Erkennung“, Binärsensor „Anomalie“, Ereignis `cellscope_anomaly_detected`, Karte auf der Seite, Übergabe an die KI-Diagnose
- Protokoll, wenn Quellwerte fehlen und wenn sie zurückkehren
- Icons für alle Entitäten, Abschnitt Fehlerbehebung, Quality Scale Gold

### Stufe 6: KI-Diagnose (0.6.0)
- Diagnose über `ai_task` mit frei wählbarem lokalem oder Cloud-Modell, ohne Auswahl aus
- Sensor, Knopf, Ereignis `cellscope_ai_diagnosis`, Karte auf der Seite

### Stufe 5: Seitenleisten-Seite (0.5.0)
- Seite „CellScope“ mit Kennzahlen, Zellkarte, Heatmap, Verläufen und Ereignisliste
- Binärsensor „Vollladung sinnvoll“ mit Begründung

### Stufe 4: Kapazität und Lebensdauer (0.4.0)
- Kapazität und SoH zwischen Vollladung und unterem Knie, SoC-Fehler, Belastung, Prognose 80 % SoH
- Begleiteter Kapazitätstest mit Jahreszeit- und Temperaturprüfung

### Stufe 3: Innenwiderstand, Balancing, Selbstentladung (0.3.0)
- Innenwiderstand je Zelle aus Laststufen, Balancing-Statistik, Drift in Ruhephasen

### Stufe 2: Zellranking und Ursache (0.2.0)
- Rang oben und unten, Trennung Kapazität/Ungleichgewicht, Status je Zelle, Reparatur-Eintrag

### Stufe 1: Sammeln (0.1.0)
- Einrichtungsdialog für beliebige Akkugrößen und mehrere Akkus, Ereigniserkennung am oberen und unteren Knie, eigener Speicher
