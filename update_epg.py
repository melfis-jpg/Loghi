import os
import re
import gzip
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta

EPG_SOURCES = [
    "https://www.open-epg.com/files/unitedkingdom.xml.gz",
    "https://iptv-epg.org/files/epg-it.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_IT1.xml.gz",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/SamsungTVPlus/it.xml",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/PlutoTV/it.xml",
    "https://epgshare01.online/epgshare01/epg_ripper_PLEX1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_CH1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_DUMMY_CHANNELS.xml.gz",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/world/epg.xml",
    "https://www.epgitalia.tv/guide2",
    "https://epgshare01.online/epgshare01/epg_ripper_RAKUTEN1.xml.gz",
]

KEEP_DAYS_BACK = 0
KEEP_DAYS_FORWARD = 1
MAX_PROGS_PER_CHANNEL = 15
MAX_SKY_UK_PROGS = 60
MAX_FILE_SIZE_MB = 25.0
MAX_WORKERS = 6
DOWNLOAD_TIMEOUT = 12

SKY_UK_ID = "SkySportsFootball.uk"
SKY_UK_ICON = "https://images.open-epg.com/x469.png"

# Mappa ID/alias della playlist -> ID già presenti nel report/XML per evitare canali scoperti
ALIAS_TO_EXISTING_ID = {
    "ITBD3200007SZ": "ITBD3200007SZ",
    "IT12000029J": "IT12000029J",
    "ITBC4700003GR": "ITBC4700003GR",
    "IT2200009F9": "IT2200009F9",
    "IT300004KM": "IT300004KM",
    "IT300005J9": "IT300005J9",
    "IT300006W3": "IT300006W3",
    "IT3000035B": "IT3000035B",
    "IT9000023T": "IT9000023T",
    "IT3200006YF": "IT3200006YF",
    "IT2400001AE": "IT2400001AE",
    "ITBD4100001MG": "ITBD4100001MG",
    "IT3600004TW": "IT3600004TW",
    "IT300029U3": "IT300029U3",
    "IT3600005AL": "IT3600005AL",
    "ITBD3200002DU": "ITBD3200002DU",
    "IT500002FD": "IT500002FD",
    "IT3600001Q1": "IT3600001Q1",
    "ITBD3200001VR": "ITBD3200001VR",
    "ITBD1100001B7": "ITBD1100001B7",
    "IT2900001B5": "IT2900001B5",
    "ITBC1100001G5": "ITBC1100001G5",
    "ITBC1100002ZU": "ITBC1100002ZU",
    "ITBC11000047F": "ITBC11000047F",
    "ITBC1100003KC": "ITBC1100003KC",
    "ITBC1100011RK": "ITBC1100011RK",
    "ITBC11000108G": "ITBC11000108G",
    "IT2600002F6": "IT2600002F6",
    "IT2600003FM": "IT2600003FM",
    "IT2600007WQ": "IT2600007WQ",
    "IT2600005ZN": "IT2600005ZN",
    "IT2600004K9": "IT2600004K9",
    "IT2600006JG": "IT2600006JG",
    "IT260000131": "IT260000131",
    "ITBA3300024IU": "ITBA3300024IU",
    "ITBA33000238E": "ITBA33000238E",
    "ITBB20000072M": "ITBB20000072M",
    "ITBA14000093A": "ITBA14000093A",
    "ITBD600001CL": "ITBD600001CL",
    "ITBD10000019E": "ITBD10000019E",
    "ITBC1100008L4": "ITBC1100008L4",
    "IT2600008RA": "IT2600008RA",
    "ITBD3200006F0": "ITBD3200006F0",
    "IT4600001JQ": "IT4600001JQ",
    "IT3600007QQ": "IT3600007QQ",
    "IT3200005F4": "IT3200005F4",
    "DE:.Yu-Gi-Oh!.be": "DE:.Yu-Gi-Oh!.be",
    "DE:.Mr..Bean.-.Live.Action.be": "DE:.Mr..Bean.-.Live.Action.be",
    "ITAJ4500016FM": "ITAJ4500016FM",
    "DE:.People.Are.Awesome.be": "DE:.People.Are.Awesome.be",
    "DE:.FIFA+.be": "DE:.FIFA+.be",
    "DE:.Fashion.TV.be": "DE:.Fashion.TV.be",
    "IT2600010E0": "IT2600010E0",
    "DE:.Hell`s.Kitchen.be": "DE:.Hell`s.Kitchen.be",
    "ITBC400003Y7": "ITBC400003Y7",
    "ITBC11000050E": "ITBC11000050E",
    "ITBD4100007LO": "ITBD4100007LO",
    "ITBC400001LX": "ITBC400001LX",
    "ITBD1400003D0": "ITBD1400003D0",
    "ITBC4700004EQ": "ITBC4700004EQ",
    "IT:.wedo.Big.Stories.be": "IT:.wedo.Big.Stories.be",
    "ITBD300001GI": "ITBD300001GI",
    "ITBA33000374G": "ITBA33000374G",
    "ITBA14000026G": "ITBA14000026G",
    "IT3200002L5": "IT3200002L5",
    "ITBB5000002N0": "ITBB5000002N0",
    "IT3000282Q": "IT3000282Q",
    "IT510000124": "IT510000124",
    "ITBA3300022EA": "ITBA3300022EA",
    "ITBA3300048YJ": "ITBA3300048YJ",
    "690cb9140d121b44ad925ac9": "690cb9140d121b44ad925ac9",
    "6911c9704316999535eb21cf": "6911c9704316999535eb21cf",
    "6911c8dd8caba6f046c5c5d5": "6911c8dd8caba6f046c5c5d5",
    "6911c92b4316999535eb1e08": "6911c92b4316999535eb1e08",
    "60940a07d88ba90007b9cb71": "60940a07d88ba90007b9cb71",
    "64ec5c6644fe100009d114ae": "64ec5c6644fe100009d114ae",
    "66d9aa4315d2c60008d4ac40": "66d9aa4315d2c60008d4ac40",
    "DE:.Andromeda.be": "60802d37ee238e0007c94e64",
    "ITBD3200004KN": "638f286445264d00084ec6dc",
    "62e7fa5ab5062e0007dcf97d": "62e7fa5ab5062e0007dcf97d",
    "66a0eea88561260008b1c5d0": "66a0eea88561260008b1c5d0",
    "ITAJ3800001Z4": "6093f9ed2c75660007322bb7",
    "6231ec4b62cd1f0007093c7b": "6231ec4b62cd1f0007093c7b",
    "66a8c7aefe11e500085b1587": "66a8c7aefe11e500085b1587",
    "65cb78b83a116800079e2e35": "65cb78b83a116800079e2e35",
    "65cb76ea11ced70008206b66": "65cb76ea11ced70008206b66",
    "6661739641af6400080cd8f1": "6661739641af6400080cd8f1",
    "DE:.Fail.Army.be": "608014d19a26320007c92ab6",
    "66d7120815d2c60008cec006": "66d7120815d2c60008cec006",
    "IT3700001R9": "64ec5cf50f73a800081310a5",
    "66a8c64814a2bb00084d09d6": "66a8c64814a2bb00084d09d6",
    "IT36000081V": "66c35c0c92b1af0008c8e83a",
    "62442f28afe626000747f195": "62442f28afe626000747f195",
    "6602acadb2abe500081cf28a": "6602acadb2abe500081cf28a",
    "60e4507a06171800072339a3": "60e4507a06171800072339a3",
    "61fbd3f0733df400076c9a2d": "61fbd3f0733df400076c9a2d",
    "612375086abc84000738fc03": "612375086abc84000738fc03",
    "6093f48c95132a00075fd859": "6093f48c95132a00075fd859",
    "60a2837f8154ab0007c4dcdf": "60a2837f8154ab0007c4dcdf",
    "65cb76723a116800079e1fc3": "65cb76723a116800079e1fc3",
    "6349279ed5023700078f2bc2": "6349279ed5023700078f2bc2",
    "65cb77853ba51e00084cba02": "65cb77853ba51e00084cba02",
    "610a9ebe8c2ac2000734776e": "610a9ebe8c2ac2000734776e",
    "65b90daed77d450008a43345": "65b90daed77d450008a43345",
    "608aa718a8ec810007d87fee": "608aa718a8ec810007d87fee",
    "608aa8a5709d6b0007b132fe": "608aa8a5709d6b0007b132fe",
    "ITAJ38000055E": "608aa17fb9f4490007e6419a",
    "6875080e3484d607323641f8": "6875080e3484d607323641f8",
    "608aa4a4cc92820007b663af": "608aa4a4cc92820007b663af",
    "60802b37709d6b0007b0c549": "60802b37709d6b0007b0c549",
    "66c70033b1a34600087bb09a": "66c70033b1a34600087bb09a",
    "ITAJ3800006UB": "60801976f92a750007a0699c",
    "609404b0a8ec810007d8de9d": "609404b0a8ec810007d8de9d",
    "ITAJ3800007P8": "60b9ff2722bfa400072676ef",
    "608aa777b907770007e5d05d": "608aa777b907770007e5d05d",
    "67e3b0d2443f0671bc8a1297": "67e3b0d2443f0671bc8a1297",
    "65253fdf3fd33c00080214a3": "65253fdf3fd33c00080214a3",
    "63c923944207be0007fd0887": "63c923944207be0007fd0887",
    "634926e4b51d2d00077819a2": "634926e4b51d2d00077819a2",
    "63eb57d6c111bc0008fe2658": "63eb57d6c111bc0008fe2658",
    "6245d3792792150007e20634": "6245d3792792150007e20634",
    "62bc1f502b70e3000706298e": "62bc1f502b70e3000706298e",
    "IT4500001L4": "625e6cc905e09f00073addee",
    "65cb73d33ba51e00084cabad": "65cb73d33ba51e00084cabad",
    "IT1200001Q8": "66177d18c8311c0008d077d0",
    "66d9a98961dbf00008efb5fc": "66d9a98961dbf00008efb5fc",
    "6093f6f8351eb0000754afb8": "6093f6f8351eb0000754afb8",
    "609401db8cf51c00084b592e": "609401db8cf51c00084b592e",
    "67f4f99729b03f18cb36647e": "67f4f99729b03f18cb36647e",
    "6093f7b5bb49b90007cecaad": "6093f7b5bb49b90007cecaad",
    "6093f9281db477000759fce0": "6093f9281db477000759fce0",
    "68adb5853efb41cd97ce413d": "68adb5853efb41cd97ce413d",
    "IT480000143": "IT480000143",
    "IT800001SW": "IT800001SW",
    "IT2000002D1": "IT2000002D1",
    "ITBC4700001E6": "ITBC4700001E6",
    "IT700004X4": "IT700004X4",
    "ITBD51000010V": "ITBD51000010V",
    "IT3900001EN": "IT3900001EN",
    "66a8c8b3d2d50d000821fc4c": "66a8c8b3d2d50d000821fc4c",
    "62e7fc8c0d061100083946a9": "62e7fc8c0d061100083946a9",
    "62619405c733e8000732d1fe": "62619405c733e8000732d1fe",
    "ITBD2300001MT": "ITBD2300001MT",
    "DE:.Top.Gear.be": "64c109a4798def0008a6e03e",
    "DE:.World.Poker.Tour.be": "608016e446d73500075ea7e0",
    "plex.tv.Triton.Poker.plex": "6616a51124e1d00008761a7e",
    "679203d4bc03978b9b4b79a6": "679203d4bc03978b9b4b79a6",
    "67c832cc9b53325ee16fb899": "67c832cc9b53325ee16fb899",
    "IT2500001IF": "IT2500001IF",
    "IT2600009QD": "IT2600009QD",
    "Bloomberg.it": "Bloomberg.it",
    "ITBD1900010JL": "ITBD1900010JL",
    "ITBC210000200": "ITBC210000200",
    "DE:.Vevo.Pop.be": "DE:.Vevo.Pop.be",
    "Now70s.uk": "Now70s.uk",
    "Now80s.uk": "Now80s.uk",
    "NowRock.uk": "NowRock.uk",
    "ITBA3300042HE": "ITBA3300042HE",
    "ITBA3300041LY": "ITBA3300041LY",
    "IT500008CB": "IT500008CB",
}

# Fallback per canali scoperti non coperti dai feed XML
UNCOVERED_FALLBACK_CHANNELS = {
    "Bernard.it": ("Bernard", "Animazione & Commedia", "Le avventure comiche e i momenti più divertenti di Bernard."),
    "IT500006GE": ("70-80.it", "Hit & Revival '70/'80", "Selezione musicale anni '70 e '80."),
    "PlusTvMotori.it": ("Plus+ Tv Motori", "Motori & Pista", "Approfondimenti, gare e cultura dei motori."),
    "FR:.Red.Bull.TV.be": ("Red Bull TV", "Action, Sport & Adventure", "Documentari, sport estremi e live events."),
    "UK:RedBullTV.be": ("Red Bull TV 2", "Extreme & Outdoor", "Speciali sportivi e avventure outdoor."),
    "MarcopoloTravelTV.it": ("MarcoPolo Travel Tv", "Viaggi & Territorio", "Itinerari, cultura e mete da scoprire."),
    "DonnaTv.it": ("Donna Tv", "Storie & Lifestyle", "Serie, intrattenimento e rubriche."),
    "EQUtv.it": ("EQUtv", "Ippica & Sport Equestri", "Corse, approfondimenti e dirette dal mondo equestre."),
    "Tele.Ticino.ch": ("TeleTicino", "Cronaca & Territorio", "Notizie, attualità e programmi dalla Svizzera italiana."),
    "JuniorTV.it": ("Junior TV", "Ragazzi & Animazione", "Cartoni animati e programmi per i più giovani."),
    "plex.tv.Qello.Concerts.plex": ("Qello Concerts", "Live Concerts", "Concerti integrali e performance dal vivo."),
    "ES:.Qwest.TV.be": ("Qwest TV", "Jazz, Soul & World Music", "Grandi artisti, festival e live sessions."),
    "plex.tv.Vevo2K.plex": ("Vevo 2K", "Music Hits 2000s", "Videoclip e successi degli anni 2000."),
    "plex.tv.VevoCountry.plex": ("Vevo Country", "Country Music", "Videoclip e brani country."),
    "VevoPopGermany.it": ("Vevo Pop Germany", "Pop & Charts", "Selezione musicale pop e hit internazionali."),
    "VevoPopSpain.it": ("Vevo Pop Spain", "Pop & Latin Hits", "Videoclip pop e ritmi latini."),
    "VevoRetroRock.it": ("Vevo Retro Rock", "Classic & Retro Rock", "Grandi classici rock e chitarre storiche."),
    "ES:.Vevo.Latino.be": ("Vevo Latino", "Latin Hits", "Musica latina e successi internazionali."),
    "plex.tv.Flashback.70s.plex": ("Stingray Flashback 70s", "70s Classics", "Brani e atmosfere degli anni '70."),
    "plex.tv.Remember.the.‘80s.plex": ("Stingray Remember the ‘80s", "80s Classics", "Grandi successi degli anni '80."),
    "plex.tv.Nothin`.But.90s.plex": ("Stingray Nothin' But 90s", "90s Classics", "Musica e hit degli anni '90."),
    "plex.tv.Pop.Adult.plex": ("Stingray Pop Adult", "Pop & Soft Hits", "Brani pop e melodie contemporanee."),
    "plex.tv.Euro.Hits.plex": ("Stingray Euro Hits", "European Chart", "Successi europei e hit del momento."),
    "plex.tv.Stingray.Hot.Country.plex": ("Stingray Hot Country", "Country Hits", "Selezione country contemporanea."),
    "plex.tv.Classic.Rock.plex": ("Stingray Classic Rock", "Classic Rock", "Riff storici e grandi classici del rock."),
    "DE:.Stingray.Greatest.Hits.be": ("Stingray Greatest Hits", "All-Time Hits", "I più grandi successi di sempre."),
    "plex.tv.Hit.List.plex": ("Stingray Hit List", "Top Hits", "Classifica e brani più ascoltati."),
    "plex.tv.Y2K.plex": ("Stingray Y2K", "2000s Hits", "Musica e ricordi dei primi anni 2000."),
    "plex.tv.Smooth.Jazz.plex": ("Stingray Smooth Jazz", "Smooth Jazz & Lounge", "Atmosfere jazz rilassanti e raffinate."),
    "plex.tv.Stingray.DJAZZ.plex": ("Stingray Djazz", "Jazz & Sessions", "Concerti e sonorità jazz."),
    "plex.tv.Stingray.Classica.Stream.plex": ("Stingray Classica", "Musica Classica", "Sinfonie, opere e grandi compositori."),
    "plex.tv.Alternative.plex": ("Stingray Alternative", "Indie & Alternative", "Suoni alternativi e indie."),
    "StingrayHipHopRB": ("Stingray Hip-Hop R&B", "Hip-Hop & R&B", "Ritmi urban, hip-hop e R&B."),
    "plex.tv.Easy.Listening.plex": ("Stingray Easy Listening", "Easy Listening", "Selezione musicale distensiva."),
    "plex.tv.Today`s.K-Pop.plex": ("Stingray Today's K-Pop", "K-Pop Hits", "Successi K-Pop e coreani."),
    "plex.tv.Éxitos.del.Momento.plex": ("Stingray Éxitos del Momento", "Latin & Pop Hits", "Brani in rotazione e novità."),
    "plex.tv.Stingray.Holidayscapes.plex": ("Stingray Holidayscapes", "Visual & Relax", "Paesaggi e atmosfere rilassanti."),
    "plex.tv.ZenLIFEbyStingray.plex": ("Stingray ZenLIFE", "Relax & Wellbeing", "Suoni e immagini per il relax."),
    "plex.tv.Stingray.Naturescape.plex": ("Stingray Naturescape", "Nature & Relax", "Immagini naturalistiche e suoni d'ambiente."),
    "plex.tv.The.Spa.plex": ("Stingray The Spa", "Spa & Ambient", "Musica ambient per il benessere."),
    "plex.tv.Stingray.Karaoke.plex": ("Stingray Karaoke", "Karaoke & Singalong", "Basi e brani da cantare."),
    "BarazaTVDeepHouse.it": ("Baraza TV Deep House", "Deep House Sessions", "Selezione elettronica e deep house."),
    "BarazaTVRelaxing.it": ("Baraza TV Relaxing", "Chill & Lounge", "Musica chillout e rilassante."),
    "DanceTVBestOf.it": ("DanceTV Best Of", "Electronic & Dance", "I migliori momenti elettronici e dance."),
    "DanceTVTechHouseTerrace.it": ("DanceTV Tech House Terrace", "Tech House", "Groove e sonorità tech house."),
    "DanceTVChillAF.it": ("DanceTV Chill AF", "Chill & Downtempo", "Suoni elettronici rilassanti."),
    "DanceTVDeepHouseDistrict.it": ("DanceTV Deep House District", "Deep House", "Ritmi deep house continuativi."),
    "DanceTVEDMMainstage.it": ("DanceTV EDM Mainstage", "EDM & Festival", "Energia da mainstage ed elettronica."),
    "DanceTVHouseFloor.it": ("DanceTV House Floor", "House Music", "Classici e novità house."),
    "DanceTVMelodicTech.it": ("DanceTV Melodic Tech", "Melodic Techno", "Melodie ipnotiche ed elettronica."),
    "DanceTVMinimalTech.it": ("DanceTV Minimal Tech", "Minimal Techno", "Suoni minimal e techno."),
    "DanceTVTechnoWarehouse.it": ("DanceTV Techno Warehouse", "Warehouse Techno", "Sessioni techno in diretta continua."),
    "Radio.105.it": ("Radio 105 TV", "Radio & Visual", "Musica, intrattenimento e dirette di Radio 105."),
    "LoZOOdi105TV.it": ("Lo ZOO di 105 TV", "Show & Comedy", "Le dirette e i momenti dello Zoo di 105."),
    "R101tv.it": ("R101 TV", "Radio & Visual", "Musica e intrattenimento su R101 TV."),
    "RadioBrunoTV.it": ("Radio Bruno Tv", "Musica & Spettacolo", "Hit, eventi e dirette di Radio Bruno."),
    "VirginRadio.uk": ("VIRGIN RADIO", "Rock Radio & TV", "Rock, dirette e speciali Virgin Radio."),
    "RDSSocialTV.it": ("RDS Social TV", "Radio & Social", "Musica e dirette in visual radio."),
    "RADIOZETA.it": ("RADIO ZETA", "Hit & Giovani", "La musica e le dirette di Radio Zeta."),
    "M2OTV.it": ("M2O TV", "Electronic & Dance", "Selezione dance, house ed elettronica."),
    "RaiRadio2.it": ("Rai Radio 2 Visual", "Radio & Live", "Programmi, musica e dirette di Rai Radio 2."),
    "RADIOKISSKISSTV.it": ("RADIO KISS KISS TV", "Musica & Intrattenimento", "Dirette e hit di Radio Kiss Kiss."),
    "RadioKissKissItaliaTv.it": ("Radio Kiss Kiss Italia Tv", "Musica Italiana", "Solo musica italiana e dirette."),
    "RadioKissKissNapoliTv.it": ("Radio Kiss Kiss Napoli Tv", "Musica & Territorio", "Programmi e musica di Kiss Kiss Napoli."),
    "IT3000012PW": ("RTL 102.5 Best", "RTL 102.5 Network", "I grandi successi di RTL 102.5 Best."),
    "RTL1025BroSis.it": ("RTL 102.5 Bro & Sis", "RTL 102.5 Network", "Selezione musicale Bro & Sis."),
    "IT30000132N": ("RTL 102.5 Caliente", "RTL 102.5 Network", "Ritmi latini ed energici."),
    "IT3000014RV": ("RTL 102.5 Disco", "RTL 102.5 Network", "Dance e atmosfera disco."),
    "RTL1025Napulè.it": ("RTL 102.5 Napulè", "RTL 102.5 Network", "Musica e tradizione napoletana."),
    "RTL1025Traffic.it": ("RTL 102.5 Traffic", "Viabilità & Info", "Aggiornamenti sul traffico e musica."),
    "RadioCapitalTiVu.it": ("Radio Capital TiVu", "Classics & Soul", "I grandi classici di Radio Capital."),
    "Radio51Tv.it": ("Radio 51 Tv", "Musica & Info", "Musica e intrattenimento di Radio 51."),
    "RadioBirikinaTv.it": ("Radio Birikina Tv", "Musica & Ricordi", "I grandi successi di Radio Birikina."),
    "RadioIbiza.it": ("Radio Ibiza", "Club & Dance", "Musica dance e sonorità club."),
    "RadioImmagineTv.it": ("Radio Immagine Tv", "Visual Radio", "Musica e intrattenimento in TV."),
    "RadioLibertà.it": ("Radio Libertà", "Approfondimenti & Info", "Dibattiti, notizie e rubriche."),
    "RadioPiterPanTv.it": ("Radio Piter Pan Tv", "Musica & Hit", "Successi e programmi di Radio Piter Pan."),
    "RadioRadioTV.it": ("Radio Radio Tv", "Sport, News & Talk", "Approfondimenti, attualità e sport."),
    "RadioRadiosaTv.it": ("Radio Radiosa Tv", "Musica & Territorio", "Programmazione musicale e intrattenimento."),
    "Radio24TV.it": ("Radio24 IlSole24OreTV", "Economia & Attualità", "Notizie, mercati e approfondimenti."),
    "ZerounoTvMusic.it": ("Zerouno Tv Music", "Musica & Intrattenimento", "Videoclip e dirette musicali."),
    "DJChannelTv.it": ("DJ Channel Tv", "Club & Electronic", "Selezione DJ e musica elettronica."),
    "FMItaliaTV.it": ("FM Italia TV", "Musica Italiana", "Canzoni italiane e intrattenimento."),
    "RadioGoldAlessandria.it": ("Radio Gold Alessandria", "News & Territorio", "Cronaca locale, musica e rubriche."),
    "RadioMamboTv.it": ("Radio Mambo Tv", "Musica & Show", "Intrattenimento e musica in diretta."),
    "RadioNettunoBolognaUno.it": ("Radio Nettuno Bologna Uno", "Sport & Bologna", "Approfondimenti sportivi e cronaca."),
    "RadioRitmo80TvForeverYoung.it": ("Radio Ritmo 80 Tv (Forever Young)", "Anni '80", "Musica e ricordi degli anni '80."),
    "LG1.it": ("LG 1", "Intrattenimento & Show", "Programmazione continua del canale LG 1."),
    "LG11.it": ("LG 1 +1", "Intrattenimento +1", "Riproposizione differita di LG 1."),
    "LG1Film.it": ("LG 1:Film", "Cinema & Film", "Titoli cinematografici e film on-air."),
    "LG1Spotlight.it": ("LG 1:Spotlight", "Speciale & Approfondimenti", "Focus, serie e contenuti in evidenza."),
    "LaCTV.it": ("LaC TV", "Cronaca & Calabria", "Notizie, attualità e produzioni regionali."),
    "LaCNetwork.it": ("LaC Network", "Sport & Approfondimenti", "Programmi, dibattiti e territorio."),
    "èTvRete7Bologna.it": ("è Tv Rete7 Bologna", "News & Emilia-Romagna", "Telegiornali, sport e programmi locali."),
    "MadeinBO.it": ("Made in BO", "Cultura & Bologna", "Storie, eventi e realtà del territorio."),
    "UniNettuno.University.TV.ch": ("UniNettuno University TV", "Formazione & Cultura", "Lezioni, divulgazione e approfondimenti."),
}


def normalize_name(text):
    if not text:
        return ""
    text = str(text).lower().strip()
    replacements = {
        "à": "a", "á": "a", "è": "e", "é": "e",
        "ì": "i", "í": "i", "ò": "o", "ó": "o",
        "ù": "u", "ú": "u", "&": "and", "`": "", "'": "", "’": "",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    text = re.sub(r"\.(it|uk|ch|de|fr|es|us|be|plex)$", "", text)
    text = re.sub(r"\b(hd|fhd|uhd|4k|sd|plus|\+|it|ita|tv)\b", "", text)
    text = re.sub(r"[^a-z0-9]+", "", text)
    return text


def parse_xmltv_date(date_str):
    if not date_str:
        return None
    m = re.match(r"^(\d{14})", str(date_str).strip())
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
    except ValueError:
        return None


def is_programme_in_window(programme, min_dt, max_dt):
    start_dt = parse_xmltv_date(programme.get("start"))
    stop_dt = parse_xmltv_date(programme.get("stop"))
    if start_dt is None and stop_dt is None:
        return True
    effective_stop = stop_dt or start_dt
    effective_start = start_dt or stop_dt
    return effective_stop >= min_dt and effective_start <= max_dt


def download_and_parse_xml(url, timeout=DOWNLOAD_TIMEOUT):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw_data = response.read()

        if url.lower().endswith(".gz") or raw_data[:2] == b"\x1f\x8b":
            xml_text = gzip.decompress(raw_data).decode("utf-8", errors="ignore")
        else:
            xml_text = raw_data.decode("utf-8", errors="ignore")

        xml_text = xml_text.lstrip("\ufeff").strip()
        if not xml_text.startswith("<"):
            raise ValueError("Risposta non XML")

        return url, ET.fromstring(xml_text), None
    except Exception as e:
        return url, None, str(e)


def add_programme(root, ch_id, start_dt, stop_dt, title, desc):
    prog = ET.SubElement(
        root,
        "programme",
        attrib={
            "start": start_dt.strftime("%Y%m%d%H%M%S +0100"),
            "stop": stop_dt.strftime("%Y%m%d%H%M%S +0100"),
            "channel": ch_id,
        },
    )
    ET.SubElement(prog, "title", attrib={"lang": "it"}).text = title
    ET.SubElement(prog, "desc", attrib={"lang": "it"}).text = desc


def clone_programme(programme, target_ch_id):
    prog_attrib = {
        k: v for k, v in programme.attrib.items() if k != "channel" and v is not None
    }
    prog_attrib["channel"] = target_ch_id
    prog_copy = ET.Element("programme", attrib=prog_attrib)

    for child in programme:
        if not isinstance(child.tag, str) or not child.tag.strip():
            continue
        c_attrib = {k: v for k, v in child.attrib.items() if isinstance(k, str) and v is not None}
        child_copy = ET.SubElement(prog_copy, child.tag.strip(), attrib=c_attrib)
        child_copy.text = child.text
        for sub in child:
            if not isinstance(sub.tag, str) or not sub.tag.strip():
                continue
            s_attrib = {k: v for k, v in sub.attrib.items() if isinstance(k, str) and v is not None}
            sub_copy = ET.SubElement(child_copy, sub.tag.strip(), attrib=s_attrib)
            sub_copy.text = sub.text

    return prog_copy


def append_prime_schedule(root, ch_id, now):
    prime_matches = [
        {"date": "2026-11-25", "time": "19:30", "title": "UEFA Champions League: PSG vs Roma", "desc": "Diretta esclusiva in streaming su Amazon Prime Video."},
        {"date": "2026-12-09", "time": "19:30", "title": "UEFA Champions League: Borussia Dortmund vs Inter", "desc": "Diretta esclusiva in streaming su Amazon Prime Video."},
    ]

    matches_by_date = {}
    for match in prime_matches:
        match_start = datetime.strptime(f"{match['date']} {match['time']}", "%Y-%m-%d %H:%M")
        match_stop = match_start + timedelta(hours=2, minutes=30)
        if match_stop >= now:
            matches_by_date[match["date"]] = (match_start, match_stop, match["title"], match["desc"])

    for day in range(-1, 5):
        base_date = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=day)
        date_str = base_date.strftime("%Y-%m-%d")

        if date_str in matches_by_date:
            m_start, m_stop, m_title, m_desc = matches_by_date[date_str]
            day_start = base_date.replace(hour=0, minute=0, second=0)
            day_end = base_date.replace(hour=23, minute=59, second=59)
            morning_end = base_date.replace(hour=14, minute=0, second=0)

            if m_start > morning_end:
                if morning_end > now:
                    add_programme(root, ch_id, day_start, morning_end, "Amazon Prime Video - Serie e Cinema", "Panoramica delle produzioni originali e cataloghi in streaming.")
                if m_start > now:
                    add_programme(root, ch_id, max(morning_end, day_start), m_start, "Amazon Prime Video - Intrattenimento", "Show, film e programmi in onda sulla piattaforma.")
            elif m_start > day_start and m_start > now:
                add_programme(root, ch_id, day_start, m_start, "Amazon Prime Video - Programmazione Prime", "Film, serie TV ed eventi in streaming esclusivo.")

            if m_stop >= now:
                add_programme(root, ch_id, m_start, m_stop, m_title, m_desc)

            if day_end > m_stop and day_end > now:
                add_programme(root, ch_id, m_stop, day_end, "Amazon Prime Video - Serata Prime", "Cinema in prima serata e grandi eventi sportivi in esclusiva.")
        else:
            slots = [
                ("00:00", "06:00", "Amazon Prime Video - Contenuti On Demand", "Film, serie TV ed eventi in streaming esclusivo."),
                ("06:00", "14:00", "Amazon Prime Video - Serie e Cinema", "Panoramica delle produzioni originali e cataloghi in streaming."),
                ("14:00", "20:00", "Amazon Prime Video - Intrattenimento", "Show, film e programmi in onda sulla piattaforma."),
                ("20:00", "23:59", "Amazon Prime Video - Serata Prime", "Cinema in prima serata e grandi eventi sportivi in esclusiva."),
            ]
            for start_h, stop_h, title, desc in slots:
                start_dt = datetime.strptime(f"{date_str} {start_h}", "%Y-%m-%d %H:%M")
                stop_dt = (
                    datetime.strptime(f"{date_str} {stop_h}", "%Y-%m-%d %H:%M")
                    if stop_h != "23:59"
                    else base_date.replace(hour=23, minute=59, second=59)
                )
                if stop_dt >= now:
                    add_programme(root, ch_id, start_dt, stop_dt, title, desc)


def generate_epg():
    root = ET.Element("tv", attrib={"generator-info-name": "Ultimate-Hybrid-EPG"})
    now = datetime.now()
    min_dt = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=KEEP_DAYS_BACK)
    max_dt = now.replace(hour=23, minute=59, second=59, microsecond=0) + timedelta(days=KEEP_DAYS_FORWARD + 1)

    seen_channels = set()
    norm_to_canonical_id = {}
    source_id_to_canonical = {}
    per_channel_kept = {}
    sky_uk_progs = []
    other_progs = []

    parsed_sources = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = [executor.submit(download_and_parse_xml, url) for url in EPG_SOURCES]
        for future in as_completed(futures):
            url, src_root, err = future.result()
            if err or src_root is None:
                print(f"Avviso download/parsing {url}: {err}")
            else:
                parsed_sources.append((url, src_root))

    for url, source in parsed_sources:
        try:
            for channel in source.findall("channel"):
                raw_ch_id = (channel.get("id") or "").strip()
                display_names = [
                    (dn.text or "").strip()
                    for dn in channel.findall("display-name")
                    if (dn.text or "").strip()
                ]
                fallback_label = display_names[0] if display_names else raw_ch_id
                norm_key = normalize_name(fallback_label) or normalize_name(raw_ch_id)

                if not raw_ch_id and not norm_key:
                    continue

                if raw_ch_id.lower() == SKY_UK_ID.lower():
                    canonical_id = SKY_UK_ID
                    source_id_to_canonical[raw_ch_id.lower()] = SKY_UK_ID
                    if canonical_id.lower() not in seen_channels:
                        seen_channels.add(canonical_id.lower())
                        ch_copy = ET.SubElement(root, "channel", attrib={"id": canonical_id})
                        dn_elem = ET.SubElement(ch_copy, "display-name")
                        dn_elem.text = display_names[0] if display_names else "Sky Sports Football.uk"
                        icon_elem = channel.find("icon")
                        icon_src = (icon_elem.get("src") if icon_elem is not None else "") or SKY_UK_ICON
                        ET.SubElement(ch_copy, "icon", attrib={"src": icon_src})
                    continue

                if norm_key and norm_key in norm_to_canonical_id:
                    canonical_id = norm_to_canonical_id[norm_key]
                else:
                    canonical_id = raw_ch_id if raw_ch_id else f"auto_{norm_key}.it"
                    if norm_key:
                        norm_to_canonical_id[norm_key] = canonical_id

                if raw_ch_id:
                    source_id_to_canonical[raw_ch_id.lower()] = canonical_id

                for dn in display_names:
                    dn_norm = normalize_name(dn)
                    if dn_norm and dn_norm not in norm_to_canonical_id:
                        norm_to_canonical_id[dn_norm] = canonical_id

                if canonical_id.lower() not in seen_channels:
                    seen_channels.add(canonical_id.lower())
                    ch_copy = ET.SubElement(root, "channel", attrib={"id": canonical_id})
                    if display_names:
                        for dn_text in display_names[:2]:
                            dn_elem = ET.SubElement(ch_copy, "display-name")
                            dn_elem.text = dn_text
                    else:
                        dn_elem = ET.SubElement(ch_copy, "display-name")
                        dn_elem.text = canonical_id

            for programme in source.findall("programme"):
                if not is_programme_in_window(programme, min_dt, max_dt):
                    continue
                raw_ref = (programme.get("channel") or "").strip()
                if not raw_ref:
                    continue

                if raw_ref.lower() == SKY_UK_ID.lower():
                    if len(sky_uk_progs) < MAX_SKY_UK_PROGS:
                        sky_uk_progs.append(clone_programme(programme, SKY_UK_ID))
                    continue

                canonical_ref = source_id_to_canonical.get(
                    raw_ref.lower(),
                    norm_to_canonical_id.get(normalize_name(raw_ref), raw_ref),
                )
                c_key = canonical_ref.lower()
                kept = per_channel_kept.get(c_key, 0)
                if kept >= MAX_PROGS_PER_CHANNEL:
                    continue
                per_channel_kept[c_key] = kept + 1
                other_progs.append(clone_programme(programme, canonical_ref))
        except Exception as e:
            print(f"Errore filtraggio sorgente {url}: {e}")

    print(f"Programmi raccolti per {SKY_UK_ID}: {len(sky_uk_progs)}")

    channels_data = {
        "man-ga.it": {
            "name": "Man-Ga",
            "shows": [
                ("Lady Georgie - Anime Classic", "Le avventure, i drammi e i romanzi nella Londra del XIX secolo con Georgie."),
                ("Capitan Harlock - Spazio Pirata", "Le epiche battaglie dell'Arcadia contro le Mazoniane per la salvezza della Terra."),
                ("Gotrinitron / Robot Storici", "I grandi classici dei robottoni giapponesi che hanno fatto la storia dell'animazione."),
                ("Anime Night - Selezione Cult", "Gli episodi più amati e le pietre miliari della golden age degli anime giapponesi."),
            ],
        },
        "TopCalcio24.it": {
            "name": "Top Calcio 24 Hd",
            "shows": [
                ("Apericalcio", "Un piacevole momento per gli appassionati di calcio di ogni età ed esperienza."),
                ("Azzurro Italia TG", "Servizi, approfondimenti, interviste e ultime notizie sul mondo del calciomercato italiano."),
                ("Alta quota", "Interviste, novità, servizi e tutte le ultime notizie relative al mondo del calcio."),
                ("Diretta stadio", "Commenti, collegamenti e dibattiti in tempo reale sulla giornata calcistica."),
            ],
        },
        "Canale21.it": {
            "name": "Canale 21",
            "shows": [
                ("Tg Campania - Informazione", "Notiziario regionale in diretta con approfondimenti di cronaca e attualità."),
                ("Il Bello del Calcio", "La storica trasmissione sportiva dedicata alle squadre campane e al grande calcio."),
                ("Campania Sport", "Dibattiti, collegamenti e moviola in tempo reale sui temi del campionato."),
                ("Spazio Aperto - Rubrica", "Approfondimenti culturali, sociali e di costume del territorio."),
            ],
        },
        "PrimeVideo.it": {
            "name": "Eventi Calcio Amazon Prime",
            "is_prime": True,
        },
        "AmazonPrimeVideo.it": {
            "name": "Eventi Calcio Amazon Prime",
            "is_prime": True,
        },
        "Primafila.it": {
            "name": "Vetrina Sky Primafila",
            "movie": "Vetrina Sky Primafila - Lista film in primo piano",
            "desc": "Panoramica completa delle prime visioni e dei titoli in programmazione su Sky Primafila.",
        },
        "Primafila1HD.it": {"name": "PRIMAFILA 1", "movie": "BLACK PHONE 2 2025", "desc": "Sky Primafila Premiere 1 HD - Prima visione cinematografica."},
        "Primafila2HD.it": {"name": "PRIMAFILA 2", "movie": "SUPERMAN 2025", "desc": "Sky Primafila Premiere 2 HD - Prima visione cinematografica."},
        "Primafila3HD.it": {"name": "PRIMAFILA 3", "movie": "MISSION IMPOSSIBLE 2025", "desc": "Sky Primafila Premiere 3 HD - Prima visione cinematografica."},
        "Primafila4HD.it": {"name": "PRIMAFILA 4", "movie": "WEAPONS 2025", "desc": "Sky Primafila Premiere 4 HD - Prima visione cinematografica."},
        "Primafila5HD.it": {"name": "PRIMAFILA 5", "movie": "TROLL 2025", "desc": "Sky Primafila Premiere 5 HD - Prima visione cinematografica."},
        "Primafila6.it": {"name": "PRIMAFILA 6", "movie": "E COLPA NOSTRA 2025", "desc": "Sky Primafila Premiere 6 HD - Prima visione cinematografica."},
        "Primafila7.it": {"name": "PRIMAFILA 7", "movie": "LILO E STITCH 2025", "desc": "Sky Primafila Premiere 7 HD - Prima visione cinematografica."},
        "Primafila8.it": {"name": "PRIMAFILA 8", "movie": "NOBODY 2 2025", "desc": "Sky Primafila Premiere 8 HD - Prima visione cinematografica."},
        "Primafila9.it": {"name": "PRIMAFILA 9", "movie": "JURASSIC WORLD 2025", "desc": "Sky Primafila Premiere 9 HD - Prima visione cinematografica."},
        "Primafila10.it": {"name": "PRIMAFILA 10", "movie": "THE CONJURING IL RITO 2025", "desc": "Sky Primafila Premiere 10 HD - Prima visione cinematografica."},
        "Primafila11.it": {"name": "PRIMAFILA 11", "movie": "LILO E STITCH 2025", "desc": "Sky Primafila 11 - Film in programmazione continuativa."},
        "Primafila12.it": {"name": "PRIMAFILA 12", "movie": "LILO E STITCH 2025", "desc": "Sky Primafila 12 - Film in programmazione continuativa."},
        "Primafila13.it": {"name": "PRIMAFILA 13", "movie": "LILO E STITCH 2025", "desc": "Sky Primafila 13 - Film in programmazione continuativa."},
        "Primafila14.it": {"name": "PRIMAFILA 14", "movie": "TROLL 2 2025", "desc": "Sky Primafila 14 - Film in programmazione continuativa."},
        "Primafila15.it": {"name": "PRIMAFILA 15", "movie": "TROLL 2 2025", "desc": "Sky Primafila 15 - Film in programmazione continuativa."},
        "Primafila16.it": {"name": "PRIMAFILA 16", "movie": "TROLL 2 2025", "desc": "Sky Primafila 16 - Film in programmazione continuativa."},
        "Primafila17.it": {"name": "PRIMAFILA 17", "movie": "TROLL 2 2025", "desc": "Sky Primafila 17 - Film in programmazione continuativa."},
        "Primafila18.it": {"name": "PRIMAFILA 18", "movie": "TROLL 2 2025", "desc": "Sky Primafila 18 - Film in programmazione continuativa."},
        "Primafila-4k.it": {
            "name": "Vetrina Sky Primafila 4k",
            "movie": "Vetrina Sky Primafila - Lista film in primo piano",
            "desc": "Panoramica completa delle prime visioni e dei titoli in programmazione su Sky Primafila.",
        },
        "Primafila1-4k.it": {
            "name": "PRIMAFILA 1 4K",
            "movie": "SNAKE EYES: G.I. JOE - LE ORIGINI • THE SUICIDE SQUAD - MISSIONE SUICIDA",
            "desc": "In programmazione:\n• SNAKE EYES: G.I. JOE - LE ORIGINI\n• THE SUICIDE SQUAD - MISSIONE SUICIDA",
        },
        "Primafila2-4k.it": {
            "name": "PRIMAFILA 2 4K",
            "movie": "BLACK WIDOW • JUNGLE CRUISE",
            "desc": "In programmazione:\n• BLACK WIDOW\n• JUNGLE CRUISE",
        },
        "Primafila3-4k.it": {
            "name": "PRIMAFILA 3 4K",
            "movie": "FAST E FURIOS 9 - THE FAST SAGA",
            "desc": "Sky Primafila Premiere 3 HD - Prima visione cinematografica.",
        },
        "Primafila4-4k.it": {
            "name": "PRIMAFILA 4 4K",
            "movie": "RITORNO AL CRIMINE • MIA MOGLIE È UN FANTASMA • I CROODS 2 - UNA NUOVA ERA",
            "desc": "In programmazione:\n• RITORNO AL CRIMINE\n• MIA MOGLIE È UN FANTASMA\n• I CROODS 2 - UNA NUOVA ERA",
        },
        "Primafila5-4k.it": {
            "name": "PRIMAFILA 5 4K",
            "movie": "SPACE JAM - NEW LEGENDS • PETER RABBIT 2: UN BIRBANTE IN FUGA",
            "desc": "In programmazione:\n• SPACE JAM - NEW LEGENDS\n• PETER RABBIT 2: UN BIRBANTE IN FUGA",
        },
        "Primafila6-4k.it": {
            "name": "PRIMAFILA 6 4K",
            "movie": "L'ULTIMO MERCENARIO • JOLT",
            "desc": "In programmazione:\n• L'ULTIMO MERCENARIO\n• JOLT",
        },
        "Primafila7-4k.it": {
            "name": "PRIMAFILA 7 4K",
            "movie": "LUCA • VIVO",
            "desc": "In programmazione:\n• LUCA\n• VIVO",
        },
        "Primafila8-4k.it": {
            "name": "PRIMAFILA 8 4K",
            "movie": "LA NOTTE DEL GIUDIZIO PER SEMPRE • BLOOD RED SKY",
            "desc": "In programmazione:\n• LA NOTTE DEL GIUDIZIO PER SEMPRE\n• BLOOD RED SKY",
        },
        "Primafila9-4k.it": {
            "name": "PRIMAFILA 9 4K",
            "movie": "COME TI AMMAZZO IL BODYGUARD 2 • LA GUERRA DI DOMANI",
            "desc": "In programmazione:\n• COME TI AMMAZZO IL BODYGUARD 2\n• LA GUERRA DI DOMANI",
        },
    }

    for ch_id, (ch_name, slot_title, slot_desc) in UNCOVERED_FALLBACK_CHANNELS.items():
        if ch_id not in channels_data:
            channels_data[ch_id] = {
                "name": ch_name,
                "movie": slot_title,
                "desc": slot_desc,
            }

    for ch_id, data in channels_data.items():
        if ch_id.lower() not in seen_channels:
            seen_channels.add(ch_id.lower())
            ch_elem = ET.SubElement(root, "channel", attrib={"id": ch_id})
            display_name = ET.SubElement(ch_elem, "display-name", attrib={"lang": "it"})
            display_name.text = data["name"]

        if "shows" in data:
            for day in range(-1, 3):
                for i, (title, desc) in enumerate(data["shows"]):
                    start_time = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
                        days=day, hours=i * 6
                    )
                    stop_time = start_time + timedelta(hours=6)
                    if stop_time > now:
                        add_programme(root, ch_id, start_time, stop_time, title, desc)

        if "movie" in data:
            for day in range(-1, 3):
                base_date = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=day)
                slots = [
                    ("00:00", "06:00", data["movie"], data["desc"]),
                    ("06:00", "12:00", data["movie"], data["desc"]),
                    ("12:00", "18:00", data["movie"], data["desc"]),
                    ("18:00", "23:59", data["movie"], data["desc"]),
                ]
                for start_h, stop_h, title, desc in slots:
                    start_dt = datetime.strptime(f"{base_date.strftime('%Y-%m-%d')} {start_h}", "%Y-%m-%d %H:%M")
                    stop_dt = (
                        datetime.strptime(f"{base_date.strftime('%Y-%m-%d')} {stop_h}", "%Y-%m-%d %H:%M")
                        if stop_h != "23:59"
                        else base_date.replace(hour=23, minute=59, second=59)
                    )
                    if stop_dt >= now:
                        add_programme(root, ch_id, start_dt, stop_dt, title, desc)

        if data.get("is_prime"):
            append_prime_schedule(root, ch_id, now)

    for p in sky_uk_progs:
        root.append(p)
    for p in other_progs:
        root.append(p)

    # Potatura rapida senza ri-serializzare l'intero XML ad ogni giro
    max_bytes = int(MAX_FILE_SIZE_MB * 1024 * 1024)
    all_progs = root.findall("programme")
    removable = [
        p for p in all_progs if (p.get("channel") or "").strip().lower() != SKY_UK_ID.lower()
    ]
    approx_bytes = sum(len(ET.tostring(el, encoding="utf-8")) for el in root)
    while approx_bytes > max_bytes and removable:
        batch = removable[-200:]
        del removable[-200:]
        for cand in batch:
            approx_bytes -= len(ET.tostring(cand, encoding="utf-8"))
            root.remove(cand)

    tree = ET.ElementTree(root)
    tree.write("epg.xml", encoding="utf-8", xml_declaration=True)
    size_mb = os.path.getsize("epg.xml") / (1024 * 1024)
    print(f"File epg.xml generato con successo! Dimensione: {size_mb:.2f} MB")


if __name__ == "__main__":
    generate_epg()
