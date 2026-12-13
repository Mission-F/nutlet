<p align="center"><img src="docs/nutlet-icon.svg" width="96" alt="Icona di Nutlet"></p>

<h1 align="center">Nutlet</h1>

**Un pannello web minuscolo e curato per il tuo UPS, basato su [NUT (Network UPS Tools)](https://networkupstools.org/).**
Usa circa **1 MB di RAM**: la pagina e i grafici li disegna il tuo browser, non il server.

*[Read in English](README.md)*

![Nutlet, tema scuro](docs/overview.jpg)

![Nutlet, tema chiaro](docs/overview-light.jpg)

![Blackout](docs/outage.jpg)

## L'idea: leggero *e* completo

Nutlet nasce da due obiettivi che di solito si escludono a vicenda:

1. **Leggerezza.** Un monitor per l'UPS resta acceso 24 ore su 24 sulla stessa macchina che protegge, quindi deve costare praticamente nulla: circa 1 MB di RAM, nessun runtime, nessun database, nessuna compilazione.
2. **Completezza.** Essere piccolo non è una scusa per mostrare meno. Ci sono tutti i dati che l'UPS comunica, e in più:
   - storico e grafici;
   - eventi;
   - piano di spegnimento;
   - computer collegati;
   - un test batteria con un esito chiaro;
   - un'interfaccia comprensibile anche senza conoscere NUT.

Il trucco è dividere il lavoro: il server raccoglie solo i numeri, il browser disegna.

## Perché

La maggior parte dei pannelli per NUT richiede Node.js, Python, PHP o un database: oltre 100 MB di RAM per mostrare pochi numeri.
Nutlet usa solo **busybox**:

- `nc` e `awk` leggono il server NUT ogni 10 secondi;
- scrivono pochi piccoli file statici: lo stato attuale in JSON, storico ed eventi in CSV;
- `busybox httpd` li serve;
- il browser disegna tutto il resto: indicatori, grafici, tema chiaro o scuro.

Su TrueNAS SCALE il container usa circa **1,2 MiB di RAM** e lo 0% di CPU.

## Cosa mostra

- **Lo stato in parole semplici**: da rete, a batteria, test in corso, batteria scarica, bypass, sovraccarico, batterie da sostituire.
- **Il flusso di energia dal vivo**, in una scena isometrica moderna come nelle app delle batterie domestiche:
  - la torre dell'UPS ha la batteria che si illumina dentro, fino al livello di carica;
  - la rete arriva da sinistra e il rack dei server è a destra;
  - linee sottili con la luce che scorre nella direzione della corrente, ciascuna con il suo colore: rete azzurra, carico blu, batteria verde quando si carica e arancione quando alimenta;
  - se manca la rete, la sua linea diventa rossa e la batteria prende il posto della rete;
  - etichette minimali con i valori dal vivo, e la scena che cambia tinta in base allo stato.
- **Tema scuro e chiaro** curati, in stile app.
- **Gli indicatori**: carica, carico in watt stimati, temperatura. Sugli UPS Megatec/Q1 (`nutdrv_qx`, `blazer_*`), che danno una carica inaffidabile, la carica è stimata dalla tensione della batteria.
- **I grafici** di tensioni, carico, batteria, temperatura e frequenza, da 1 ora a 7 giorni, con i periodi a batteria evidenziati.
- **Il piano di spegnimento**: chi si spegne e dopo quanto, con il conto alla rovescia durante un blackout.
- **Gli eventi**, i computer collegati e tutti i dati dell'UPS, con la ricerca.
- **Il test batteria** (opzionale): rapido, da 1 minuto e da 10 minuti, con tensione dal vivo, stop automatico di sicurezza ed esito chiaro: *Batteria OK*, *Da tenere d'occhio* o *Problema batterie*. In più, se lo attivi, il test profondo per misurare l'autonomia reale, protetto da una conferma.
- **Il login opzionale** con il pulsante ⚙ (spento di default).
- **Le metriche Prometheus**.

## Installazione rapida

Ti serve un server NUT raggiungibile in rete (TrueNAS, Synology, OpenMediaVault, Proxmox, Raspberry Pi…).
Usa il [`compose.yaml`](compose.yaml): cambia `NUT_HOST` e lancia `docker compose up -d`.
Poi apri `http://<host>:8098`.

**Su TrueNAS SCALE:**
1. In *Sistema → Servizi → UPS* attiva *Monitoraggio remoto*.
2. In *App → Scopri applicazioni → ⋮ → Installa tramite YAML* incolla il compose.
3. Imposta `NUT_HOST` con l'IP di TrueNAS e scegli una porta libera.

## Test batteria (opzionale)

Di base Nutlet è **in sola lettura**. Per attivare il pulsante crea un utente NUT che può fare **solo** i test.
Va in `upsd.users`, oppure su TrueNAS in *Servizi → UPS → Utenti extra*:

```ini
[nutlet]
    password = una-password-lunga-e-casuale
    instcmds = test.battery.start.quick
    instcmds = test.battery.start
    instcmds = test.battery.stop
```

Poi imposta `NUT_CMD_USER=nutlet` e `NUT_CMD_PASS=…` nel container.

- Il test gira sul server: puoi chiudere la pagina, e riaprendola lo ritrovi in corso.
- I test rapido, da 1 e da 10 minuti **si fermano da soli** se la tensione scende al 95% di quella nominale (1,90 V per elemento), ben sopra la riserva dell'UPS.
- Comandi come `load.off` non sono mai disponibili.

### Test profondo (spento di default)

Scarica le batterie finché l'UPS non termina il test da solo, poi l'UPS torna sulla rete. Molti UPS lo terminano un po' prima della riserva, quindi in un blackout vero l'autonomia è un po' più lunga. Misura l'autonomia con il tuo carico e può durare ore. Consuma le batterie e, finché non si ricaricano, un blackout vero durerebbe meno: fallo di rado.

Per attivarlo aggiungi `instcmds = test.battery.start.deep` all'utente NUT e imposta `DEEP_TEST=on`. Il pulsante apre un avviso: il test parte solo se spunti *Ho capito* e tieni premuto il pulsante per 2 secondi. Nutlet lo ferma comunque dopo `DEEP_TEST_MAX` secondi (di base 12 ore).

## Login (opzionale)

È spento di default. Per proteggere il pannello:
1. clicca **⚙** in alto a destra;
2. attiva *Richiedi nome utente e password*;
3. scegli nome utente e password e salva.

Da quel momento il browser li chiede per aprire la pagina.
- La password è salvata solo in forma cifrata, nel file `.auth` della cartella dei dati.
- **Password dimenticata?** Cancella il file `.auth` dalla cartella dei dati e riavvia il container.
- Si disattiva dallo stesso pulsante ⚙.

Tutte le opzioni sono descritte nel [README in inglese](README.md#configuration).

## Licenza

[MIT](LICENSE)
