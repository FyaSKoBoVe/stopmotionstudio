# StopMotion Studio

StopMotion Studio è un'applicazione desktop per creare animazioni stop motion
partendo da scatti acquisiti con una fotocamera o da immagini già esistenti.
Consente di organizzare i fotogrammi in una timeline, controllare il movimento
con l'Onion Skin e i Motion Path, comporre scene, aggiungere audio e generare
un video o una GIF.

L'interfaccia è realizzata con Python e Qt (PySide6). Il progetto è pensato per
un flusso di lavoro non distruttivo: le immagini originali vengono conservate,
mentre correzioni, impostazioni e organizzazione della sequenza sono salvate
separatamente nel progetto.

## Funzionalità principali

### Acquisizione e fotogrammi

- Rilevamento e connessione a sorgenti video supportate, con acquisizione
  manuale o a intervalli.
- Regolazioni della webcam, quando supportate dal dispositivo, tra cui
  risoluzione, luminosità, contrasto e specchiatura.
- Supporto opzionale per fotocamere DSLR e mirrorless compatibili con gPhoto2.
- Importazione di sequenze di immagini nei formati JPG/JPEG, PNG, BMP, TIFF e
  WebP.
- Inserimento di nuovi scatti o immagini dopo il fotogramma selezionato,
  riordino tramite trascinamento, duplicazione ed eliminazione dei fotogrammi.

### Anteprima e timeline

- Anteprima animata dell'intera sequenza o della sola scena selezionata.
- Controlli per spostarsi tra i fotogrammi, saltare di circa un secondo e
  regolare zoom e posizione della timeline.
- Centratura del fotogramma selezionato durante la navigazione e la
  riproduzione.
- Durata regolabile per fotogramma e frequenza di riproduzione (FPS)
  configurabile per progetto.
- Righello temporale con tempi e riferimenti ai fotogrammi; le tracce audio
  condividono la scala della timeline.

### Onion Skin e Motion Path

- Sovrapposizione di fotogrammi precedenti e successivi con opacità e colori
  configurabili.
- Modalità di confronto affiancato, differenza tra immagini e fusione
  comparativa.
- Griglia dei terzi, vettori di movimento e allineamento automatico delle
  immagini vicine. L'allineamento modifica solo la visualizzazione, non i file
  originali.
- Creazione di più Motion Path sopra l'immagine, con nodi, curve Bézier,
  modifica e selezione dei tracciati. È possibile mostrare tutte le curve
  insieme o scegliere singolarmente quali visualizzare.

### Scene e transizioni

- Raggruppamento dei fotogrammi consecutivi in scene e riordino delle scene.
- Riproduzione di una singola scena, rinomina e cambio colore, divisione o
  unione di scene.
- Rimozione di una scena lasciando intatti i suoi fotogrammi, per poterli
  organizzare nuovamente.
- Importazione ed esportazione di scene autonome nel formato
  `.stopmotion-scene`, comprensive delle immagini utilizzate.
- Transizioni tra scene: dissolvenza incrociata, dissolvenza al nero, tendina
  da sinistra o taglio diretto. La durata può sovrapporsi alle scene oppure
  essere aggiunta alla durata totale del video.

### Immagini, audio ed esportazione

- Editor immagini per applicare regolazioni e trasformazioni ai fotogrammi
  senza sostituire gli originali.
- Strumento di analisi del flicker per individuare e correggere variazioni
  d'esposizione nella sequenza.
- Importazione e registrazione audio, gestione di più tracce e modifica di
  posizione, taglio, volume e dissolvenze.
- Esportazione video in MP4, MOV o AVI e animazioni GIF; la sequenza di
  immagini può essere esportata separatamente.
- Configurazione di codec, risoluzione, FPS, qualità, bitrate, proporzioni e
  audio nei formati compatibili.
- Preferenze per tema, FPS e dimensioni predefinite, oltre a cronologia
  annullabile per le modifiche supportate e recupero dei dati autosalvati.

## Requisiti

- Python 3.11 o superiore.
- FFmpeg e FFprobe installati e raggiungibili tramite `PATH` per esportare
  video e utilizzare le funzioni che li richiedono. Non sono inclusi nel
  pacchetto PyInstaller.
- Per l'acquisizione, una fotocamera o una sorgente supportata dal sistema e
  dai driver disponibili.
- gPhoto2 è opzionale e serve per fotocamere compatibili su Linux/macOS.
- La registrazione audio richiede un dispositivo di ingresso audio supportato
  dal sistema.

## Installazione per lo sviluppo

Clona o scarica il repository e crea un ambiente virtuale nella cartella del
progetto:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Su Windows, attiva l'ambiente con:

```powershell
.venv\Scripts\Activate.ps1
```

Installa FFmpeg separatamente seguendo le istruzioni del sistema operativo e
verifica che `ffmpeg` e `ffprobe` siano disponibili nel `PATH`.

## Avvio

Dalla radice del repository, con l'ambiente virtuale attivo:

```bash
python main.py
```

È disponibile anche l'avvio come modulo:

```bash
python -m stopmotionstudio
```

Dopo l'installazione in modalità editable è inoltre disponibile il comando:

```bash
stopmotionstudio
```

## Flusso di lavoro

1. Crea un progetto da **File → Nuovo progetto** oppure aprine uno esistente.
2. Collega una fotocamera dal pannello **Fotocamera**, oppure importa immagini
   dal menu **Progetto**.
3. Acquisisci i fotogrammi e usa la timeline per riordinarli, regolarne la
   durata e controllare l'animazione.
4. Attiva l'Onion Skin per confrontare i fotogrammi vicini e usa i Motion Path
   per annotare traiettorie e movimenti.
5. Seleziona fotogrammi consecutivi per creare scene; imposta, se necessario,
   transizioni e tracce audio.
6. Usa l'anteprima per controllare la sequenza o una scena e scegli
   **Esporta → Esporta animazione…** per creare il risultato finale.

Per una guida operativa dettagliata ai menu, ai controlli e ai passaggi per
scene, audio e transizioni, consulta il [manuale utente](stopmotionstudio/manuale_utente.md),
accessibile anche dall'applicazione.

## Progetti e file

Un progetto è una cartella contenente il file descrittivo
`project.stopmotion.json` e le risorse della sequenza. Tra le cartelle
utilizzate ci sono:

| Cartella | Contenuto |
|---|---|
| `originals/` | Immagini originali dei fotogrammi. |
| `previews/` | Anteprime e miniature usate nell'interfaccia. |
| `corrections/` | Versioni corrette o modificate, quando presenti. |
| `audio/` | File audio associati al progetto. |
| `temp/` | Dati temporanei e autosalvataggio per il recupero. |
| `exports/` | Destinazione predefinita/area per i file esportati. |

Il file JSON contiene, tra le altre informazioni, FPS, dimensioni, durata e
ordine dei fotogrammi, scene, transizioni, tracce audio e dati dei Motion Path.
Per trasferire o archiviare un progetto, conserva l'intera cartella invece del
solo file JSON. Le scene esportate singolarmente usano il file
`.stopmotion-scene`.

Le preferenze dell'applicazione e i log sono salvati al di fuori della cartella
del progetto. I log si trovano in `~/.stopmotionstudio/stopmotionstudio.log`.

## Test

Installa le dipendenze di sviluppo con `python -m pip install -e ".[dev]"` e
lancia la suite dalla radice del repository:

```bash
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

Su Windows, se l'ambiente non richiede la modalità offscreen:

```powershell
python -m pytest -q
```

## Creazione del pacchetto

PyInstaller è incluso nelle dipendenze opzionali di sviluppo. Per creare il
pacchetto dalla radice del repository:

```bash
pyinstaller stopmotionstudio.spec
```

L'output viene creato in `dist/StopMotionStudio/`. FFmpeg e FFprobe devono
essere installati separatamente e disponibili nel `PATH` anche quando si usa
il pacchetto generato.

## Struttura del codice

```text
stopmotionstudio/
├── app.py                 # Bootstrap dell'applicazione
├── core/                  # Progetti, acquisizione, playback, audio ed export
├── ui/                    # Finestra principale, timeline e dialoghi
├── resources/             # Icone e risorse dell'applicazione
└── manuale_utente.md      # Guida operativa
tests/                     # Test automatici
main.py                    # Avvio dal repository
pyproject.toml             # Metadati e dipendenze Python
stopmotionstudio.spec      # Configurazione PyInstaller
```

## Problemi comuni

- **FFmpeg o FFprobe non trovati:** installali e controlla che i comandi
  `ffmpeg` e `ffprobe` funzionino da un nuovo terminale.
- **Fotocamera non visibile:** premi **Rileva dispositivi**, verifica cavo,
  permessi e driver e chiudi le altre applicazioni che potrebbero usarla.
- **Controlli DSLR/mirrorless non disponibili:** verifica la compatibilità
  della fotocamera e l'installazione di gPhoto2; le opzioni dipendono dal
  modello.
- **Transizione non esportabile:** controlla che le scene siano adiacenti e
  che la durata disponibile nei fotogrammi sia sufficiente per la transizione.
- **Nessun audio nella GIF:** è normale, perché il formato GIF non supporta
  l'audio.
