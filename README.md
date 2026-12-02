# Donovia Dividend-Skrooge
Hobby-Projekt zur Dividenden-Auswertung / -Verwaltung
# Donovia Dividend-Skrooge

Ein privates **Hobby-Projekt** zur übersichtlichen Auswertung, Aufbereitung und Verwaltung von Dividendenzahlungen im Zusammenspiel mit **Skrooge**.

Das Projekt befindet sich in aktiver Freizeit-Entwicklung (aktueller Stand: **v0.1.0**) und richtet sich an Linux-Anwender, die ihre Erträge und Depot-Ausschüttungen lokal und unkompliziert im Blick behalten möchten.

---

## Funktionsübersicht

- **Dividenden-Auswertung:** Strukturierte Übersicht über eingegangene und geplante Dividendenzahlungen.
- **Skrooge-Integration:** Ergänzung und Weiterverarbeitung bestehender Finanz- und Kontodaten rund um Skrooge.
- **Einfache Paketinstallation:** Bereitstellung als fertiges RPM-Paket für Fedora sowie als klassisches Quellcode-Archiv.
- **Schlanker Workflow:** Lokal nutzbar ohne externe Cloud-Dienste oder Abonnements.

---

## Screenshots

Einblicke in die aktuelle Version (`0.1.0`):

### Hauptansicht & Übersicht
![Hauptansicht von dividenden-skrooge](1.png)

### Detailansicht & Auswertung
![Detailansicht](2.png)

### Weitere Ansichten
![Ansicht 3](3.png)

![Ansicht 4](4.png)

---

## Download & Installation

Die aktuellen Installationspakete stehen auf der **[Releases-Seite](https://github.com/hermit7249/dividenden-skrooge/releases)** zum Download bereit:

- **`dividenden-skrooge-0.1.0-1.fc45.noarch.rpm`** – Fertiges Installationspaket für Fedora (`noarch`)
- **`dividenden-skrooge-0.1.0.tar.gz`** – Quellcode- und Projektarchiv

### Installation unter Fedora (RPM)

1. Lade die Datei `dividenden-skrooge-0.1.0-1.fc45.noarch.rpm` aus dem [aktuellen Release](https://github.com/hermit7249/dividenden-skrooge/releases/tag/v0.1.0) herunter.
2. Installiere das Paket im Terminal über `dnf`:
   ```bash
   sudo dnf install ./dividenden-skrooge-0.1.0-1.fc45.noarch.rpm
