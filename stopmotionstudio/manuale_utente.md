# Manuale utente — StopMotion Studio

## 1. Avvio e progetto

All'avvio viene mostrata la finestra principale. Crea un progetto da **File → Nuovo progetto** oppure aprine uno esistente da **File → Apri progetto…**. I progetti recenti sono disponibili nel menu File. Salva con **File → Salva** o `Ctrl+S`; **Salva con nome…** crea una copia in un'altra cartella.

Un progetto contiene la sequenza di fotogrammi, le impostazioni, le scene e le tracce audio. Le modifiche vengono autosalvate, ma è comunque consigliato salvare il progetto prima di chiuderlo.

## 2. Interfaccia

- **Centro:** anteprima dell'immagine e timeline.
- **Pannello Progetto:** fotogramma selezionato, durata, FPS, dimensioni e velocità di anteprima.
- **Pannello Fotocamera:** scelta della sorgente, controlli webcam, acquisizione, onion skin e Motion Path.
- **Menu:** comandi di progetto, modifica, audio, esportazione e visualizzazione.

## 3. Acquisire fotogrammi

1. Crea o apri un progetto.
2. Nel pannello **Fotocamera**, premi **Rileva dispositivi**, seleziona la sorgente e premi **Connetti**.
3. Premi **Scatta** per acquisire un fotogramma. La barra spaziatrice attiva lo stesso comando.
4. **Annulla ultimo scatto** rimuove l'ultimo fotogramma acquisito.

Per una sequenza automatica, seleziona **Scatto programmato**, imposta l'intervallo e premi **Inizia Scatti Aut.**. Il pulsante diventa **STOP** durante l'acquisizione; premilo di nuovo per fermarla.

Per una webcam si possono regolare risoluzione, luminosità, contrasto e specchiatura, se supportati dal dispositivo. Con DSLR o mirrorless la disponibilità dei controlli dipende da gPhoto2 e dalla fotocamera.

## 4. Importare e ordinare immagini

Usa **Progetto → Importa immagini…** per aggiungere una sequenza di immagini al progetto. Nella timeline:

- seleziona un fotogramma per visualizzarlo;
- trascina le miniature per cambiarne l'ordine;
- seleziona più fotogrammi con i normali comandi di selezione e usa il menu contestuale per copiare, tagliare, duplicare o eliminare;
- modifica la durata del fotogramma selezionato dal pannello Progetto.

La durata visualizzata dipende dalla durata del fotogramma e dagli FPS del progetto.

## 5. Timeline e anteprima

I controlli in alto nella timeline permettono di spostarsi tra i fotogrammi:

| Pulsante | Funzione |
|---|---|
| `⏮` | Vai al primo fotogramma. |
| `−1s` | Indietro di un secondo, cioè del numero di fotogrammi corrispondente agli FPS del progetto. |
| `◀` | Seleziona il fotogramma precedente. |
| `▶` | Avvia l'anteprima animata dal fotogramma selezionato. |
| `■` | Ferma l'anteprima e torna al primo fotogramma. |
| `▶|` | Seleziona il fotogramma successivo. |
| `+1s` | Avanti di un secondo, cioè del numero di fotogrammi corrispondente agli FPS del progetto. |
| `⏭` | Vai all'ultimo fotogramma. |

Play è anche disponibile nei menu **Timeline** e **Visualizza** e nella barra degli strumenti. `F5` avvia l'anteprima. Le frecce sinistra/destra selezionano il fotogramma precedente/successivo.

Il cursore sotto le miniature sposta la timeline; puoi anche trascinare con il tasto centrale del mouse per scorrere i fotogrammi (il tasto sinistro continua a spostarli). Il fotogramma corrente resta centrato quando lo selezioni e durante la riproduzione; trascinando la timeline, il fotogramma al centro diventa quello corrente. Alle estremità viene aggiunto spazio vuoto per mantenere centrati anche il primo e l'ultimo fotogramma. Lo zoom in alto va dalla panoramica fino a circa quattro fotogrammi visibili. Il righello mostra i secondi e, quando lo spazio lo consente, il numero e il tempo d'inizio di ogni fotogramma; passa il puntatore su una tacca per vedere anche la durata esatta del fotogramma. Il righello, le miniature e le tracce audio condividono la stessa scala temporale. Gli FPS definiscono quanti fotogrammi sono riprodotti in un secondo; la durata personalizzata di ogni fotogramma modifica il tempo corrispondente.

## 6. Onion Skin e Motion Path

Attiva **Onion Skin** nel pannello Fotocamera per sovrapporre i fotogrammi vicini al fotogramma corrente. Puoi regolare il numero (fino a tre fotogrammi precedenti) e l'opacità dei fotogrammi precedenti e successivi e i colori. Le modalità **Confronto affiancato**, **Differenza immagini** e **Fusione comparativa** sono alternative: la fusione usa il cursore per bilanciare il fotogramma corrente con la media dei fotogrammi precedenti selezionati. Nel confronto affiancato, i Motion Path vengono sovrapposti a entrambe le immagini e ridimensionati in base all'area effettiva di ciascun fotogramma. La **Griglia dei terzi** aiuta a comporre l'inquadratura; i **Vettori di movimento** indicano la direzione dello spostamento rispetto al fotogramma precedente. **Allineamento automatico** corregge visivamente piccoli spostamenti o rotazioni della fotocamera e non modifica i file originali. Se l'allineamento non riesce, il fotogramma viene mostrato senza correzione.

Nel pannello **Motion Path**, attiva **Mostra tracciato** e clicca sull'immagine per disegnare i punti; una freccia sull'ultimo punto indica la direzione. Il clic destro termina il disegno. Usa l'elenco **Curve visibili** per scegliere quali tracciati mostrare; **Tutte** e **Nessuna** attivano o nascondono rapidamente l'intero gruppo. La visibilità non elimina i tracciati né cambia quello selezionato per la modifica. I tracciati esistenti sono bloccati per evitare modifiche accidentali: clicca un tracciato o un suo nodo per selezionarlo ed entrare subito in modalità modifica. In questa modalità puoi trascinare i nodi, spostare l'intero tracciato trascinando la curva, inserire un punto cliccando sulla curva o aggiungerne uno in un'altra posizione dell'immagine. Clicca con il tasto destro fuori dal tracciato per bloccarlo e nascondere i nodi. Con **Curve Bézier** puoi regolare la forma curva. Puoi creare più tracciati con **Nuovo tracciato**; i nodi si eliminano con il clic destro.

## 7. Scene e transizioni

Una scena raggruppa almeno due fotogrammi consecutivi:

1. Seleziona i fotogrammi consecutivi nella timeline.
2. Apri il menu contestuale e scegli **Crea scena dalla selezione**, quindi inserisci il nome.
3. Ripeti per creare la scena successiva.
4. Fai clic destro su un fotogramma della scena iniziale e scegli **Transizione dopo…**.
5. Seleziona l'effetto, la durata e il comportamento della durata del video.

Per preparare una scena nuova dopo l'ultimo fotogramma, premi **Crea scena in coda…** nel pannello **Scene** e assegnale un nome. La scena viene selezionata anche se è ancora vuota; le acquisizioni successive vengono aggiunte in coda e assegnate automaticamente a quella scena. Dopo il primo scatto, continua ad acquisire normalmente: ogni nuovo fotogramma resterà nella scena.

Il pannello **Scene** mostra ogni scena con il conteggio dei fotogrammi e la durata. Sotto ogni scena, una freccia indica la scena successiva e specifica se il passaggio è diretto oppure usa una transizione. Sulla timeline, il bordo del fotogramma finale di ciascuna scena evidenzia il collegamento: turchese per il taglio diretto e viola con sigla dell'effetto per una transizione; passa il puntatore sul fotogramma per vedere il nome della scena di destinazione. Seleziona una scena nell'elenco per selezionare i relativi fotogrammi nella timeline; **Deseleziona scena** rimuove la selezione della scena senza cancellarla. Con una scena selezionata, **Riproduci** ne riproduce solo i fotogrammi; senza una scena selezionata riproduce l'intera sequenza. Durante l'anteprima si entra in modalità visualizzazione e il pulsante di scatto viene disabilitato; al termine si torna alla modalità inserimento fotogramma. **Importa scena** e **Salva scena** caricano o salvano un file autonomo `.stopmotion-scene`, comprensivo dei file immagine e delle correzioni usate dalla scena. Puoi importare immagini o acquisire nuovi scatti subito dopo il fotogramma corrente; se questo appartiene a una scena, i nuovi fotogrammi ne fanno parte. Dal menu contestuale della timeline scegli **Elimina fotogramma/selezione** per rimuovere il fotogramma corrente o tutti quelli selezionati. Le anomalie sono indicate con **[!]** e spiegate nel suggerimento della scena; il riepilogo segnala i fotogrammi senza scena o assegnati a una scena inesistente. Questi fotogrammi sono evidenziati nella timeline. Dal menu contestuale del pannello puoi rinominare o cambiare il colore della scena, dividerla dopo il fotogramma corrente o unirla alla successiva. Dal menu contestuale della timeline puoi estendere una scena a un fotogramma adiacente non assegnato o restringerla da un bordo; una scena deve mantenere almeno due fotogrammi. Puoi anche trascinare fotogrammi selezionati su un fotogramma di un'altra scena per trasferirli: la selezione deve appartenere a una sola scena e lasciare contigui gli intervalli coinvolti. La raccolta include **dissolvenza incrociata**, **dissolvenza al nero**, **tendina da sinistra** e **nessuna**. Nella finestra **Transizione**, scegli l'effetto e premi **Riproduci anteprima** per vedere l'animazione tra l'ultimo fotogramma della scena e il primo della successiva; la transizione viene comunque renderizzata durante l'esportazione. Se lasci deselezionato **Aggiungi la durata della transizione al video**, la transizione si sovrappone alle scene e la durata totale resta invariata; se lo selezioni, la durata della transizione viene aggiunta al video. Le tracce audio mantengono le posizioni impostate nella timeline. Nella modalità sovrapposta, se le scene sono troppo brevi, l'esportazione segnala un errore: riduci la durata dell'effetto o aumenta la durata dei fotogrammi.

Puoi riordinare le scene trascinandole nell'elenco: i rispettivi gruppi di fotogrammi si spostano nello stesso ordine nella sequenza. Fai clic destro su una scena e scegli **Elimina scena (mantieni fotogrammi)** per rimuovere solo la scena e lasciare i suoi fotogrammi liberi. Seleziona poi fotogrammi liberi consecutivi nella timeline e crea una nuova scena per ricomporli.

Puoi eliminare anche singoli fotogrammi appartenenti a una scena: conteggio e durata si aggiornano automaticamente. La scena resta finché contiene almeno un fotogramma; quando elimini l'ultimo, la scena viene rimossa.

## 8. Audio

Apri **Audio → Apri Audio Studio** per importare, registrare, riordinare o rimuovere tracce e modificare posizione, tagli, volume e dissolvenze.

Le tracce sono mostrate sotto i fotogrammi:

- trascina la maniglia centrale in alto per spostare una clip;
- trascina le maniglie alle estremità per rifilare l'inizio o la fine;
- seleziona una clip e usa **Dividi al cursore** per tagliarla alla posizione corrente;
- imposta **Fade in** e **Fade out** nei campi della timeline o trascina le relative maniglie sulla clip.

L'anteprima audio segue la posizione corrente quando è disponibile una traccia attiva. In esportazione vengono combinate le tracce del progetto; il formato GIF non supporta l'audio.

## 9. Esportazione

Scegli **Esporta → Esporta animazione…** e imposta formato, codec, risoluzione, FPS, qualità, rapporto d'aspetto e destinazione. Sono disponibili MP4, MOV, AVI e GIF. Le transizioni configurate fra scene sono incluse nel video esportato.

Per MP4/MOV/AVI sono necessari FFmpeg e FFprobe disponibili nel `PATH`. La GIF non contiene audio. La sequenza di immagini può essere esportata separatamente dal menu Esporta.

## 10. Salvataggio, recupero e scorciatoie

| Scorciatoia | Azione |
|---|---|
| `Ctrl+S` | Salva il progetto. |
| `Ctrl+Z` | Annulla la modifica supportata più recente. |
| `Ctrl+Y` | Ripristina la modifica annullata. |
| `Spazio` | Scatta o avvia/ferma gli scatti programmati. |
| `F5` | Avvia l'anteprima. |
| `←` / `→` | Fotogramma precedente / successivo. |
| `Canc` | Elimina la selezione. |

Se l'applicazione rileva un autosalvataggio più recente del progetto, può proporre il recupero all'apertura. I progetti recenti sono elencati nel menu File.

## 11. Risoluzione dei problemi

- **La fotocamera non compare:** premi Rileva dispositivi, controlla il collegamento e verifica che un'altra applicazione non stia usando il dispositivo.
- **La fotocamera è connessa ma non acquisisce:** controlla la sorgente selezionata e il messaggio di stato nel pannello Fotocamera.
- **L'esportazione non parte:** verifica che FFmpeg e FFprobe siano installati e raggiungibili dal `PATH`, e che la cartella di destinazione sia scrivibile.
- **Una transizione non viene esportata:** assicurati che le scene siano consecutive e che la scena successiva sia stata creata; riduci la durata dell'effetto se le scene sono troppo brevi.
- **Non si sente audio nella GIF:** è previsto; il formato GIF non supporta l'audio.
