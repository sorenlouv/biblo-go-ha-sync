# Biblo GO! Sync

Tryk på pause på højttaleren, og lydbogen holder pause i bibliotekets afspiller.
Når du trykker på afspil igen, fortsætter historien. Det virker også, når
telefonen er væk.

Det er en uofficiel dansk integration til [Biblo GO!-appen til Home Assistant](https://github.com/sorenlouv/biblo-go-ha).
**Du skal bruge både appen og integrationen.** Appen indeholder boghylden,
Firefox og lydforbindelsen. Sync sender højttalerens tilstand til appen og
kan give Androids lydstyrkeknapper adgang til den valgte højttaler.

## Installation

1. Brug Home Assistant OS på amd64, Core 2026.12 eller nyere, Music Assistant
   og Google Cast. Følg [appens vejledning](https://github.com/sorenlouv/biblo-go-ha#installation)
   for at oprette livekilden **Biblo GO!** og indstille højttalerne.
2. Installér **Biblo GO! Sync** i Marketplace. Brug knappen nedenfor, hvis du
   læser dette på GitHub. Som administrator kan du også tilføje
   `https://github.com/sorenlouv/biblo-go-ha-sync` som integration fra et link
   i Marketplace. Det kræver en GitHub-forbindelse, indtil projektet er i kataloget.
3. Åbn **Indstillinger → Enheder og tjenester → Tilføj integration** og vælg
   **Biblo GO! Sync**. Vælg de samme Music Assistant-afspillere som i appen.
   Hvis du vil bruge Androids lydstyrkeknapper, skal du også vælge de
   tilsvarende Google Cast-enheder. Vælg individuelle højttalere.
4. Afprøv en gratis prøve i boghylden, når det passer at afspille lyd.
   Sæt den på pause på højttaleren, og se, at tiden i boghylden stopper.
   Brug **Stop** på boghylden for at afbryde forbindelsen.

[![Åbn i Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=sorenlouv&repository=biblo-go-ha-sync&category=integration)
[![Tilføj integrationen efter installation](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=biblo_go)

Brug **Konfigurer igen**, hvis du ændrer højttalere. Ved manuel installation
kopierer du mappen `custom_components/biblo_go` til `config/custom_components/`
og genstarter Home Assistant, før du følger trin 3.

### Lydstyrke på Android

Tilføj afspilleren **Biblo GO!** under **Companion app → Media controls**.
Den er kun aktiv, mens boghylden er i forgrunden og viser en Biblo-afspilning.
Den udløber efter ti sekunder uden kontakt. Knapperne sender en anmodning
til den aktive visning, som kontrollerer bruger, forbindelse og lydkilde.
Du kan altid bruge boghyldens egen skyder.

### Hvad deler integrationen?

Sync videresender kun afspillerens entitets-id, før- og eftertilstand
samt tidspunkt via `hassio.app_stdin`. Den sender en status hvert 20. sekund
under afspilning og kort efter en pause. En status alene kan aldrig starte
afspilning. Hvis historien stopper efter ca. 50 sekunder, så kontrollér
kildenavnet, de valgte enheder og at du har installeret appen fra
`https://github.com/sorenlouv/biblo-go-ha` uden et grennavn eller en ekstra
skråstreg. Supervisor bruger adressen til at identificere appen.

Integrationen bruger ingen biblioteksoplysninger. En bogtitel kan være
synlig på lydstyrkeafspilleren og i Home Assistants historik. Undlad at
dele lån, identifikatorer, adresser, skærmbilleder af kontoen eller rå
logfiler i fejlrapporter.

## Udvikling

Testene bruger en isoleret Home Assistant med simulerede højttalere.

```sh
uv run --no-project --python 3.14 --with-requirements requirements-test.txt python -m pytest -q
```

[MIT-licens](LICENSE). Projektet er uafhængigt af bibliotekerne, Home Assistant og Music Assistant.
