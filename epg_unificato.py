import os
import re
import gzip
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

SKY_UK_SOURCE = "https://www.open-epg.com/files/unitedkingdom.xml.gz"

ALL_IT_AND_MULTI_SOURCES = [
    "https://iptv-epg.org/files/epg-it.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_IT1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_CH1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_PLEX1.xml.gz",
    "https://epgshare01.online/epgshare01/epg_ripper_RAKUTEN1.xml.gz",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/SamsungTVPlus/it.xml",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/PlutoTV/it.xml",
    "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/world/epg.xml",
    "https://www.epgitalia.tv/guide2",
]

FIXED_EPG_SOURCE = "https://raw.githubusercontent.com/melfis-jpg/Loghi/refs/heads/main/epg.xml"

OUTPUT_FILE = "Epg-Unificato.xml"
KEEP_DAYS_BACK = 0
KEEP_DAYS_FORWARD = 2
MAX_PROGS_PER_CHANNEL = 30
MAX_SKY_UK_PROGS = 60
MAX_FILE_SIZE_MB = 45.0
STRICT_ALLOWLIST = False  # Modalità prudente: override mirato + altri canali attivi

SKY_UK_ID = "SkySportsFootball.uk"
SKY_UK_ICON = "https://images.open-epg.com/x469.png"

# Radio / Web TV senza guida dinamica nel report -> programma fisso "Music"
MUSIC_FALLBACK_CHANNELS = {
    "DanceTVBestOf.it": "Dance TV Best Of",
    "DanceTVTechHouseTerrace.it": "Dance TV Tech House Terrace",
    "DanceTVChillAF.it": "Dance TV Chill AF",
    "Radio.105.it": "Radio 105 TV",
    "LoZOOdi105TV.it": "Lo ZOO di 105 TV",
    "RadioBrunoTV.it": "Radio Bruno Tv",
    "RDSSocialTV.it": "RDS Social TV",
    "RADIOZETA.it": "RADIO ZETA",
    "M2OTV.it": "M2O TV",
    "RADIOKISSKISSTV.it": "RADIO KISS KISS TV",
    "RadioKissKissItaliaTv.it": "Radio Kiss Kiss Italia Tv",
    "RadioKissKissNapoliTv.it": "Radio Kiss Kiss Napoli Tv",
    "IT3000012PW": "RTL 102.5 Best",
    "RTL1025BroSis.it": "RTL 102.5 Bro & Sis",
    "IT30000132N": "RTL 102.5 Caliente",
    "IT3000014RV": "RTL 102.5 Disco",
    "RTL1025Napulè.it": "RTL 102.5 Napulè",
    "RTL1025Traffic.it": "RTL 102.5 Traffic",
    "RadioCapitalTiVu.it": "Radio Capital TiVu",
    "Radio51Tv.it": "Radio 51 Tv",
    "RadioBirikinaTv.it": "Radio Birikina Tv",
    "RadioIbiza.it": "Radio Ibiza",
    "RadioImmagineTv.it": "Radio Immagine Tv",
    "RadioLibertà.it": "Radio Libertà",
    "RadioPiterPanTv.it": "Radio Piter Pan Tv",
    "RadioRadioTV.it": "Radio Radio Tv",
    "RadioRadiosaTv.it": "Radio Radiosa Tv",
    "Radio24TV.it": "Radio24 IlSole24OreTV",
    "ZerounoTvMusic.it": "Zerouno Tv Music",
    "DJChannelTv.it": "DJ Channel Tv",
    "FMItaliaTV.it": "FM Italia TV",
    "RadioGoldAlessandria.it": "Radio Gold Alessandria",
    "RadioMamboTv.it": "Radio Mambo Tv",
    "RadioNettunoBolognaUno.it": "Radio Nettuno Bologna Uno",
    "RadioRitmo80TvForeverYoung.it": "Radio Ritmo 80 Tv (Forever Young)",
    "VevoPopGermany.it": "Vevo Pop Germany",
    "VevoPopSpain.it": "Vevo Pop Spain",
    "VevoRetroRock.it": "Vevo Retro Rock",
    "StingrayHipHopRB": "Stingray Hip-Hop R&B",
    "plex.tv.ZenLIFEbyStingray.plex": "Stingray ZenLIFE",
    "BarazaTVDeepHouse.it": "Baraza TV Deep House",
    "BarazaTVRelaxing.it": "Baraza TV Relaxing",
}

# Override mirati: tvg-id finale -> lista ordinata di (porzione_url_fonte, id_nel_file_sorgente)
ALLOWED_CHANNELS = {
    "SkySportsFootball.uk": [("unitedkingdom.xml.gz", "SkySportsFootball.uk")],
    "Rai1.it": [("epg-it.xml.gz", "Rai1.it"), ("epg_ripper_IT1.xml.gz", "Rai1.it"), ("epg_ripper_CH1.xml.gz", "Rai.1.ch")],
    "Rai2.it": [("epg-it.xml.gz", "Rai2.it"), ("epg_ripper_IT1.xml.gz", "Rai2.it"), ("epg_ripper_CH1.xml.gz", "Rai.2.ch")],
    "Rai3.it": [("epg-it.xml.gz", "Rai3.it"), ("epg_ripper_IT1.xml.gz", "Rai3.it"), ("epg_ripper_CH1.xml.gz", "Rai.3.ch")],
    "Rete4.it": [("epg-it.xml.gz", "Rete4.it"), ("epg_ripper_IT1.xml.gz", "Rete.4.it"), ("epg_ripper_CH1.xml.gz", "Rete.4.ch")],
    "Canale5.it": [("epg-it.xml.gz", "Canale5.it"), ("epg_ripper_IT1.xml.gz", "Canale.5.it"), ("epg_ripper_CH1.xml.gz", "Canale.5.ch")],
    "Italia1.it": [("epg-it.xml.gz", "Italia1.it"), ("epg_ripper_IT1.xml.gz", "Italia.1.it"), ("epg_ripper_CH1.xml.gz", "Italia.1.ch")],
    "La7.it": [("epg-it.xml.gz", "La7.it"), ("epg_ripper_IT1.xml.gz", "LA7.HD.it"), ("epg_ripper_CH1.xml.gz", "La.7.ch")],
    "TV8.it": [("epg-it.xml.gz", "TV8.it"), ("epg_ripper_IT1.xml.gz", "TV8.HD.it"), ("epg_ripper_CH1.xml.gz", "TV8.ch")],
    "NOVE.it": [("epg-it.xml.gz", "NOVE.it"), ("epg_ripper_IT1.xml.gz", "Nove.it"), ("epg_ripper_CH1.xml.gz", "NOVE.ch")],
    "Mediaset20.it": [("epg-it.xml.gz", "Mediaset20.it"), ("epg_ripper_CH1.xml.gz", "20.Mediaset.ch")],
    "Rai4.it": [("epg-it.xml.gz", "Rai4.it"), ("epg_ripper_IT1.xml.gz", "Rai4.it"), ("epg_ripper_CH1.xml.gz", "Rai.4.ch")],
    "Iris.it": [("epg-it.xml.gz", "Iris.it"), ("epg_ripper_IT1.xml.gz", "Iris.it"), ("epg_ripper_CH1.xml.gz", "IRIS.ch")],
    "Rai5.it": [("epg-it.xml.gz", "Rai5.it"), ("epg_ripper_IT1.xml.gz", "Rai5.it"), ("epg_ripper_CH1.xml.gz", "Rai.5.ch")],
    "RaiMovie.it": [("epg-it.xml.gz", "RaiMovie.it"), ("epg_ripper_IT1.xml.gz", "RaiMovie.it"), ("epg_ripper_CH1.xml.gz", "Rai.Movie.ch")],
    "RaiPremium.it": [("epg-it.xml.gz", "RaiPremium.it"), ("epg_ripper_IT1.xml.gz", "RaiPremium.it"), ("epg_ripper_CH1.xml.gz", "Rai.Premium.ch")],
    "cielo.it": [("epg-it.xml.gz", "cielo.it"), ("epg_ripper_IT1.xml.gz", "cielo.it"), ("epg_ripper_CH1.xml.gz", "Cielo.ch")],
    "Mediaset27Twentyseven.it": [("epg-it.xml.gz", "Mediaset27Twentyseven.it"), ("epg_ripper_CH1.xml.gz", "Twentyseven.ch")],
    "TV2000.it": [("epg-it.xml.gz", "TV2000.it"), ("epg_ripper_CH1.xml.gz", "TV2000.ch")],
    "La5.it": [("epg-it.xml.gz", "La5.it"), ("epg_ripper_IT1.xml.gz", "La.5.it"), ("epg_ripper_CH1.xml.gz", "La5.ch")],
    "RealTime.it": [("epg-it.xml.gz", "RealTime.it"), ("epg_ripper_IT1.xml.gz", "Real.Time.it"), ("epg_ripper_CH1.xml.gz", "Real.Time.ch")],
    "QVC.uk": [("epg-it.xml.gz", "QVC.it"), ("unitedkingdom.xml.gz", "QVC.uk")],
    "FoodNetwork.uk": [("epg-it.xml.gz", "FoodNetwork.it"), ("epg_ripper_IT1.xml.gz", "Food.Network.it"), ("unitedkingdom.xml.gz", "FoodNetwork.uk")],
    "Cine34.it": [("epg-it.xml.gz", "Cine34.it"), ("epg_ripper_IT1.xml.gz", "Cine34.it"), ("epg_ripper_CH1.xml.gz", "Cine34.ch")],
    "Focus.it": [("epg-it.xml.gz", "Focus.it"), ("epg_ripper_IT1.xml.gz", "Focus.it"), ("epg_ripper_CH1.xml.gz", "Focus.ch")],
    "GamberoRosso.it": [("epg-it.xml.gz", "GamberoRosso.it"), ("epg_ripper_IT1.xml.gz", "Gambero.Rosso.HD.it"), ("epg_ripper_RAKUTEN1.xml.gz", "IT:.Gambero.Rosso.be")],
    "RTL1025.it": [("epg-it.xml.gz", "RTL1025.it"), ("epg_ripper_IT1.xml.gz", "RTL.1025.HD.it"), ("epg_ripper_CH1.xml.gz", "RTL.1025.TV.ch")],
    "Discovery.it": [("epg-it.xml.gz", "Discovery.it")],
    "GIALLO.it": [("epg-it.xml.gz", "GIALLO.it"), ("epg_ripper_IT1.xml.gz", "Giallo.TV.it"), ("epg_ripper_CH1.xml.gz", "Giallo.ch")],
    "TOPcrime.it": [("epg-it.xml.gz", "TOPcrime.it"), ("epg_ripper_IT1.xml.gz", "Top.Crime.it"), ("epg_ripper_CH1.xml.gz", "Top.Crime.ch")],
    "Boing.it": [("epg-it.xml.gz", "Boing.it"), ("epg_ripper_IT1.xml.gz", "Boing.it")],
    "K2.it": [("epg-it.xml.gz", "K2.it"), ("ep_ripper_CH1.xml.gz", "K2.ch")],
    "RaiGulp.it": [("epg-it.xml.gz", "RaiGulp.it"), ("epg_ripper_IT1.xml.gz", "RaiGulp.it"), ("epg_ripper_CH1.xml.gz", "Rai.Gulp.ch")],
    "RaiYoyo.it": [("epg-it.xml.gz", "RaiYoyo.it"), ("epg_ripper_IT1.xml.gz", "RaiYoyo.it"), ("epg_ripper_CH1.xml.gz", "Rai.Yoyo.ch")],
    "-frisbee-.it": [("epg-it.xml.gz", "-frisbee-.it"), ("ep_ripper_CH1.xml.gz", "Frisbee.ch")],
    "Cartoonito.uk": [("epg-it.xml.gz", "CARTOONITO.it"), ("epg_ripper_IT1.xml.gz", "Cartoonito.it"), ("unitedkingdom.xml.gz", "Cartoonito.uk")],
    "Super!.it": [("epg-it.xml.gz", "Super!.it"), ("epg_ripper_IT1.xml.gz", "Super!.it"), ("ep_ripper_CH1.xml.gz", "Super!.ch")],
    "RaiNews.it": [("epg-it.xml.gz", "RaiNews.it"), ("epg_ripper_IT1.xml.gz", "RaiNews24.it"), ("epg_ripper_CH1.xml.gz", "Rai.News.24.ch")],
    "Italia2.it": [("epg-it.xml.gz", "Italia2.it"), ("epg_ripper_IT1.xml.gz", "Italia.2.it"), ("epg_ripper_CH1.xml.gz", "Italia.2.ch")],
    "SkyTG24.it": [("epg-it.xml.gz", "SkyTG24.it"), ("epg_ripper_IT1.xml.gz", "Sky.TG24.it"), ("epg_ripper_CH1.xml.gz", "sky.TG.24.ch")],
    "TgCom24.it": [("epg-it.xml.gz", "TgCom24.it"), ("epg_ripper_CH1.xml.gz", "TGCom24.ch")],
    "DMAX.uk": [("epg-it.xml.gz", "DMAX.it"), ("epg_ripper_IT1.xml.gz", "DMAX.it"), ("epg_ripper_CH1.xml.gz", "DMAX.ch"), ("unitedkingdom.xml.gz", "DMAX.uk")],
    "RaiStoria.it": [("epg-it.xml.gz", "RaiStoria.it"), ("epg_ripper_IT1.xml.gz", "RaiStoria.it"), ("epg_ripper_CH1.xml.gz", "Rai.Storia.ch")],
    "MediasetExtra.it": [("epg-it.xml.gz", "MediasetExtra.it"), ("epg_ripper_IT1.xml.gz", "Mediaset.Extra.it"), ("epg_ripper_CH1.xml.gz", "Mediaset.Extra.ch")],
    "HGTV.it": [("epg-it.xml.gz", "HGTV.it"), ("epg_ripper_IT1.xml.gz", "HGTV.it")],
    "RaiScuola.it": [("epg-it.xml.gz", "RaiScuola.it"), ("epg_ripper_CH1.xml.gz", "Rai.Scuola.ch")],
    "ACISportTv.it": [("epg-it.xml.gz", "ACISportTv.it"), ("epg_ripper_IT1.xml.gz", "ACI.Sport.Tv.it")],
    "RAISport.it": [("epg-it.xml.gz", "RAISport.it"), ("epg_ripper_IT1.xml.gz", "RaiSport.it"), ("epg_ripper_CH1.xml.gz", "Rai.Sport.+.ch")],
    "MotorTrend.it": [("epg-it.xml.gz", "MotorTrend.it"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.Discovery.Turbo.TV.plex"), ("unitedkingdom.xml.gz", "DiscoveryTurbo.uk")],
    "Sportitalia.it": [("epg-it.xml.gz", "Sportitalia.it"), ("epg_ripper_IT1.xml.gz", "Sportitalia.HD.it"), ("epg_ripper_CH1.xml.gz", "SPORTITALIA.ch")],
    "SuperTennis.it": [("epg-it.xml.gz", "SuperTennis.it"), ("epg_ripper_CH1.xml.gz", "SuperTennis.TV.ch"), ("epg_ripper_IT1.xml.gz", "SuperTennis.HD.it")],
    "SkySport24.it": [("epg-it.xml.gz", "SkySport24.it")],
    "ItalianFishingTV.it": [("epg-it.xml.gz", "ItalianFishingTV.it")],
    "RSILA1.it": [("epg-it.xml.gz", "RSILA1.it"), ("epg_ripper_CH1.xml.gz", "RSI.La.1.ch")],
    "RSILA2.it": [("epg-it.xml.gz", "RSILA2.it"), ("epg_ripper_CH1.xml.gz", "RSI.LA.2.ch")],
    # Pluto / Plex / Rakuten con riscontro
    "IT2200009F9": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Per.Caso.TV.be")],
    "IT2000003B8": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Vita.da.Strega.be")],
    "IT2400001AE": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Top.Gear.be"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.Top.Gear.plex")],
    "66d9ab4bf0f17500084e9b7e": [("epg_ripper_CH1.xml.gz", "True.Crime.ch"), ("unitedkingdom.xml.gz", "TrueCrime.uk")],
    "IT3600001Q1": [("epg_ripper_CH1.xml.gz", "Crime.Time.ch")],
    "IT2900001B5": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.BBC.Series.be")],
    "IT2600002F6": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Film.Top.-.Rakuten.TV.be")],
    "IT2600003FM": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Azione.-.Rakuten.TV.be")],
    "IT2600007WQ": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Commedia.-.Rakuten.TV.be")],
    "IT2600005ZN": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Dramma.-.Rakuten.TV.be")],
    "IT2600004K9": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Romance.-.Rakuten.TV.be")],
    "IT2600006JG": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Film.Asiatici.-.Rakuten.TV.be")],
    "IT260000131": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Fantascienza.-.Rakuten.TV.be")],
    "ITBA14000093A": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.CG.Grandi.Film.be")],
    "ITBC1100008L4": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Alberto.Sordi.&.Co.be")],
    "IT2600008RA": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Serie.Crime.-.Rakuten.TV.be")],
    "ITBD3200006F0": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Relic.Hunter.be")],
    "IT4600001JQ": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Soap.Latino.be")],
    "IT3600007QQ": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Soap.Turco.be")],
    "IT3200005F4": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Inazuma.Eleven.Collection.be")],
    "DE:.Yu-Gi-Oh!.be": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Yu-Gi-Oh!.be"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.Yu-Gi-Oh!.plex")],
    "DE:.Mr..Bean.-.Live.Action.be": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Mr..Bean.-.Live.Action.be"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.Mr..Bean.Live.Action.plex")],
    "ITAJ4500016FM": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.The.Pet.Collective.be"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.The.Pet.Collective.plex")],
    "DE:.People.Are.Awesome.be": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.People.Are.Awesome.be"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.People.are.Awesome.plex")],
    "DE:.FIFA+.be": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.FIFA+.be"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.FIFA+.plex")],
    "FR:.Red.Bull.TV.be": [("epg_ripper_RAKUTEN1.xml.gz", "FR:.Red.Bull.TV.be")],
    "DE:.Fashion.TV.be": [("epg_ripper_RAKUTEN1.xml.gz", "DE:.Fashion.TV.be"), ("epg-it.xml.gz", "FashionTV.it")],
    "DE:.Hell`s.Kitchen.be": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Hell`s.Kitchen.be")],
    "ITBC400003Y7": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Brindiamo!.be")],
    "IT:.wedo.Big.Stories.be": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.wedo.Big.Stories.be")],
    "IT3200002L5": [("epg_ripper_PLEX1.xml.gz", "plex.tv.BBC.Earth.plex")],
    "IT800002CE": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Motoretrò.be")],
    "Automoto.it": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Automoto.be"), ("epg-it.xml.gz", "Automoto.it"), ("epg_ripper_CH1.xml.gz", "AUTOMOTO.ch")],
    "IT510000124": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Rally.TV.FAST+.be")],
    "DE:.Andromeda.be": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Andromeda.be"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.Andromeda.plex")],
    "ITBD3200004KN": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Autostop.per.il.Cielo.be")],
    "6231ec4b62cd1f0007093c7b": [("epg_ripper_PLEX1.xml.gz", "plex.tv.CBS.News.24/7.plex")],
    "plex.tv.CNN.Headlines.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.CNN.Headlines.plex")],
    "DE:.Fail.Army.be": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Fail.Army.be"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.FailArmy.plex")],
    "IT3700001R9": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Forensic.Files.be"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.Forensic.Files.plex")],
    "6093f48c95132a00075fd859": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Just.For.Laughs.Gags.plex")],
    "IT:.Azione.-.Rakuten.TV.be": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Azione.-.Rakuten.TV.be")],
    "IT4500001L4": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Squadra.Speciale.Cobra.11.be")],
    "IT1200001Q8": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Storie.Criminali.be")],
    "IT480000143": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Teletubbies.plex")],
    "ITBC4700001E6": [("epg_ripper_CH1.xml.gz", "ducktv.ch")],
    "IT3900001EN": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Sonic.The.Hedgehog.plex")],
    "62e8d5369e48940007fc1dc1": [("epg_ripper_PLEX1.xml.gz", "plex.tv.The.Asylum.plex")],
    "DE:.Top.Gear.be": [("epg_ripper_RAKUTEN1.xml.gz", "DE:.Top.Gear.be")],
    "DE:.World.Poker.Tour.be": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.World.Poker.Tour.be")],
    "plex.tv.Triton.Poker.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Triton.Poker.plex")],
    "679203d4bc03978b9b4b79a6": [("epg_ripper_PLEX1.xml.gz", "plex.tv.UFC.plex")],
    "AlmaTV.it": [("epg-it.xml.gz", "AlmaTV.it"), ("epg_ripper_CH1.xml.gz", "ALMA.TV.ch")],
    "EQUtv.it": [("epg_ripper_IT1.xml.gz", "EQUtv.it")],
    "Tele.Ticino.ch": [("epg_ripper_CH1.xml.gz", "Tele.Ticino.ch")],
    "IT2600009QD": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Euronews.IN.DIRETTA.be")],
    "Bloomberg.it": [("epg-it.xml.gz", "Bloomberg.it"), ("epg_ripper_IT1.xml.gz", "Bloomberg.it"), ("epg_ripper_CH1.xml.gz", "Bloomberg.TV.ch")],
    "plex.tv.Qello.Concerts.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Qello.Concerts.plex")],
    "ES:.Qwest.TV.be": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Qwest.TV.be"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.Qwest.TV.plex")],
    "ITBC210000200": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Vevo.`90s.&.`00s.be")],
    "DE:.Vevo.Pop.be": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Vevo.Pop.be")],
    "ES:.Vevo.Latino.be": [("epg_ripper_RAKUTEN1.xml.gz", "ES:.Vevo.Latino.be")],
    "Now70s.uk": [("epg_ripper_CH1.xml.gz", "Now.70s.ch"), ("unitedkingdom.xml.gz", "Now70s.uk")],
    "Now80s.uk": [("epg_ripper_CH1.xml.gz", "Now.80s.ch"), ("unitedkingdom.xml.gz", "Now80s.uk")],
    "NowRock.uk": [("epg_ripper_CH1.xml.gz", "Now.Rock.ch"), ("unitedkingdom.xml.gz", "NowRock.uk")],
    "ITBA3300042HE": [("epg_ripper_CH1.xml.gz", "Trace.Latina.ch"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.TRACE.Latina.plex")],
    "ITBA3300041LY": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Trace.Urban.be"), ("epg_ripper_CH1.xml.gz", "Trace.Urban.ch")],
    "plex.tv.TRACE.Brazuca.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.TRACE.Brazuca.plex")],
    "plex.tv.Flashback.70s.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Flashback.70s.plex")],
    "plex.tv.Remember.the.‘80s.plex": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Stingray:.Remember.the.80’s.be"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.Remember.the.‘80s.plex")],
    "plex.tv.Nothin`.But.90s.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Nothin`.But.90s.plex")],
    "plex.tv.Pop.Adult.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Pop.Adult.plex")],
    "plex.tv.Euro.Hits.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Euro.Hits.plex")],
    "plex.tv.Stingray.Hot.Country.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Stingray.Hot.Country.plex")],
    "plex.tv.Classic.Rock.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Classic.Rock.plex")],
    "DE:.Stingray.Greatest.Hits.be": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Stingray.Greatest.Hits.be")],
    "plex.tv.Hit.List.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Hit.List.plex")],
    "plex.tv.Y2K.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Y2K.plex")],
    "plex.tv.Smooth.Jazz.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Smooth.Jazz.plex")],
    "plex.tv.Stingray.DJAZZ.plex": [("epg_ripper_CH1.xml.gz", "Stingray.djazz.ch"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.Stingray.DJAZZ.plex")],
    "plex.tv.Stingray.Classica.Stream.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Stingray.Classica.Stream.plex")],
    "plex.tv.Alternative.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Alternative.plex")],
    "plex.tv.Easy.Listening.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Easy.Listening.plex")],
    "plex.tv.Today`s.K-Pop.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Today`s.K-Pop.plex")],
    "plex.tv.Éxitos.del.Momento.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Éxitos.del.Momento.plex")],
    "plex.tv.Stingray.Holidayscapes.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Stingray.Holidayscapes.plex")],
    "plex.tv.Stingray.Naturescape.plex": [("epg_ripper_RAKUTEN1.xml.gz", "IT:.Stingray.Naturescape.be"), ("epg_ripper_PLEX1.xml.gz", "plex.tv.Stingray.Naturescape.plex")],
    "plex.tv.The.Spa.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.The.Spa.plex")],
    "plex.tv.Stingray.Karaoke.plex": [("epg_ripper_PLEX1.xml.gz", "plex.tv.Stingray.Karaoke.plex")],
    "DanceTVDeepHouseDistrict.it": [("epg_ripper_CH1.xml.gz", "DanceTVDeepHouseDistrict.it")],
    "DanceTVEDMMainstage.it": [("epg_ripper_CH1.xml.gz", "DanceTVEDMMainstage.it")],
    "DanceTVHouseFloor.it": [("epg_ripper_CH1.xml.gz", "DanceTVHouseFloor.it")],
    "DanceTVMelodicTech.it": [("epg_ripper_CH1.xml.gz", "DanceTVMelodicTech.it")],
    "DanceTVMinimalTech.it": [("epg_ripper_CH1.xml.gz", "DanceTVMinimalTech.it")],
    "DanceTVTechnoWarehouse.it": [("epg_ripper_CH1.xml.gz", "DanceTVTechnoWarehouse.it")],
    "R101tv.it": [("epg_ripper_IT1.xml.gz", "R101tv.it")],
    "DeejayTV.it": [("epg-it.xml.gz", "DeejayTV.it"), ("epg_ripper_IT1.xml.gz", "Deejay.TV.it"), ("epg_ripper_CH1.xml.gz", "Deejay.TV.ch")],
    "RadioItaliaTV.it": [("epg-it.xml.gz", "RadioItaliaTV.it")],
    "VirginRadio.uk": [("epg_ripper_IT1.xml.gz", "Virgin.Radio.it"), ("unitedkingdom.xml.gz", "VirginRadio.uk")],
    "RADIOFRECCIA.it": [("epg-it.xml.gz", "RADIOFRECCIA.it"), ("epg_ripper_IT1.xml.gz", "RADIOFRECCIA.HD.it")],
    "RADIONORBATV.it": [("epg-it.xml.gz", "RADIONORBATV.it"), ("epg_ripper_IT1.xml.gz", "RADIONORBA.TV.it"), ("epg_ripper_CH1.xml.gz", "Radionorba.TV.ch")],
    "RaiRadio2.it": [("epg_ripper_IT1.xml.gz", "RaiRadio2.it")],
    "RadioMonteCarlo.it": [("epg-it.xml.gz", "RadioMonteCarlo.it")],
    "Telecupole.ch": [("epg_ripper_CH1.xml.gz", "Telecupole.ch")],
    "Senato.TV.ch": [("epg_ripper_CH1.xml.gz", "Senato.TV.ch")],
    "Camera.dei.Deputati.ch": [("epg_ripper_CH1.xml.gz", "Camera.dei.Deputati.ch")],
    "UniNettuno.University.TV.ch": [("epg_ripper_CH1.xml.gz", "UniNettuno.University.TV.ch")],
}


def normalize_name(text):
    if not text:
        return ""
    t = str(text).lower().strip()
    t = re.sub(r"\.(it|uk|ch|de|fr|es|us|be|plex)$", "", t)
    t = re.sub(r"\b(hd|fhd|uhd|4k|sd|plus|\+|it|ita)\b", "", t)
    t = re.sub(r"[^a-z0-9]+", "", t)
    return t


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


def download_and_parse_xml(url, timeout=20):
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

        return ET.fromstring(xml_text)
    except Exception as e:
        print(f"Avviso download/parsing {url}: {e}")
        return None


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


def build_music_fallback_entries(start_day, end_day, seen_channels, protected_channel_ids, per_channel_kept):
    added_channels = 0
    added_progs = 0
    progs = []

    for ch_id, display_name in MUSIC_FALLBACK_CHANNELS.items():
        c_key = ch_id.lower()
        if c_key in protected_channel_ids or per_channel_kept.get(c_key, 0) > 0:
            continue

        if c_key not in seen_channels:
            seen_channels.add(c_key)
            added_channels += 1

        cur = start_day
        while cur <= end_day:
            s_str = cur.strftime("%Y%m%d000000 +0100")
            e_str = cur.strftime("%Y%m%d235959 +0100")
            prog = ET.Element("programme", attrib={"start": s_str, "stop": e_str, "channel": ch_id})
            ET.SubElement(prog, "title", attrib={"lang": "it"}).text = "Music"
            ET.SubElement(prog, "desc", attrib={"lang": "it"}).text = f"{display_name} - Music"
            progs.append(prog)
            added_progs += 1
            cur += timedelta(days=1)

    return added_channels, added_progs, progs


def build_source_lookup():
    source_to_targets = {}
    target_priority = {}
    all_mapped_source_ids = set()

    for target_id, pairs in ALLOWED_CHANNELS.items():
        t_low = target_id.lower()
        for idx, (src_key, src_ch_id) in enumerate(pairs):
            s_key = src_key.strip().lower()
            s_ch = src_ch_id.strip().lower()
            source_to_targets.setdefault(s_key, []).append((target_id, s_ch))
            target_priority[(t_low, s_key)] = idx
            all_mapped_source_ids.add((s_key, s_ch))

    return source_to_targets, target_priority, all_mapped_source_ids


def ingest_fixed_epg(source, root, seen_channels, protected_channel_ids, fixed_progs):
    for channel in source.findall("channel"):
        ch_id = (channel.get("id") or "").strip()
        if not ch_id:
            continue
        c_key = ch_id.lower()
        protected_channel_ids.add(c_key)

        if c_key not in seen_channels:
            seen_channels.add(c_key)
            ch_copy = ET.SubElement(root, "channel", attrib={"id": ch_id})
            display_names = [
                (dn.text or "").strip()
                for dn in channel.findall("display-name")
                if (dn.text or "").strip()
            ]
            if display_names:
                for dn_text in display_names[:2]:
                    ET.SubElement(ch_copy, "display-name").text = dn_text
            else:
                ET.SubElement(ch_copy, "display-name").text = ch_id
            icon_elem = channel.find("icon")
            if icon_elem is not None and (icon_elem.get("src") or "").strip():
                ET.SubElement(ch_copy, "icon", attrib={"src": icon_elem.get("src").strip()})

    for programme in source.findall("programme"):
        ch_ref = (programme.get("channel") or "").strip()
        if not ch_ref:
            continue
        protected_channel_ids.add(ch_ref.lower())
        fixed_progs.append(clone_programme(programme, ch_ref))


def generate_unified_epg():
    root = ET.Element("tv", attrib={"generator-info-name": "Epg-Unificato"})
    now = datetime.now()
    start_day = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=KEEP_DAYS_BACK)
    end_day = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=KEEP_DAYS_FORWARD)
    min_dt = start_day
    max_dt = end_day.replace(hour=23, minute=59, second=59, microsecond=0)

    seen_channels = set()
    protected_channel_ids = set()
    norm_to_canonical_id = {}
    source_id_to_canonical = {}
    per_channel_kept = {}
    chosen_source_for_target = {}
    fixed_progs = []
    sky_uk_progs = []
    other_progs = []

    fixed_source = download_and_parse_xml(FIXED_EPG_SOURCE)
    if fixed_source is not None:
        ingest_fixed_epg(fixed_source, root, seen_channels, protected_channel_ids, fixed_progs)
    print(f"Canali fissi protetti: {len(protected_channel_ids)} | Programmi fissi: {len(fixed_progs)}")

    source_to_targets, target_priority, all_mapped_source_ids = build_source_lookup()

    # Passaggio dedicato a Sky UK per SkySportsFootball.uk
    uk_source = download_and_parse_xml(SKY_UK_SOURCE)
    if uk_source is not None:
        for ch in uk_source.findall("channel"):
            raw_id = (ch.get("id") or "").strip()
            if raw_id.lower() == SKY_UK_ID.lower() and SKY_UK_ID.lower() not in protected_channel_ids:
                if SKY_UK_ID.lower() not in seen_channels:
                    seen_channels.add(SKY_UK_ID.lower())
                    ch_copy = ET.SubElement(root, "channel", attrib={"id": SKY_UK_ID})
                    dns = [(dn.text or "").strip() for dn in ch.findall("display-name") if (dn.text or "").strip()]
                    ET.SubElement(ch_copy, "display-name").text = dns[0] if dns else "Sky Sports Football.uk"
                    ic = ch.find("icon")
                    ic_src = ((ic.get("src") or "").strip() if ic is not None else "") or SKY_UK_ICON
                    ET.SubElement(ch_copy, "icon", attrib={"src": ic_src})
        for prog in uk_source.findall("programme"):
            if not is_programme_in_window(prog, min_dt, max_dt):
                continue
            if (prog.get("channel") or "").strip().lower() == SKY_UK_ID.lower():
                if len(sky_uk_progs) < MAX_SKY_UK_PROGS:
                    sky_uk_progs.append(clone_programme(prog, SKY_UK_ID))
    print(f"Programmi {SKY_UK_ID}: {len(sky_uk_progs)}")

    # Fonti IT e multi-fonte
    for url in ALL_IT_AND_MULTI_SOURCES:
        url_low = url.lower()
        matching_keys = [k for k in source_to_targets if k in url_low]
        if STRICT_ALLOWLIST and not matching_keys:
            continue

        source = download_and_parse_xml(url)
        if source is None:
            continue

        file_ch_map = {}
        for sk in matching_keys:
            for target_id, src_ch_low in source_to_targets[sk]:
                t_low = target_id.lower()
                if t_low in protected_channel_ids:
                    continue
                rank = target_priority.get((t_low, sk), 999)
                best_rank = chosen_source_for_target.get(t_low)
                if best_rank is not None and rank > best_rank:
                    continue
                file_ch_map.setdefault(src_ch_low, []).append((target_id, rank))

        src_channels_info = {}
        for ch in source.findall("channel"):
            raw_id_orig = (ch.get("id") or "").strip()
            raw_id = raw_id_orig.lower()
            dns = [(dn.text or "").strip() for dn in ch.findall("display-name") if (dn.text or "").strip()]
            ic = ch.find("icon")
            ic_src = (ic.get("src") or "").strip() if ic is not None else ""
            src_channels_info[raw_id] = (raw_id_orig, dns, ic_src)

            if raw_id in file_ch_map:
                for target_id, _ in file_ch_map[raw_id]:
                    t_low = target_id.lower()
                    if t_low not in seen_channels:
                        seen_channels.add(t_low)
                        ch_elem = ET.SubElement(root, "channel", attrib={"id": target_id})
                        if dns:
                            for dn_text in dns[:2]:
                                ET.SubElement(ch_elem, "display-name").text = dn_text
                        else:
                            ET.SubElement(ch_elem, "display-name").text = target_id
                        if ic_src:
                            ET.SubElement(ch_elem, "icon", attrib={"src": ic_src})
            elif not STRICT_ALLOWLIST:
                if "dummy" in raw_id or raw_id in protected_channel_ids:
                    continue
                fallback_label = dns[0] if dns else raw_id_orig
                norm_key = normalize_name(fallback_label) or normalize_name(raw_id_orig)
                if not raw_id_orig and not norm_key:
                    continue
                if raw_id in seen_channels:
                    canonical_id = raw_id_orig
                elif norm_key and norm_key in norm_to_canonical_id:
                    canonical_id = norm_to_canonical_id[norm_key]
                else:
                    canonical_id = raw_id_orig if raw_id_orig else f"auto_{norm_key}.it"

                if canonical_id.lower() in protected_channel_ids:
                    continue
                if norm_key and norm_key not in norm_to_canonical_id:
                    norm_to_canonical_id[norm_key] = canonical_id
                if raw_id:
                    source_id_to_canonical[raw_id] = canonical_id
                for dn_text in dns:
                    dn_norm = normalize_name(dn_text)
                    if dn_norm and dn_norm not in norm_to_canonical_id:
                        norm_to_canonical_id[dn_norm] = canonical_id

                if canonical_id.lower() not in seen_channels:
                    seen_channels.add(canonical_id.lower())
                    ch_elem = ET.SubElement(root, "channel", attrib={"id": canonical_id})
                    if dns:
                        for dn_text in dns[:2]:
                            ET.SubElement(ch_elem, "display-name").text = dn_text
                    else:
                        ET.SubElement(ch_elem, "display-name").text = canonical_id
                    if ic_src:
                        ET.SubElement(ch_elem, "icon", attrib={"src": ic_src})

        for prog in source.findall("programme"):
            if not is_programme_in_window(prog, min_dt, max_dt):
                continue
            ref_orig = (prog.get("channel") or "").strip()
            ref_low = ref_orig.lower()
            if not ref_low or ref_low in protected_channel_ids:
                continue

            if ref_low in file_ch_map:
                for target_id, rank in file_ch_map[ref_low]:
                    t_low = target_id.lower()
                    prev_rank = chosen_source_for_target.get(t_low)
                    if prev_rank is not None and rank > prev_rank:
                        continue
                    kept = per_channel_kept.get(t_low, 0)
                    if kept >= MAX_PROGS_PER_CHANNEL:
                        continue
                    chosen_source_for_target[t_low] = rank
                    per_channel_kept[t_low] = kept + 1
                    other_progs.append(clone_programme(prog, target_id))
            elif not STRICT_ALLOWLIST:
                if "dummy" in ref_low:
                    continue
                if any(s_ch == ref_low for _, s_ch in all_mapped_source_ids):
                    continue

                canonical_ref = source_id_to_canonical.get(
                    ref_low,
                    norm_to_canonical_id.get(normalize_name(ref_orig), ref_orig),
                )
                c_key = canonical_ref.lower()
                if c_key in protected_channel_ids:
                    continue
                kept = per_channel_kept.get(c_key, 0)
                if kept >= MAX_PROGS_PER_CHANNEL:
                    continue
                per_channel_kept[c_key] = kept + 1
                other_progs.append(clone_programme(prog, canonical_ref))

    # Aggiunge i tag <channel> per i canali "Music" senza guida dinamica
    for ch_id, display_name in MUSIC_FALLBACK_CHANNELS.items():
        c_key = ch_id.lower()
        if c_key not in protected_channel_ids and c_key not in seen_channels:
            seen_channels.add(c_key)
            ch_elem = ET.SubElement(root, "channel", attrib={"id": ch_id})
            ET.SubElement(ch_elem, "display-name").text = display_name

    _, music_progs_count, music_progs = build_music_fallback_entries(
        start_day, end_day, seen_channels, protected_channel_ids, per_channel_kept
    )
    print(f"Programmi 'Music' aggiunti: {music_progs_count}")

    for p in fixed_progs:
        root.append(p)
    for p in sky_uk_progs:
        root.append(p)
    for p in other_progs:
        root.append(p)
    for p in music_progs:
        root.append(p)

    max_bytes = int(MAX_FILE_SIZE_MB * 1024 * 1024)
    batch_size = 500
    current_bytes = len(ET.tostring(root, encoding="utf-8"))
    while current_bytes > max_bytes:
        all_progs = root.findall("programme")
        if len(all_progs) <= 100:
            break
        removed_in_batch = 0
        for idx in range(len(all_progs) - 1, -1, -1):
            cand = all_progs[idx]
            ch_low = (cand.get("channel") or "").strip().lower()
            if ch_low != SKY_UK_ID.lower() and ch_low not in protected_channel_ids:
                root.remove(cand)
                removed_in_batch += 1
                if removed_in_batch >= batch_size:
                    break
        if removed_in_batch == 0:
            break
        current_bytes = len(ET.tostring(root, encoding="utf-8"))

    tree = ET.ElementTree(root)
    tree.write(OUTPUT_FILE, encoding="utf-8", xml_declaration=True)
    size_mb = os.path.getsize(OUTPUT_FILE) / (1024 * 1024)
    print(f"Generato {OUTPUT_FILE} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    generate_unified_epg()
